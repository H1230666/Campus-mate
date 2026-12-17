// 个人主页：校验登录态并展示用户信息
const API_BASE = "http://127.0.0.1:8000"

function toast(title) {
  wx.showToast({ title, icon: "none" })
}

Page({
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
      wx.redirectTo({ url: "/pages/login/login" })
      return
    }
    wx.request({
      url: API_BASE + "/api/user/info",
      method: "GET",
      header: { Authorization: "Bearer " + token },
      success: res => {
        if (res.statusCode === 401) {
          wx.removeStorageSync("token")
          wx.redirectTo({ url: "/pages/login/login" })
          return
        }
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
          toast(body.msg || "加载失败")
          this.setData({ loading: false })
        }
      },
      fail: () => {
        toast("网络异常，请确认后端已启动")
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
        if (res.statusCode === 401) {
          wx.removeStorageSync("token")
          return this.loadProfile()
        }
        const body = res.data || {}
        if (body.code !== 200 || !body.data) return toast(body.msg || "修改失败")
        this.setData({nickname: body.data.nickname, avatar: body.data.avatar || "", editing: false})
        toast("资料已更新")
      },
      fail: () => toast("保存失败，请重试"),
      complete: () => this.setData({saving: false})
    })
  },

  logout() {
    wx.removeStorageSync("token")
    wx.reLaunch({ url: "/pages/login/login" })
  }
})
