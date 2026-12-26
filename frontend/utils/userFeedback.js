// 只展示本地文案，避免把服务器响应、英文校验信息或调试细节直接显示给用户。
const fields = new Map([
  ['username', '账号需为3至20位字母、数字或下划线'],
  ['password', '密码需为6至32位，首尾不能有空格'],
  ['nickname', '昵称需为1至32个汉字、字母、数字、下划线或短横线'],
  ['avatar', '请输入有效的 HTTPS 图片地址，最多255个字符'],
  ['phone', '请输入正确的11位手机号'],
  ['interest_tags', '最多5个兴趣标签，总长度不超过128个字符'],
  ['code', '微信授权码无效，请重新授权']
])

function feedback(res, fallback) {
  const body = res.data || {}
  if (res.statusCode === 501) return '微信登录暂不可用，请使用账号密码'
  if (res.statusCode >= 500) return '服务暂时不可用，请稍后重试'
  if (res.statusCode === 401) {
    if (body.msg === '账号不存在') return '账号不存在，请检查账号'
    if (body.msg === '密码错误') return '密码错误，请重新输入'
    if (body.msg === '账号已停用') return '账号已停用，请联系管理员'
  }
  if (body.msg === '用户名已存在') return '账号已被使用，请更换账号'
  if (res.statusCode === 422 || body.code === 40001) {
    const first = Array.isArray(body.data) && body.data[0]
    const loc = first && first.loc
    return fields.get(Array.isArray(loc) && loc[1]) || '请检查填写内容后重试'
  }
  return fallback
}

module.exports = { feedback, fields }
