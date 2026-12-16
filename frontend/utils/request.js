// frontend/utils/request.js
// 统一请求层（issue #31 / #46）：解析后端 { code, msg, data }，把错误码翻成中文 toast。

const toast = require('./toast')
const errors = require('./error')

const DEFAULT_FALLBACK = '请求失败，请稍后重试'
let redirecting = false

function baseUrl() {
  const app = getApp()
  return (app && app.globalData && app.globalData.apiBaseUrl) || 'http://127.0.0.1:8000'
}

// 401 只跳一次登录页，避免并发请求各弹一次
function goLogin() {
  if (redirecting) return
  redirecting = true
  wx.navigateTo({
    url: '/pages/login/login',
    complete() {
      setTimeout(() => {
        redirecting = false
      }, 800)
    }
  })
}

/**
 * 发起请求。
 * @param {object} options { url, data, method, header, silent }
 *   silent=true 时只 reject 不弹提示，交给页面自己决定怎么展示
 */
function request(options) {
  const opts = options || {}
  const silent = !!opts.silent
  const header = Object.assign({ 'content-type': 'application/json' }, opts.header || {})

  return new Promise((resolve, reject) => {
    wx.request({
      url: `${baseUrl()}${opts.url || ''}`,
      method: (opts.method || 'GET').toUpperCase(),
      data: opts.data || {},
      header,
      success(res) {
        const body = res.data && typeof res.data === 'object' ? res.data : null

        if (res.statusCode >= 200 && res.statusCode < 300) {
          // 约定：业务响应带 code 且非 0 视为失败（HTTP 200 包错误码的老接口）
          if (body && typeof body.code === 'number' && body.code !== 0) {
            if (!silent) toast.show(errors.messageOf(res, DEFAULT_FALLBACK))
            reject(res)
            return
          }
          resolve(res.data)
          return
        }

        if (res.statusCode === 401) {
          if (!silent) toast.show(errors.messageOf(res, '登录已失效，请重新登录'))
          goLogin()
          reject(res)
          return
        }

        if (!silent) toast.show(errors.messageOf(res, DEFAULT_FALLBACK))
        reject(res)
      },
      fail(err) {
        const message = '网络请求失败，请检查网络'
        if (!silent) toast.show(message)
        reject({ statusCode: 0, data: { code: -1, msg: message }, error: err })
      }
    })
  })
}

/**
 * 带临时登录身份的请求：登录接口（issue #2）合入前用 userId + X-User-Id 模拟登录态。
 * 没有 userId 时不再静默回退到 1，否则所有未登录用户都会写进同一个账号。
 */
function requestAsUser(path, data, options) {
  const userId = wx.getStorageSync('userId')
  if (!userId) {
    toast.show('请先登录后再操作')
    return Promise.reject({
      statusCode: 401,
      data: { code: 40101, msg: '未登录，请先登录' }
    })
  }
  const opts = options || {}
  const header = Object.assign({ 'X-User-Id': String(userId) }, opts.header || {})
  return request(Object.assign({}, opts, { url: path, data, header }))
}

module.exports = { request, requestAsUser }
