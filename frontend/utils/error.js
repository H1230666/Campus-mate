// frontend/utils/error.js
// 业务错误码 → 中文提示（issue #31 / #46）。后端返回 { code, msg, data }，
// 优先用后端 msg；没有 msg 时按 code 兜底，保证用户永远看到中文提示。

const CODE_MESSAGES = {
  0: '',
  400: '请求参数有误',
  401: '登录已失效，请重新登录',
  403: '没有操作权限',
  404: '请求的内容不存在',
  40001: '参数校验失败，请检查填写内容',
  // 邀约模块 420xx
  42001: '邀约不存在或已下线',
  42002: '名额已满，无法加入',
  42003: '你已经加入过该邀约',
  42004: '你还没有加入该邀约',
  42005: '当前状态不允许该操作',
  42006: '邀约已结束，无法继续操作',
  42007: '只有发布者可以修改邀约状态',
  50001: '服务器开小差了，请稍后重试'
}

function bodyOf(response) {
  const body = response && response.data
  return body && typeof body === 'object' ? body : null
}

// 参数校验失败时，从 data[0] 里拼出「字段 + 原因」，便于用户定位
function fieldErrorText(body) {
  const errors = body && body.data
  if (!Array.isArray(errors) || errors.length === 0) {
    return ''
  }
  const first = errors[0] || {}
  const loc = Array.isArray(first.loc) ? first.loc.filter((part) => part !== 'body') : []
  const field = loc.join('.')
  const detail = String(first.msg || '').trim()
  if (field && detail) {
    return `填写有误：${field} ${detail}`
  }
  return detail ? `填写有误：${detail}` : ''
}

/**
 * 从失败响应里提取可展示的中文提示。
 * @param {object} response wx.request 的响应（statusCode + data）
 * @param {string} [fallback] 兜底文案
 */
function messageOf(response, fallback) {
  const body = bodyOf(response)

  if (body && body.code === 40001) {
    const detail = fieldErrorText(body)
    if (detail) return detail
  }
  if (body && body.msg) {
    return String(body.msg)
  }
  if (body && CODE_MESSAGES[body.code]) {
    return CODE_MESSAGES[body.code]
  }
  if (response && CODE_MESSAGES[response.statusCode]) {
    return CODE_MESSAGES[response.statusCode]
  }
  return fallback || '请求失败，请稍后重试'
}

module.exports = { CODE_MESSAGES, messageOf }
