const { feedback, fields } = require('../../utils/userFeedback')
const session = require('../../utils/session')
const app = getApp()

function toast(title) {
  wx.showToast({ title, icon: "none" })
}

Page({
  data: {
    mode: 'password',
    phone: '',
    code: '',
    confirmPwd: '',
    cooldown: 0,
    account: "",
    pwd: "",
    isAgree: false,
    loading: false,
    loginAsLegacy: false
  },

  switchMode(e) {
    if (this.data.loading) return
    const mode = e.currentTarget.dataset.mode
    const phone = /^1[3-9]\d{9}$/.test(this.data.account) ? this.data.account : this.data.phone
    clearInterval(this.timer)
    this.setData({ mode, phone, code: '', pwd: '', confirmPwd: '', cooldown: 0 })
  },

  onUnload() {
    clearInterval(this.timer)
    this.closed = true
  },

  onPhoneInput(e) {
    this.setData({ phone: e.detail.value, code: '' })
  },

  onCodeInput(e) {
    this.setData({ code: e.detail.value })
  },

  onConfirmInput(e) {
    this.setData({ confirmPwd: e.detail.value })
  },

  sendCode() {
    if (this.data.loading || this.data.cooldown) return
    const { phone, mode } = this.data
    if (!/^1[3-9]\d{9}$/.test(phone)) return toast('请输入正确的手机号')
    this.post('/api/user/phone-code', { phone, purpose: mode })
  },

  codeSent(data) {
    this.setData({ cooldown: 60 })
    this.timer = setInterval(() => {
      this.setData({ cooldown: this.data.cooldown - 1 })
      if (!this.data.cooldown) clearInterval(this.timer)
    }, 1000)
    if (data.demo_code) {
      wx.showModal({
        title: '本机演示验证码',
        content: data.demo_code + '（5 分钟内有效，仅用于本次操作）',
        showCancel: false
      })
    } else {
      toast('如已绑定该手机号，请查收短信')
    }
  },

  submitCode() {
    if (this.data.loading) return
    const { mode, phone, code, pwd, confirmPwd, isAgree } = this.data
    if (!/^1[3-9]\d{9}$/.test(phone)) return toast('请输入正确的手机号')
    if (!/^\d{6}$/.test(code)) return toast('请输入6位验证码')
    if (mode === 'login') {
      if (!isAgree) return toast('请先勾选用户协议')
      return this.post('/api/user/code-login', { phone, code })
    }
    if (pwd.trim() !== pwd || pwd.length < 6 || pwd.length > 32) {
      return toast('新密码需6至32位，首尾不能有空格')
    }
    if (pwd !== confirmPwd) return toast('两次密码不一致')
    this.post('/api/user/reset-password', { phone, code, password: pwd })
  },

  onAccountInput(e) {
    this.setData({ account: e.detail.value })
  },

  onPwdInput(e) {
    this.setData({ pwd: e.detail.value })
  },

  showTerms() {
    wx.showModal({
      title: '用户协议（课程演示版）',
      content: '校园搭子供同学发布、浏览和参与校园邀约。演示时请使用测试账号和虚构资料。\n\n请妥善保管密码和验证码，尊重他人，不冒用身份、不发布骚扰信息或他人隐私。\n\n发布前请核对时间、地点和人数。计划有变时，请及时取消或退出邀约。',
      showCancel: false,
      confirmText: '关闭'
    })
  },

  showPrivacy() {
    wx.showModal({
      title: '隐私政策（课程演示版）',
      content: '学号和手机号用于绑定账号、登录和找回密码。服务端保存密码哈希，个人中心展示脱敏手机号。\n\n你可以选填兴趣标签、选择并上传头像。邀约广场会展示发布的活动信息，请勿填写私人联系方式。\n\n本机会缓存登录凭证、资料和头像。退出登录会清理这些缓存，服务端仍保留账号和活动记录。需要清理演示数据时，请联系项目组。',
      showCancel: false,
      confirmText: '关闭'
    })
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

    const account = this.data.account.trim()
    if (!/^[A-Za-z0-9_]{3,20}$/.test(account)) {
      toast(fields.get("username"))
      return
    }
    const pwd = this.data.pwd
    if (pwd.length < 6 || pwd.length > 32 || pwd !== pwd.trim()) {
      toast(fields.get("password"))
      return
    }

    this.post("/api/user/login", this.data.loginAsLegacy
      ? { username: account, password: pwd }
      : { account, password: pwd })
  },

  toggleLegacy() {
    this.setData({ loginAsLegacy: !this.data.loginAsLegacy })
  },

  goRegister() {
    wx.navigateTo({ url: "/pages/signup/index" })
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

  // 统一请求处理；兼容 #125 后端合入前只接受 username 的旧登录接口
  post(path, data, retriedLegacy = false) {
    this.setData({ loading: true })
    let skipComplete = false

    wx.request({
      url: app.globalData.apiBaseUrl + path,
      method: "POST",
      data,

      success: res => {
        if (this.closed) return
        const body = res.data || {}

        if (res.statusCode === 200 && body.code === 200) {
          if (path === '/api/user/phone-code') return this.codeSent(body.data || {})
          if (path === '/api/user/reset-password') {
            clearInterval(this.timer)
            this.setData({
              mode: 'password', account: data.phone, loginAsLegacy: false,
              pwd: '', confirmPwd: '', code: '', cooldown: 0
            })
            return toast('重置成功，请用新密码登录')
          }
          this.onLoginSuccess(body.data || {})
        } else if (path !== '/api/user/login' && path !== '/api/user/wx-login') {
          toast(body.msg || '操作失败，请稍后重试')
        } else if (
          !retriedLegacy &&
          path === "/api/user/login" &&
          res.statusCode === 422 &&
          this.isMissingUsername(res)
        ) {
          // 旧后端要求 username；新后端按 #125 使用 account。过渡期自动重试一次。
          skipComplete = true
          this.post(path, { username: data.account, password: data.password }, true)
        } else {
          toast(feedback(res, "登录失败，请稍后重试"))
        }
      },

      fail: () => {
        toast("网络连接失败，请检查网络后重试")
      },

      complete: () => {
        if (!skipComplete) {
          this.setData({ loading: false })
        }
      }
    })
  },

  isMissingUsername(res) {
    const details = res && res.data && res.data.data
    return (
      Array.isArray(details) &&
      details.some(
        (item) =>
          item &&
          item.type === "missing" &&
          Array.isArray(item.loc) &&
          item.loc[item.loc.length - 1] === "username"
      )
    )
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
