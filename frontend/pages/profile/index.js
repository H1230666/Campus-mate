const { feedback } = require('../../utils/userFeedback')
const session = require('../../utils/session')
// 个人主页：校验登录态并展示用户信息
const API_BASE = getApp().globalData.apiBaseUrl

function toast(title) {
  wx.showToast({ title, icon: "none" })
}

Page(session.protect({
  data: {
    username: "",
    nickname: "",
    avatar: "",
    tags: [],
    editing: false,
    saving: false,
    loading: true
  },

  onShow() {
    this.loadProfile()
  },

  // 拉取个人信息；token 缺失或失效都退回登录页
  loadProfile() {
    const token = wx.getStorageSync("token")
    if (!token) {
      session.redirect(this, false)
      return
    }
    wx.request({
      url: API_BASE + "/api/user/info",
      method: "GET",
      header: { Authorization: "Bearer " + token },
      success: res => {
        if (res.statusCode === 401) return session.unauthorized(token)
        const body = res.data || {}
        if (body.code === 200) {
          const d = body.data || {}
          this.setData({
            username: d.username || "",
            nickname: d.nickname || "校园搭子用户",
            avatar: d.avatar || "",
            tags: d.interest_tags || [],
            loading: false
          })
        } else {
          toast(feedback(res, "资料加载失败，请稍后重试"))
          this.setData({ loading: false })
        }
      },
      fail: () => {
        toast("网络连接失败，请检查网络后重试")
        this.setData({ loading: false })
      }
    })
  },

  goEdit() {
    if (this.data.loading) return
    this.setData({editing: true, nameInput: this.data.nickname, imageInput: this.data.avatar})
  },
  editName(e) { this.setData({nameInput: e.detail.value}) },
  editImage(e) { this.setData({imageInput: e.detail.value}) },
  cancelEdit() { if (!this.data.saving) this.setData({editing: false}) },
  saveProfile() {
    if (this.data.saving) return
    const nickname = this.data.nameInput
    const avatar = this.data.imageInput.trim()
    if (!/^[一-鿿a-zA-Z0-9_-]{1,32}$/.test(nickname)) {
      return toast("昵称限1至32个汉字、字母、数字、下划线或短横线")
    }
    if (avatar && (avatar.length > 255 || !/^https:\/\/[A-Za-z0-9.-]+\/[^\s<>]+$/.test(avatar))) {
      return toast("请填写有效的 HTTPS 图片链接")
    }
    const token = wx.getStorageSync("token")
    if (!token) return this.loadProfile()
    this.setData({saving: true})
    wx.request({
      url: API_BASE + "/api/user/info",
      method: "PUT",
      header: {Authorization: "Bearer " + token},
      data: {nickname, avatar: avatar || null},
      success: res => {
        if (token !== wx.getStorageSync("token")) return
        if (res.statusCode === 401) return session.unauthorized(token)
        const body = res.data || {}
        if (body.code !== 200 || !body.data) return toast(feedback(res, "请检查昵称和头像地址后重试"))
        this.setData({nickname: body.data.nickname, avatar: body.data.avatar || "", editing: false})
        toast("资料已更新")
      },
      fail: () => toast("保存失败，请重试"),
      complete: () => this.setData({saving: false})
    })
  },

  logout() {
    wx.removeStorageSync("userId")
    wx.removeStorageSync("token")
    wx.reLaunch({ url: "/pages/login/login" })
  }
}))
