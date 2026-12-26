// 个人资料接口封装：统一带 Bearer 令牌，401 交给 session 处理，避免页面各写一套
const session = require('./session')

function request(path, method, data) {
  return new Promise((resolve, reject) => {
    const token = session.currentToken()
    if (!token) {
      session.redirect()
      reject({ statusCode: 401, message: '请先登录' })
      return
    }
    wx.request({
      url: getApp().globalData.apiBaseUrl + path,
      method,
      data,
      header: { Authorization: 'Bearer ' + token },
      success(res) {
        if (res.statusCode === 401) {
          session.unauthorized(token)
          reject({ statusCode: 401, message: '登录已失效，请重新登录' })
          return
        }
        const body = res.data || {}
        if (res.statusCode !== 200 || body.code !== 200 || !body.data) {
          reject({
            statusCode: res.statusCode,
            code: body.code,
            message: body.msg || '请求失败，请稍后重试'
          })
          return
        }
        resolve(body.data)
      },
      fail(err) {
        reject({ statusCode: 0, message: (err && err.errMsg) || '网络异常，请稍后重试' })
      }
    })
  })
}

module.exports = {
  getInfo() {
    return request('/api/user/info', 'GET')
  },
  updateInfo(payload) {
    return request('/api/user/info', 'PUT', payload)
  }
}
