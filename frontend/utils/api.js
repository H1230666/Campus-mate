const app = getApp()

function toast(title) {
  wx.showToast({ title, icon: 'none', duration: 2000 })
}

/**
 * 统一登录头（issue #70 / 评审 #103）：
 * - #109 之后登录页写的是 token，优先使用 Authorization: Bearer <token>；
 * - 开发联调期若只有旧缓存 userId，则退化为 X-User-Id（后端仅 dev/test 接受）。
 */
function authHeader() {
  const token = wx.getStorageSync('token')
  if (token) return { Authorization: `Bearer ${token}` }
  const userId = wx.getStorageSync('userId')
  if (userId) return { 'X-User-Id': String(userId) }
  return {}
}

function hasLogin() {
  return !!(wx.getStorageSync('token') || wx.getStorageSync('userId'))
}

function request(path, data, options) {
  const opts = options || {}
  const method = opts.method || 'GET'
  const header = Object.assign(
    { 'content-type': 'application/json' },
    authHeader(),
    opts.header || {}
  )

  return new Promise((resolve, reject) => {
    wx.request({
      url: `${app.globalData.apiBaseUrl}${path}`,
      data: data || {},
      method,
      header,
      success(res) {
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res.data)
        } else {
          reject(res)
        }
      },
      fail(err) {
        reject(err)
      }
    })
  })
}

/**
 * 带登录身份的写请求。
 * 没有 token / userId 时不再静默回退到固定账号，直接提示登录。
 * 业务错误（409/403 等）由页面自行 toast，避免重复提示。
 */
function requestAsUser(path, data, options) {
  if (!hasLogin()) {
    toast('请先登录后再操作')
    return Promise.reject({
      statusCode: 401,
      data: { code: 40101, msg: '未登录，请先登录' }
    })
  }
  return request(path, data, options)
}

module.exports = { request, requestAsUser }
