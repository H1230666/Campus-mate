// 头像组件（#127）：微信头像 / 相册选择 → 预览 → 确认上传 → 成功回调。
// 契约：属性 avatar 传入当前地址；事件 updated 的 detail.avatar 为服务端持久化后的地址。
const avatarUtil = require('../../utils/avatar')
const session = require('../../utils/session')

const CACHE_KEY = 'avatarCache'
const DEFAULT_TEXT = '👤'

function toast(title) {
  wx.showToast({ title, icon: 'none' })
}

Component({
  properties: {
    // 当前头像地址，通常来自 /api/user/info 的 avatar 字段
    avatar: { type: String, value: '' },
    disabled: { type: Boolean, value: false },
    // 本地预检上限，服务端仍会按自己的配置再判一次
    maxSize: { type: Number, value: avatarUtil.MAX_AVATAR_BYTES }
  },

  data: {
    displayUrl: '',
    defaultText: DEFAULT_TEXT,
    pendingPath: '',
    pendingSize: 0,
    uploading: false,
    error: '',
    // 与 maxSize 属性联动，避免提示文案写死 2MB
    maxSizeText: avatarUtil.formatSize(avatarUtil.MAX_AVATAR_BYTES)
  },

  observers: {
    avatar(value) {
      this.syncAvatar(value)
    },
    maxSize(value) {
      this.setData({ maxSizeText: avatarUtil.formatSize(value) })
    }
  },

  lifetimes: {
    attached() {
      this.syncAvatar(this.properties.avatar)
      this.setData({ maxSizeText: avatarUtil.formatSize(this.properties.maxSize) })
      this.restoreCache()
    }
  },

  methods: {
    /** 只接受 http(s) 的持久化地址，临时路径一律不当作最终头像展示。 */
    syncAvatar(value) {
      const url = avatarUtil.isHttpUrl(value) ? avatarUtil.displayUrl(value) : ''
      this.setData({ displayUrl: url })
    },

    /** 组件挂载时用缓存兜底，避免进页面先闪一下默认头像。 */
    restoreCache() {
      if (this.properties.avatar) return
      let cached
      try {
        cached = wx.getStorageSync(CACHE_KEY)
      } catch (_) {
        cached = null
      }
      if (!cached || !avatarUtil.isHttpUrl(cached.avatar)) return
      if (String(cached.userId || '') !== String(session.currentUserId() || '')) return
      this.setData({ displayUrl: avatarUtil.displayUrl(cached.avatar) })
    },

    onChooseAvatar(event) {
      const path = event && event.detail && event.detail.avatarUrl
      this.measureAndPrepare(path)
    },

    chooseFromAlbum() {
      if (this.properties.disabled) return
      wx.chooseMedia({
        count: 1,
        mediaType: ['image'],
        sizeType: ['compressed'],
        success: (res) => {
          const file = (res.tempFiles || [])[0] || {}
          this.prepare(file.tempFilePath, file.size)
        },
        fail: () => {
          // 用户主动取消不打扰；真正的失败在确认上传阶段还会再提示
        }
      })
    },

    /** chooseAvatar 只给临时路径，没有 size，需要自己读文件信息。 */
    measureAndPrepare(path) {
      if (!path) {
        this.setData({ error: '没有拿到头像图片，请重试' })
        return
      }
      if (!wx.getFileSystemManager) {
        this.prepare(path, 0)
        return
      }
      wx.getFileSystemManager().getFileInfo({
        filePath: path,
        success: (res) => this.prepare(path, res.size),
        fail: () => this.prepare(path, 0)
      })
    },

    prepare(path, size) {
      if (this.properties.disabled) return
      const check = avatarUtil.validatePickedFile({ path, size }, this.properties.maxSize)
      if (!check.ok) {
        this.setData({ error: check.message })
        toast(check.message)
        return
      }
      this.setData({
        pendingPath: path,
        pendingSize: Number(size) || 0,
        error: ''
      })
    },

    cancelPending() {
      if (this.data.uploading) return
      this.setData({ pendingPath: '', pendingSize: 0, error: '' })
    },

    confirmUpload() {
      if (this.data.uploading || this.properties.disabled) return

      const token = session.currentToken()
      if (!token) {
        session.redirect()
        return
      }

      const filePath = this.data.pendingPath
      if (!filePath) {
        this.setData({ error: '请先选择头像图片' })
        return
      }

      this.setData({ uploading: true, error: '' })
      wx.uploadFile({
        url: getApp().globalData.apiBaseUrl + '/api/user/avatar',
        filePath,
        name: 'file',
        header: { Authorization: 'Bearer ' + token },
        success: (res) => {
          const body = this.parseBody(res)
          if (res.statusCode === 200 && body && body.code === 200 && body.data) {
            this.onUploaded(body.data.avatar, token)
            return
          }
          this.onUploadFailed(res.statusCode, body, token)
        },
        fail: () => {
          this.setData({ uploading: false })
          toast('网络连接失败，请检查网络后重试')
        }
      })
    },

    parseBody(res) {
      try {
        return JSON.parse(res.data)
      } catch (_) {
        return null
      }
    },

    /** 上传途中退出或切账号时，响应不再属于当前会话，直接丢弃。 */
    isStaleResponse(token) {
      return session.currentToken() !== token
    },

    onUploaded(url, token) {
      if (this.isStaleResponse(token)) {
        // 会话已换：不覆写 displayUrl、不写缓存、也不再抛 update 事件
        this.setData({ uploading: false, pendingPath: '', pendingSize: 0 })
        return
      }
      if (!avatarUtil.isHttpUrl(url)) {
        this.setData({ uploading: false })
        toast('头像地址无效，请重试')
        return
      }
      this.setData({
        displayUrl: url,
        pendingPath: '',
        pendingSize: 0,
        uploading: false,
        error: ''
      })
      // 缓存只存脱敏无关的头像地址与所属用户，退出登录时由 session 清理
      try {
        wx.setStorageSync(CACHE_KEY, {
          userId: String(session.currentUserId() || ''),
          avatar: url
        })
      } catch (_) {
        // 缓存失败不影响本次生效
      }
      this.triggerEvent('updated', { avatar: url, token })
    },

    onUploadFailed(statusCode, body, token) {
      this.setData({ uploading: false })
      if (statusCode === 401) {
        session.unauthorized(token)
        return
      }
      if (this.isStaleResponse(token)) return
      const message = (body && body.msg) || ''
      let hint = '头像上传失败，请重试'
      // 服务端三类 400 的 msg 都含「图片」，顺序必须先判体积与像素，否则会被格式分支吃掉
      if (/不能超过/.test(message)) {
        hint = '头像图片太大，请换一张更小的图片'
      } else if (/像素|尺寸过大/.test(message)) {
        hint = '图片尺寸过大，请换一张更小的图片'
      } else if (statusCode === 400 && /格式|图片/.test(message)) {
        hint = '仅支持 JPG、PNG、WEBP 图片'
      } else if (statusCode >= 500) {
        hint = '服务暂时不可用，请稍后重试'
      }
      this.setData({ error: hint })
      toast(hint)
      // 失败保留已选图片，用户可直接重试，不用重新挑
    },

    preview() {
      const url = this.data.pendingPath || this.data.displayUrl
      if (!url) return
      wx.previewImage({ urls: [url], current: url })
    }
  }
})
