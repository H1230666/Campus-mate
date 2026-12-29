const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')

function createHarness(api) {
  const calls = {}
  const wx = {
    showToast(options) {
      calls.toast = options.title
    },
    navigateBack() {
      calls.navigateBack = (calls.navigateBack || 0) + 1
    },
    redirectTo(options) {
      calls.redirect = options.url
    },
    pageScrollTo() {}
  }
  let pageConfig
  const sandbox = {
    Page(config) {
      pageConfig = config
    },
    wx,
    require(modulePath) {
      if (modulePath === '../../utils/api') return api
      throw new Error(`unexpected require: ${modulePath}`)
    },
    setTimeout(fn) {
      fn()
      return 1
    },
    clearTimeout() {}
  }
  const code = fs.readFileSync(
    path.join(__dirname, '..', 'pages', 'signup', 'index.js'),
    'utf8'
  )
  vm.runInNewContext(code, sandbox, { filename: 'pages/signup/index.js' })
  const page = Object.assign({}, pageConfig)
  page.data = JSON.parse(JSON.stringify(pageConfig.data))
  page.setData = function setData(patch, callback) {
    Object.keys(patch).forEach((key) => {
      if (key.includes('.')) {
        const parts = key.split('.')
        let target = this.data
        for (let i = 0; i < parts.length - 1; i += 1) {
          target = target[parts[i]]
        }
        target[parts[parts.length - 1]] = patch[key]
      } else {
        this.data[key] = patch[key]
      }
    })
    if (callback) callback()
  }
  return { page, calls }
}

test('逐位输入学号和手机号时保留焦点，旧输入框失焦不打断新焦点', () => {
  const { page } = createHarness({})
  page.focusFirstError({ studentId: '请输入学号' })
  for (const digit of '00123456') {
    page.onStudentIdInput({ detail: { value: page.data.studentId + digit } })
    assert.equal(page.data.focusField, 'studentId')
  }
  assert.equal(page.data.studentId, '00123456')
  page.focusFirstError({ phone: '请输入手机号' })
  page.onFieldBlur({ currentTarget: { id: 'studentId' } })
  for (const digit of '13800000000') {
    page.onPhoneInput({ detail: { value: page.data.phone + digit } })
    assert.equal(page.data.focusField, 'phone')
  }
  page.onFieldBlur({ currentTarget: { id: 'phone' } })
  assert.equal(page.data.focusField, '')
})

function fillValid(page) {
  Object.assign(page.data, {
    studentId: '202426204048',
    phone: '13800138000',
    nickname: '测试用户',
    password: 'abc123456',
    confirmPassword: 'abc123456'
  })
}

test('注册表单校验失败时不发请求，并给出字段错误', () => {
  let requests = 0
  const { page } = createHarness({
    request() {
      requests += 1
    }
  })
  page.data.studentId = '123'
  page.data.phone = '123'
  page.data.nickname = '<script>'
  page.data.password = '123'
  page.data.confirmPassword = '456'
  page.submit()
  assert.equal(requests, 0)
  assert.ok(page.data.errors.studentId)
  assert.ok(page.data.errors.phone)
  assert.ok(page.data.errors.nickname)
  assert.ok(page.data.errors.password)
  assert.ok(page.data.errors.confirmPassword)
})

test('注册提交只发送一次，字段符合 #125 约定，成功后清空密码', async () => {
  let requests = 0
  let payload
  const { page, calls } = createHarness({
    request(path, data) {
      requests += 1
      payload = { path, data }
      return Promise.resolve({ code: 200, msg: '注册成功', data: {} })
    }
  })
  fillValid(page)
  page.submit()
  page.submit()
  assert.equal(requests, 1)
  await new Promise((resolve) => setImmediate(resolve))
  assert.equal(payload.path, '/api/user/register')
  assert.equal(payload.data.student_id, '202426204048')
  assert.equal(payload.data.phone, '13800138000')
  assert.equal(payload.data.nickname, '测试用户')
  assert.equal(payload.data.password, 'abc123456')
  assert.deepEqual(Object.keys(payload.data).sort(), [
    'nickname',
    'password',
    'phone',
    'student_id'
  ])
  assert.equal(page.data.password, '')
  assert.equal(page.data.confirmPassword, '')
  assert.equal(page.data.submitting, false)
  assert.equal(calls.navigateBack, 1)
})

test('重复学号映射到学号字段，不把服务端原始内容展示给用户', async () => {
  const { page, calls } = createHarness({
    request: () => Promise.reject({ statusCode: 400, data: { msg: '学号已绑定' } })
  })
  fillValid(page)
  page.submit()
  await new Promise((resolve) => setImmediate(resolve))
  assert.match(page.data.errors.studentId, /学号/)
  assert.doesNotMatch(String(calls.toast || ''), /学号已绑定/)
  assert.equal(page.data.submitting, false)
})

test('服务端 422 只按字段显示本地中文提示', async () => {
  const { page } = createHarness({
    request: () =>
      Promise.reject({
        statusCode: 422,
        data: {
          code: 40001,
          msg: '参数校验失败',
          data: [{ loc: ['body', 'phone'], msg: 'trace', type: 'value_error' }]
        }
      })
  })
  fillValid(page)
  page.submit()
  await new Promise((resolve) => setImmediate(resolve))
  assert.match(page.data.errors.phone, /手机号/)
  assert.doesNotMatch(page.data.errors.phone, /trace/)
  assert.equal(page.data.submitting, false)
})

test('断网提示中文并可保留表单重试', async () => {
  const { page, calls } = createHarness({
    request: () => Promise.reject({ errMsg: 'request:fail timeout' })
  })
  fillValid(page)
  page.submit()
  await new Promise((resolve) => setImmediate(resolve))
  assert.equal(calls.toast, '网络连接失败，请检查网络后重试')
  assert.equal(page.data.submitting, false)
  assert.equal(page.data.studentId, '202426204048')
  assert.equal(page.data.password, 'abc123456')
})

test('服务异常不回显后端错误内容', async () => {
  const { page, calls } = createHarness({
    request: () => Promise.reject({ statusCode: 500, data: { msg: 'Traceback debug' } })
  })
  fillValid(page)
  page.submit()
  await new Promise((resolve) => setImmediate(resolve))
  assert.equal(calls.toast, '服务暂时不可用，请稍后重试')
  assert.doesNotMatch(String(calls.toast || ''), /Traceback|debug/)
  assert.equal(page.data.submitting, false)
})

test('学号不能使用手机号形状，密码显隐可切换', () => {
  let requests = 0
  const { page } = createHarness({
    request() {
      requests += 1
    }
  })
  page.data.studentId = '13800138000'
  page.data.phone = '13800138000'
  page.data.nickname = '测试用户'
  page.data.password = 'abc123456'
  page.data.confirmPassword = 'abc123456'
  page.submit()
  assert.equal(requests, 0)
  assert.match(page.data.errors.studentId, /学号/)
  page.togglePassword()
  page.toggleConfirm()
  assert.equal(page.data.showPassword, true)
  assert.equal(page.data.showConfirm, true)
})
