const session = require('../../utils/session')
const app = getApp()

function toast(title) {
  wx.showToast({ title, icon: "none" })
}

Page({
  data: {
    account: "",
    pwd: "",
    isAgree: false,
    loading: false
  },

  onAccountInput(e) {
    this.setData({ account: e.detail.value })
  },

  onPwdInput(e) {
    this.setData({ pwd: e.detail.value })
  },

  toggleAgree() {
    this.setData({ isAgree: !this.data.isAgree })
  },

  // 账号密码登录
  accountLogin() {
    if (this.data.loading) return

    if (!this.data.isAgree) {
      toast("请先勾选用户协议")
      return
    }

    if (!this.data.account || !this.data.pwd) {
      toast("请输入账号和密码")
      return
    }

    this.post("/api/user/login", {
      username: this.data.account.trim(),
      password: this.data.pwd
    })
  },

  // 微信一键登录
  handleLogin() {
    if (this.data.loading) return

    if (!this.data.isAgree) {
      toast("请先勾选用户协议")
      return
    }

    wx.login({
      success: res => {
        if (!res.code) {
          toast("获取微信授权码失败，请重试")
          return
        }

        this.post("/api/user/wx-login", { code: res.code })
      },

      // 用户拒绝授权、微信客户端异常都会走到这里
      fail: () => {
        toast("已取消微信授权，可改用账号密码登录")
      }
    })
  },

  // 统一请求处理
  post(path, data) {
    this.setData({ loading: true })

    wx.request({
      url: app.globalData.apiBaseUrl + path,
      method: "POST",
      data,

      success: res => {
        const body = res.data || {}

        if (res.statusCode === 200 && body.code === 200) {
          this.onLoginSuccess(body.data || {})
        } else {
          toast(body.msg || "登录失败，请检查账号或密码")
        }
      },

      fail: () => {
        toast("网络异常，请确认后端服务已启动")
      },

      complete: () => {
        this.setData({ loading: false })
      }
    })
  },

  // 登录成功：统一读取 access_token 并跳转个人主页
  onLoginSuccess(data) {
    const token = data.access_token

    if (!token) {
      toast("登录凭证获取失败，请重新登录")
      return
    }

    session.resume(token)
  }
})
