// 个人资料接口封装：统一带 Bearer、统一错误文案、401 交给 session 处理。
// 请求发出后若会话已切换（token 变化），旧响应一律丢弃，避免上一个账号的资料写进当前页面与缓存。
const session = require('./session')
const { feedback } = require('./userFeedback')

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
        // 迟到响应：期间已换账号或已退出，静默丢弃，不 resolve 也不提示
        if (session.currentToken() !== token) {
          reject({ stale: true })
          return
        }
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
            message: feedback(res, '请求失败，请稍后重试')
          })
          return
        }
        resolve(body.data)
      },
      fail(err) {
        if (session.currentToken() !== token) {
          reject({ stale: true })
          return
        }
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
