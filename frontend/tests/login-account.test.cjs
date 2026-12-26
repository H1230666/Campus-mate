const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')

function createHarness(responses) {
  const calls = []
  const state = { resumed: null, toast: null }
  const session = {
    resume(token) {
      state.resumed = token
    }
  }
  const wx = {
    showToast(options) {
      state.toast = options.title
    },
    request(options) {
      calls.push(options)
      const response = responses.shift()
      options.success(response)
      if (options.complete) options.complete()
    },
    login() {}
  }
  let pageConfig
  const sandbox = {
    Page(config) {
      pageConfig = config
    },
    getApp() {
      return { globalData: { apiBaseUrl: 'http://api.test' } }
    },
    wx,
    require(modulePath) {
      if (modulePath === '../../utils/session') return session
      if (modulePath === '../../utils/userFeedback') {
        return {
          fields: new Map([
            ['username', '账号需为3至20位字母、数字或下划线'],
            ['password', '密码需为6至32位，首尾不能有空格']
          ]),
          feedback: (res, fallback) => fallback
        }
      }
      throw new Error(`unexpected require: ${modulePath}`)
    }
  }
  const code = fs.readFileSync(
    path.join(__dirname, '..', 'pages', 'login', 'login.js'),
    'utf8'
  )
  vm.runInNewContext(code, sandbox, { filename: 'pages/login/login.js' })
  const page = Object.assign({}, pageConfig)
  page.data = JSON.parse(JSON.stringify(pageConfig.data))
  page.setData = function setData(patch, callback) {
    Object.assign(this.data, patch)
    if (callback) callback()
  }
  return { page, calls, state }
}

function fillLogin(page) {
  page.data.account = '202426204048'
  page.data.pwd = 'abc123456'
  page.data.isAgree = true
}

test('登录使用 account 字段，学号/手机号可提交', () => {
  const { page, calls, state } = createHarness([
    { statusCode: 200, data: { code: 200, data: { access_token: 'token-1' } } }
  ])
  fillLogin(page)
  page.accountLogin()
  assert.equal(calls.length, 1)
  assert.equal(calls[0].data.account, '202426204048')
  assert.equal(calls[0].data.password, 'abc123456')
  assert.equal(state.resumed, 'token-1')
})

test('旧账号可显式切换为 username 登录', () => {
  const { page, calls, state } = createHarness([
    { statusCode: 200, data: { code: 200, data: { access_token: 'token-legacy' } } }
  ])
  fillLogin(page)
  page.toggleLegacy()
  page.accountLogin()
  assert.equal(calls.length, 1)
  assert.equal(calls[0].data.username, '202426204048')
  assert.equal(calls[0].data.password, 'abc123456')
  assert.equal(state.resumed, 'token-legacy')
})

test('旧后端只接受 username 时自动回退一次', () => {
  const { page, calls, state } = createHarness([
    {
      statusCode: 422,
      data: {
        code: 40001,
        data: [{ loc: ['body', 'username'], type: 'missing', msg: 'Field required' }]
      }
    },
    { statusCode: 200, data: { code: 200, data: { access_token: 'token-2' } } }
  ])
  fillLogin(page)
  page.accountLogin()
  assert.equal(calls.length, 2)
  assert.equal(calls[1].data.username, '202426204048')
  assert.equal(calls[1].data.password, 'abc123456')
  assert.equal(state.resumed, 'token-2')
})
