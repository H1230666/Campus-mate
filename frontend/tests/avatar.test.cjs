// 头像组件（#127）回归：选择 → 预览 → 取消 / 确认上传 → 成功回显与失败保留。
const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')

const avatarUtil = require('../utils/avatar')

function loadComponent(session, wx) {
  const code = fs.readFileSync(
    path.join(__dirname, '..', 'components', 'avatar-picker', 'index.js'),
    'utf8'
  )
  let config
  const sandbox = {
    Component(definition) {
      config = definition
    },
    getApp() {
      return { globalData: { apiBaseUrl: 'http://api.test' } }
    },
    wx,
    console,
    require(modulePath) {
      if (modulePath === '../../utils/avatar') return avatarUtil
      if (modulePath === '../../utils/session') return session
      throw new Error('unexpected require: ' + modulePath)
    }
  }
  vm.runInNewContext(code, sandbox, { filename: 'components/avatar-picker/index.js' })
  return { config, sandbox }
}

function createHarness(options = {}) {
  const calls = { uploads: [], toasts: [], previews: [], cache: null, redirects: 0, deferred: null }
  // token 可变：用来模拟「请求发出后会话变了」的时序
  const sessionState = {
    token: options.token === undefined ? 'token-1' : options.token
  }
  const session = {
    currentToken: () => sessionState.token,
    currentUserId: () => options.userId || '7',
    redirect: () => {
      calls.redirects += 1
    },
    unauthorized: () => {
      calls.redirects += 1
    }
  }
  const storage = Object.assign({}, options.storage)
  const wx = {
    showToast(payload) {
      calls.toasts.push(payload.title)
    },
    getStorageSync(key) {
      return storage[key]
    },
    setStorageSync(key, value) {
      storage[key] = value
      calls.cache = value
    },
    previewImage(payload) {
      calls.previews.push(payload)
    },
    chooseMedia(payload) {
      const picked = options.album
      if (!picked) {
        payload.fail({ errMsg: 'cancel' })
        return
      }
      payload.success({ tempFiles: [picked] })
    },
    getFileSystemManager() {
      return {
        getFileInfo(payload) {
          payload.success({ size: options.wechatSize || 800 })
        }
      }
    },
    uploadFile(payload) {
      calls.uploads.push(payload)
      const response = options.uploadResponse
      if (options.deferUpload) {
        // 把回调挂起来，由用例在「会话已切换」之后再手动触发
        calls.deferred = payload
        return
      }
      if (response === 'fail') {
        payload.fail({ errMsg: 'uploadFile:fail' })
        return
      }
      payload.success(response)
    }
  }
  const { config, sandbox } = loadComponent(session, wx)
  const instance = {
    data: JSON.parse(JSON.stringify(config.data)),
    properties: Object.assign(
      { avatar: '', disabled: false, maxSize: avatarUtil.MAX_AVATAR_BYTES },
      options.properties
    ),
    events: [],
    setData(patch) {
      Object.assign(this.data, patch)
    },
    triggerEvent(name, detail) {
      this.events.push({ name, detail })
    }
  }
  Object.keys(config.methods).forEach((name) => {
    instance[name] = config.methods[name]
  })
  if (config.lifetimes && config.lifetimes.attached) {
    config.lifetimes.attached.call(instance)
  }
  return {
    instance,
    calls,
    config,
    storage,
    wx,
    setToken(token) {
      sessionState.token = token
    }
  }
}

const OK_RESPONSE = {
  statusCode: 200,
  data: JSON.stringify({
    code: 200,
    msg: '头像上传成功',
    data: { avatar: 'http://127.0.0.1:8000/static/avatars/abc.png' }
  })
}

test('挂载时只展示持久化 http(s) 地址，临时路径不当作最终头像', () => {
  const a = createHarness({ properties: { avatar: 'https://cdn.test/a.png' } })
  assert.equal(a.instance.data.displayUrl, 'https://cdn.test/a.png')

  const b = createHarness({ properties: { avatar: 'wxfile://tmp_123.png' } })
  assert.equal(b.instance.data.displayUrl, '')
  assert.equal(b.instance.data.defaultText, '👤')
})

test('缓存只对同一用户生效，避免切换账号串头像', () => {
  const hit = createHarness({
    storage: { avatarCache: { userId: '7', avatar: 'https://cdn.test/mine.png' } }
  })
  assert.equal(hit.instance.data.displayUrl, 'https://cdn.test/mine.png')

  const miss = createHarness({
    userId: '8',
    storage: { avatarCache: { userId: '7', avatar: 'https://cdn.test/other.png' } }
  })
  assert.equal(miss.instance.data.displayUrl, '')
})

test('相册选择的图片超过上限时不发请求，只提示', () => {
  const { instance, calls } = createHarness({
    album: { tempFilePath: '/tmp/huge.png', size: 3 * 1024 * 1024 }
  })
  instance.chooseFromAlbum()
  assert.equal(calls.uploads.length, 0)
  assert.equal(instance.data.pendingPath, '')
  assert.match(instance.data.error, /不能超过/)
  assert.match(calls.toasts[0], /不能超过/)
})

test('扩展名不支持的图片在本地被拦住', () => {
  const { instance, calls } = createHarness({
    album: { tempFilePath: '/tmp/anim.gif', size: 2048 }
  })
  instance.chooseFromAlbum()
  assert.equal(instance.data.pendingPath, '')
  assert.equal(calls.uploads.length, 0)
  assert.match(instance.data.error, /JPG/)
})

test('选择后先预览，取消不改动原头像', () => {
  const { instance, calls } = createHarness({
    properties: { avatar: 'https://cdn.test/old.png' },
    album: { tempFilePath: '/tmp/new.png', size: 2048 }
  })
  instance.chooseFromAlbum()
  assert.equal(instance.data.pendingPath, '/tmp/new.png')
  assert.equal(instance.data.displayUrl, 'https://cdn.test/old.png')

  instance.preview()
  assert.equal(calls.previews[0].urls[0], '/tmp/new.png')
  assert.equal(calls.previews[0].current, '/tmp/new.png')

  instance.cancelPending()
  assert.equal(instance.data.pendingPath, '')
  assert.equal(instance.data.displayUrl, 'https://cdn.test/old.png')
  assert.equal(calls.uploads.length, 0)
})

test('确认上传成功后立即回显、写缓存并抛出 updated 事件', () => {
  const { instance, calls, storage } = createHarness({
    properties: { avatar: 'https://cdn.test/old.png' },
    album: { tempFilePath: '/tmp/new.png', size: 2048 },
    uploadResponse: OK_RESPONSE
  })
  instance.chooseFromAlbum()
  instance.confirmUpload()

  const upload = calls.uploads[0]
  assert.equal(upload.name, 'file')
  assert.equal(upload.filePath, '/tmp/new.png')
  assert.match(upload.url, /\/api\/user\/avatar$/)
  assert.equal(upload.header.Authorization, 'Bearer token-1')

  assert.equal(instance.data.displayUrl, 'http://127.0.0.1:8000/static/avatars/abc.png')
  assert.equal(instance.data.pendingPath, '')
  assert.equal(instance.data.uploading, false)
  // 跨 vm 上下文的对象原型不同，逐字段比较即可
  assert.equal(storage.avatarCache.userId, '7')
  assert.equal(storage.avatarCache.avatar, 'http://127.0.0.1:8000/static/avatars/abc.png')
  assert.equal(instance.events[0].name, 'updated')
  assert.equal(instance.events[0].detail.avatar, 'http://127.0.0.1:8000/static/avatars/abc.png')
})

test('上传失败保留原头像与已选图片，可直接重试', () => {
  const { instance, calls } = createHarness({
    properties: { avatar: 'https://cdn.test/old.png' },
    album: { tempFilePath: '/tmp/new.png', size: 2048 },
    uploadResponse: {
      statusCode: 400,
      data: JSON.stringify({ code: 400, msg: '头像图片不能超过 2MB', data: null })
    }
  })
  instance.chooseFromAlbum()
  instance.confirmUpload()

  assert.equal(instance.data.displayUrl, 'https://cdn.test/old.png')
  assert.equal(instance.data.pendingPath, '/tmp/new.png')
  assert.equal(instance.data.uploading, false)
  assert.ok(calls.toasts.length > 0)
  assert.equal(instance.events.length, 0)
})

test('令牌过期走统一跳登录，不把旧头像当成上传成功', () => {
  const { instance, calls } = createHarness({
    properties: { avatar: 'https://cdn.test/old.png' },
    album: { tempFilePath: '/tmp/new.png', size: 2048 },
    uploadResponse: {
      statusCode: 401,
      data: JSON.stringify({ code: 401, msg: 'token 无效或已过期', data: null })
    }
  })
  instance.chooseFromAlbum()
  instance.confirmUpload()

  assert.equal(calls.redirects, 1)
  assert.equal(instance.data.displayUrl, 'https://cdn.test/old.png')
})

test('未登录时不发上传请求，只跳登录', () => {
  const { instance, calls } = createHarness({
    token: '',
    album: { tempFilePath: '/tmp/new.png', size: 2048 }
  })
  instance.chooseFromAlbum()
  instance.confirmUpload()

  assert.equal(calls.uploads.length, 0)
  assert.equal(calls.redirects, 1)
})

test('微信头像先读文件大小再决定是否进入预览', () => {
  const { instance, calls } = createHarness({ wechatSize: 1024 })
  instance.onChooseAvatar({ detail: { avatarUrl: '/tmp/wx.png' } })
  assert.equal(instance.data.pendingPath, '/tmp/wx.png')
  assert.equal(calls.uploads.length, 0)
})

test('上传途中切换账号：旧响应不覆写头像、不写缓存、不抛事件', () => {
  const h = createHarness({
    properties: { avatar: 'https://cdn.test/old.png' },
    album: { tempFilePath: '/tmp/new.png', size: 2048 },
    deferUpload: true
  })
  h.instance.chooseFromAlbum()
  h.instance.confirmUpload()
  assert.equal(h.calls.uploads[0].header.Authorization, 'Bearer token-1')
  assert.equal(h.instance.data.uploading, true)

  // 响应回来前会话已经换了（退出 / 换号）
  h.setToken('token-2')
  h.calls.deferred.success(OK_RESPONSE)

  assert.equal(h.instance.data.displayUrl, 'https://cdn.test/old.png')
  assert.equal(h.instance.data.uploading, false)
  assert.equal(h.instance.data.pendingPath, '')
  assert.equal(h.instance.events.length, 0)
  assert.equal(h.calls.cache, null)
})

test('像素超限与体积超限的提示要分开', () => {
  const pixels = createHarness({
    album: { tempFilePath: '/tmp/big.png', size: 2048 },
    uploadResponse: {
      statusCode: 400,
      data: JSON.stringify({
        code: 400,
        msg: '图片尺寸过大，请选择 4000 万像素以内的图片',
        data: null
      })
    }
  })
  pixels.instance.chooseFromAlbum()
  pixels.instance.confirmUpload()
  assert.match(pixels.instance.data.error, /尺寸/)

  const format = createHarness({
    album: { tempFilePath: '/tmp/fake.png', size: 2048 },
    uploadResponse: {
      statusCode: 400,
      data: JSON.stringify({ code: 400, msg: '图片格式不正确，请选择 JPG/PNG/WEBP 图片', data: null })
    }
  })
  format.instance.chooseFromAlbum()
  format.instance.confirmUpload()
  assert.match(format.instance.data.error, /JPG/)
})

test('提示文案跟随 maxSize 属性，不写死 2MB', () => {
  const { instance } = createHarness({ properties: { maxSize: 1024 * 1024 } })
  assert.equal(instance.data.maxSizeText, '1MB')
})
