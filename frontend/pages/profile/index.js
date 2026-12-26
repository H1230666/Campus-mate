const session = require('../../utils/session')
const userApi = require('../../utils/user-api')
const profileUtil = require('../../utils/profile')
const { showToast } = require('../../utils/toast')

const NICKNAME_PATTERN = /^[一-鿿a-zA-Z0-9_-]{1,32}$/
const AVATAR_PATTERN = /^https:\/\/[A-Za-z0-9.-]+\/[^\s<>]+$/

// 个人中心：学号与手机号只读展示脱敏值，昵称、头像与兴趣标签可编辑。
// 编辑态一律走 draftTags，只有保存成功才回写展示数据，取消与失败都不影响已保存的标签。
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
    identityBound: false,
    bindingHint: "",
    tags: [],
    tagsText: "",
    editing: false,
    saving: false,
    nameInput: "",
    imageInput: "",
    draftTags: [],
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
      this.setData(Object.assign({ loading: false }, view))
    }).catch(err => {
      // 换账号或退出后返回的旧响应，直接丢弃，不动当前页面
      if (this.disposed || (err && err.stale)) return
      this.setData({ loading: false, error: (err && err.message) || "资料加载失败，请下拉重试" })
    })
  },

  goEdit() {
    if (this.data.loading || this.data.saving) return
    this.setData({
      editing: true,
      nameInput: this.data.nickname,
      imageInput: this.data.avatar,
      draftTags: this.data.tags.slice(),
      tagsInput: "",
      tagError: ""
    })
  },

  editName(e) {
    this.setData({ nameInput: e.detail.value })
  },

  editImage(e) {
    this.setData({ imageInput: e.detail.value })
  },

  editTags(e) {
    this.setData({ tagsInput: e.detail.value, tagError: "" })
  },

  // 只改草稿，不动 data.tags
  addTag() {
    const input = (this.data.tagsInput || "").trim()
    if (!input) return
    const merged = profileUtil.normalizeTags(this.data.draftTags.concat(input.split(/[,，;；、\s]+/)))
    if (merged.error) {
      this.setData({ tagError: merged.error })
      return
    }
    this.setData({ draftTags: merged.tags, tagsInput: "", tagError: "" })
  },

  removeTag(e) {
    if (this.data.saving) return
    const index = Number(e.currentTarget.dataset.index)
    const draft = this.data.draftTags.slice()
    if (!Number.isInteger(index) || index < 0 || index >= draft.length) return
    draft.splice(index, 1)
    this.setData({ draftTags: draft, tagError: "" })
  },

  // 取消只丢弃草稿，已保存的昵称与标签原样保留
  cancelEdit() {
    if (this.data.saving) return
    this.setData({ editing: false, draftTags: [], tagsInput: "", tagError: "", nameInput: "", imageInput: "" })
  },

  saveProfile() {
    if (this.data.saving) return
    const nickname = (this.data.nameInput || "").trim()
    const avatar = (this.data.imageInput || "").trim()
    const tagsResult = profileUtil.normalizeTags(this.data.draftTags)

    if (!NICKNAME_PATTERN.test(nickname)) {
      return showToast("昵称限1至32个汉字、字母、数字、下划线或短横线")
    }
    if (avatar && (avatar.length > 255 || !AVATAR_PATTERN.test(avatar))) {
      return showToast("请填写有效的 HTTPS 图片链接")
    }
    if (tagsResult.error) return this.setData({ tagError: tagsResult.error })

    this.setData({ saving: true })
    return userApi.updateInfo({
      nickname: nickname,
      avatar: avatar || null,
      interest_tags: tagsResult.tags
    }).then(payload => {
      if (this.disposed) return
      const view = profileUtil.buildProfileView(payload)
      profileUtil.rememberProfile(payload)
      this.setData(Object.assign({
        editing: false,
        draftTags: [],
        tagsInput: "",
        tagError: ""
      }, view))
      showToast("资料已保存")
    }).catch(err => {
      // 失败保留草稿与已保存资料，用户可原地改完重试
      if (this.disposed || (err && err.stale)) return
      this.setData({ tagError: (err && err.message) || "保存失败，请重试" })
    }).then(() => {
      if (!this.disposed) this.setData({ saving: false })
    })
  },

  // #127 头像组件合入后由组件的成功回调调用，参数是服务端持久化后的地址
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
