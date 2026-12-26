const login = "/pages/login/login"
const profile = "/pages/profile/index"
const protectedPaths = [profile, "/pages/publish/index", "/pages/register/index", "/pages/drafts/index"]
const {clearProfileCache} = require("./profile")
let pending = false
let target = profile

// Client checks expiry for UX only. The API verifies signature and account status.
function currentSession() {
  const token = wx.getStorageSync("token")
  try {
    const parts = token.split(".")
    if (parts.length !== 3 || !parts[2]) return null
    let base = parts[1].replace(/-/g, "+").replace(/_/g, "/")
    base += "=".repeat((4 - base.length % 4) % 4)
    const bytes = new Uint8Array(wx.base64ToArrayBuffer(base))
    const data = JSON.parse(String.fromCharCode.apply(null, bytes))
    return data.type === "user_id" && Number.isFinite(data.exp) &&
      data.exp * 1000 > Date.now() && /^[1-9]\d*$/.test(data.sub) ? {token, userId: String(data.sub)} : null
  } catch (_) { return null }
}

function currentToken() {
  const session = currentSession()
  return session ? session.token : ""
}

function currentUserId() {
  const session = currentSession()
  return session ? session.userId : ""
}

function redirect(source, expired = true) {
  if (pending) return
  pending = true
  const stack = getCurrentPages()
  const page = source || stack[stack.length - 1] || {}
  const path = "/" + page.route
  const query = Object.entries(page.options || {})
    .filter(([k]) => !/token|password|secret/i.test(k))
    .map(([k,v]) => encodeURIComponent(k) + "=" + encodeURIComponent(v)).join("&")
  target = protectedPaths.includes(path) ? path + (query ? "?" + query : "") : profile
  wx.removeStorageSync("token")
  wx.removeStorageSync("userId")
  // 会话结束即清个人资料与头像缓存，防止切换账号后带出上一个用户的数据
  clearProfileCache()
  wx.reLaunch({
    url: login,
    success: () => wx.showToast({title: expired ? "登录已失效，请重新登录" : "请先登录", icon:"none"}),
    fail: () => { pending = false }
  })
}

function protect(config) {
  for (const event of ["onLoad", "onShow"]) {
    const original = config[event]
    config[event] = function (...args) {
      if (!currentToken()) return redirect(this, !!wx.getStorageSync("token"))
      if (original) return original.apply(this, args)
    }
  }
  return config
}

function resume(token) {
  wx.setStorageSync("token", token)
  wx.removeStorageSync("userId")
  pending = false
  const url = target
  target = profile
  wx.reLaunch({url, fail: () => wx.reLaunch({url:profile})})
}

function unauthorized(token) {
  if (token && token === wx.getStorageSync("token")) redirect()
}

module.exports = {protect, resume, currentToken, currentUserId, redirect, unauthorized}
