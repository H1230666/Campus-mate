const session = require('../../utils/session')
const userApi = require('../../utils/user-api')
const profileUtil = require('../../utils/profile')
const { showToast } = require('../../utils/toast')

const NICKNAME_PATTERN = /^[一-鿿a-zA-Z0-9_-]{1,32}$/

// 个人中心：只读展示学号与脱敏手机号，昵称与兴趣标签可编辑
Page(session.protect({
  data: {
    loading: true,
    error: "",
    nickname: "",
    avatar: "",
    studentId: "",
    studentIdBound: false,
    phoneMasked: "",
    phoneBound: false,
    tags: [],
    tagsText: "",
    bindingHint: "",
    editing: false,
    saving: false,
    nameInput: "",
    tagsInput: "",
    tagError: ""
  },

  onLoad() {
    this.disposed = false
  },

  onUnload() {
    this.disposed = true
  },

  onShow() {
    this.loadProfile()
  },

  onPullDownRefresh() {
    this.loadProfile().then(() => wx.stopPullDownRefresh && wx.stopPullDownRefresh())
  },

  loadProfile() {
    this.setData({ loading: true, error: "" })
    return userApi.getInfo().then(payload => {
      if (this.disposed) return
      const view = profileUtil.buildProfileView(payload)
      profileUtil.rememberProfile(payload)
      this.setData({
        nickname: view.nickname,
        avatar: view.avatar,
        studentId: view.studentId,
        studentIdBound: view.studentIdBound,
        phoneMasked: view.phoneMasked,
        phoneBound: view.phoneBound,
        tags: view.tags,
        tagsText: view.tagsText,
        bindingHint: view.bindingHint,
        loading: false
      })
    }).catch(err => {
      if (this.disposed) return
      const message = (err && err.message) || "资料加载失败，请下拉重试"
      this.setData({ loading: false, error: message })
      if (err && err.statusCode !== 401) showToast(message)
    })
  },

  goEdit() {
    if (this.data.loading || this.data.saving) return
    this.setData({
      editing: true,
      nameInput: this.data.nickname,
      tagsInput: "",
      tagError: ""
    })
  },

  cancelEdit() {
    if (this.data.saving) return
    this.setData({ editing: false, tagsInput: "", tagError: "" })
  },

  editName(e) {
    this.setData({ nameInput: e.detail.value })
  },

  editTags(e) {
    this.setData({ tagsInput: e.detail.value, tagError: "" })
  },

  addTag() {
    const input = (this.data.tagsInput || "").trim()
    if (!input) return
    const merged = profileUtil.normalizeTags(this.data.tags.concat(input.split(/[,，;；、\s]+/)))
    if (merged.error) {
      this.setData({ tagError: merged.error })
      return
    }
    this.setData({ tags: merged.tags, tagsText: merged.tags.join("、"), tagsInput: "", tagError: "" })
  },

  removeTag(e) {
    if (this.data.saving) return
    const index = Number(e.currentTarget.dataset.index)
    const tags = this.data.tags.slice()
    if (!Number.isInteger(index) || index < 0 || index >= tags.length) return
    tags.splice(index, 1)
    this.setData({ tags: tags, tagsText: tags.join("、"), tagError: "" })
  },

  // 保存失败时不动 data 里的既有资料，编辑内容留在输入框里方便重试
  saveProfile() {
    if (this.data.saving) return
    const nickname = (this.data.nameInput || "").trim()
    const tagsResult = profileUtil.normalizeTags(this.data.tags)
    if (!NICKNAME_PATTERN.test(nickname)) {
      return showToast("昵称限1至32个汉字、字母、数字、下划线或短横线")
    }
    if (tagsResult.error) return this.setData({ tagError: tagsResult.error })

    this.setData({ saving: true })
    return userApi.updateInfo({ nickname: nickname, interest_tags: tagsResult.tags }).then(payload => {
      if (this.disposed) return
      const view = profileUtil.buildProfileView(payload)
      profileUtil.rememberProfile(payload)
      this.setData({
        nickname: view.nickname,
        avatar: view.avatar,
        studentId: view.studentId,
        studentIdBound: view.studentIdBound,
        phoneMasked: view.phoneMasked,
        phoneBound: view.phoneBound,
        tags: view.tags,
        tagsText: view.tagsText,
        bindingHint: view.bindingHint,
        editing: false,
        tagsInput: "",
        tagError: ""
      })
      showToast("资料已保存")
    }).catch(err => {
      if (this.disposed) return
      const message = (err && err.message) || "保存失败，请重试"
      this.setData({ tagError: message })
      if (err && err.statusCode !== 401) showToast(message)
    }).then(() => {
      if (!this.disposed) this.setData({ saving: false })
    })
  },

  // #127 头像组件落地后由组件的成功回调调用，参数是服务端持久化后的地址
  onAvatarUpdated(url) {
    const avatar = String(url || "")
    if (!avatar) return
    this.setData({ avatar: avatar })
    const cached = profileUtil.readProfileCache()
    if (cached) {
      cached.avatar = avatar
      try {
        wx.setStorageSync("profileCache", cached)
      } catch (_) {}
    }
  },

  logout() {
    if (this.data.saving) return
    // 令牌、资料、头像缓存一并清掉，避免下一个账号看到上一个用户的数据
    profileUtil.clearProfileCache()
    wx.removeStorageSync("userId")
    wx.removeStorageSync("token")
    wx.reLaunch({ url: "/pages/login/login" })
  }
}))
