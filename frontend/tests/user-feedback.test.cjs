const test = require('node:test')
const assert = require('node:assert/strict')
const { feedback } = require('../utils/userFeedback')
test('登录失败区分账号与密码', () => {
  for (const msg of ['账号不存在', '密码错误', '账号已停用']) {
    assert.ok(feedback({ statusCode: 401, data: { msg } }).startsWith(msg))
  }
})
test('资料校验提示按字段定位，不回显原始错误', () => {
  const data = { msg: 'debug', data: [{ loc: ['body', 'nickname'], msg: 'trace' }] }
  assert.match(feedback({ statusCode: 422, data }), /^昵称/)
  assert.equal(feedback({ statusCode: 400, data }, '保存失败'), '保存失败')
  assert.doesNotMatch(feedback({ statusCode: 500, data }), /debug|trace/)
})
