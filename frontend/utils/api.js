const session = require('./session')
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

function requestAsUser(path, data, options = {}) {
  const token = session.currentToken()
  if (!token) {
    session.redirect(undefined, !!wx.getStorageSync('token'))
    return Promise.reject({statusCode: 401, data: {message: '请重新登录'}})
  }
  const header = Object.assign({}, options.header, {Authorization: 'Bearer ' + token})
  return request(path, data, Object.assign({}, options, {header}))
}

module.exports = { request, requestAsUser }
