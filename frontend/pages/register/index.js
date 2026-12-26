const { feedback, fields } = require('../../utils/userFeedback')
const session = require('../../utils/session')
// 注册 / 完善资料：首次微信登录后补充昵称与兴趣标签
const API_BASE = getApp().globalData.apiBaseUrl

function toast(title) {
  wx.showToast({ title, icon: "none" })
}

Page(session.protect({
  data: {
    nickname: "",
    tags: ""
  },

  onNicknameInput(e) {
    this.setData({ nickname: e.detail.value })
  },

  onTagsInput(e) {
    this.setData({ tags: e.detail.value })
  },

  submit() {
    const token = wx.getStorageSync("token")
    if (!token) {
      session.redirect(this, false)
      return
    }

    const nickname = this.data.nickname.trim()
    if (!/^[一-鿿a-zA-Z0-9_-]{1,32}$/.test(nickname)) {
      toast(fields.get("nickname"))
      return
    }

    const tags = this.data.tags
      .split(/[,，]/)
      .map(s => s.trim())
      .filter(Boolean)
    if (tags.length > 5 || tags.join(",").length > 128) {
      toast(fields.get("interest_tags"))
      return
    }

    wx.request({
      url: API_BASE + "/api/user/info",
      method: "PUT",
      header: { Authorization: "Bearer " + token },
      data: { nickname, interest_tags: tags },
      success: res => {
        if (res.statusCode === 401) return session.unauthorized(token)
        const body = res.data || {}
        if (res.statusCode === 200 && body.code === 200) {
          wx.showToast({ title: "保存成功" })
          setTimeout(() => wx.navigateBack(), 600)
        } else {
          toast(feedback(res, "请检查昵称和兴趣标签后重试"))
        }
      },
      fail: () => toast("网络连接失败，请检查网络后重试")
    })
  }
}))
