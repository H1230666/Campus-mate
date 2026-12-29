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
    showModal(options) {
      state.modal = options.content
    },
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
    clearInterval,
    setInterval,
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

for (const mode of ['login', 'reset']) {
  test('手机号验证流程 ' + mode, () => {
    const { page, calls, state } = createHarness([
      { statusCode: 200, data: { code: 200, data: { demo_code: '012345' } } },
      { statusCode: 200, data: { code: 200, data: { access_token: 'test-token' } } }
    ])
    try {
      page.switchMode({ currentTarget: { dataset: { mode } } })
      page.onPhoneInput({ detail: { value: '13800001111' } })
      page.sendCode()
      page.sendCode()
      assert.equal(calls.length, 1)
      assert.equal(calls[0].data.purpose, mode)
      assert.match(state.modal, /012345/)
      page.onCodeInput({ detail: { value: '012345' } })
      if (mode === 'login') {
        page.toggleAgree()
        page.submitCode()
        assert.match(calls[1].url, /code-login$/)
        assert.equal(state.resumed, 'test-token')
      } else {
        page.onPwdInput({ detail: { value: 'changed123' } })
        page.onConfirmInput({ detail: { value: 'changed123' } })
        page.submitCode()
        assert.match(calls[1].url, /reset-password$/)
        assert.equal(page.data.mode, 'password')
        assert.equal(page.data.pwd, '')
        assert.equal(state.resumed, null)
      }
    } finally {
      page.onUnload()
    }
  })
}

test('阅读两份协议不改变勾选状态', () => {
  const { page, state } = createHarness([])
  page.showTerms()
  assert.match(state.modal, /校园邀约/)
  assert.equal(page.data.isAgree, false)
  page.toggleAgree()
  page.showPrivacy()
  assert.match(state.modal, /手机号/)
  assert.equal(page.data.isAgree, true)
})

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
