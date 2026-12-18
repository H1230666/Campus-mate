// 广场只读接口，独立处理超时与响应契约，不改动其他成员的登录/发布请求。
const session = require('./session')

function read(path, data, token) {
  return new Promise((resolve, reject) => {
    const app = getApp()
    const baseUrl = app && app.globalData && app.globalData.apiBaseUrl
    if (typeof baseUrl !== 'string' || !baseUrl.trim()) {
      reject({ statusCode: 0, message: '服务尚未准备好，请稍后重试' })
      return
    }
    wx.request({
      url: baseUrl.trim().replace(/\/+$/, '') + path, data: data || {}, method: 'GET', timeout: 10000,
      header: token ? { Authorization: 'Bearer ' + token } : {},
      success(res) {
        if (res.statusCode >= 200 && res.statusCode < 300) resolve(res.data)
        else reject({ statusCode: res.statusCode, message: (res.data || {}).msg || '服务暂时不可用，请稍后重试' })
      },
      fail(err) { reject({ statusCode: 0, message: /timeout/.test(err.errMsg || '') ? '请求超时，请检查网络后重试' : '网络连接失败，请检查网络后重试' }) }
    })
  })
}
function getList(params) {
  return read('/api/invitations', params).then(data => {
    if (!data || !Array.isArray(data.list) || !Number.isInteger(data.total) || data.total < 0 ||
        typeof data.has_more !== 'boolean' || (data.has_more && (typeof data.next_cursor !== 'string' || !data.next_cursor))) {
      throw { statusCode: 502, message: '列表数据异常，请刷新后重试' }
    }
    if (data.list.some(item => !item || !Number.isInteger(item.id) || typeof item.title !== 'string')) {
      throw { statusCode: 502, message: '列表数据异常，请刷新后重试' }
    }
    return data
  })
}
function getDetail(id) {
  return read(`/api/invitations/${id}`, {}, session.currentToken()).then(data => {
    if (!data || data.id !== id || typeof data.title !== 'string' ||
        !['recruiting', 'full', 'finished', 'canceled'].includes(data.display_status) ||
        typeof data.can_join !== 'boolean') {
      throw { statusCode: 502, message: '详情数据异常，请稍后重试' }
    }
    return data
  })
}
module.exports = { getList, getDetail }
