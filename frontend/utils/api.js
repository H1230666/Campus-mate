const session = require('./session')
const { showToast } = require('./toast')
const app = getApp()

function request(path, data, options) {
  const opts = options || {}
  const method = opts.method || 'GET'
  const header = Object.assign({ 'content-type': 'application/json' }, opts.header || {})

  return new Promise((resolve, reject) => {
    wx.request({
      url: `${app.globalData.apiBaseUrl}${path}`,
      data: data || {},
      method,
      header,
      success(res) {
        if (res.statusCode === 401 && header.Authorization) session.unauthorized(header.Authorization.slice(7))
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
 * 未登录时走统一 toast 队列提示并跳登录页，不再静默回退到固定账号；
 * 业务错误（409/403 等）由页面自行 toast，避免重复提示。
 */
function requestAsUser(path, data, options = {}) {
  const token = session.currentToken()
  if (!token) {
    showToast('请先登录后再操作')
    session.redirect(undefined, !!wx.getStorageSync('token'))
    return Promise.reject({ statusCode: 401, data: { code: 40101, msg: '未登录，请先登录' } })
  }
  const header = Object.assign({}, options.header, { Authorization: 'Bearer ' + token })
  return request(path, data, Object.assign({}, options, { header }))
}

module.exports = { request, requestAsUser }
