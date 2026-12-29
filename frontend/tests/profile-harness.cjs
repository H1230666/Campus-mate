const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')

function deferred() {
  let resolve, reject
  const promise = new Promise((ok, fail) => { resolve = ok; reject = fail })
  return { promise, resolve, reject }
}

function makeWx(store, toasts, relaunch) {
  return {
    getStorageSync: key => (key in store ? store[key] : ''),
    setStorageSync: (key, value) => { store[key] = value },
    removeStorageSync: key => { delete store[key] },
    showToast: opts => toasts.push(opts.title),
    reLaunch: opts => relaunch.push(opts.url),
    stopPullDownRefresh() {}
  }
}

// 加载个人中心页面：profile 工具用真实实现，接口层换成可控的假实现
function load(storage = {}) {
  const store = Object.assign({}, storage)
  const toasts = []
  const relaunch = []
  const requests = []
  const api = {
    getInfo() {
      const d = deferred()
      requests.push({ method: 'GET', ...d })
      return d.promise
    },
    updateInfo(payload) {
      const d = deferred()
      requests.push({ method: 'PUT', payload, ...d })
      return d.promise
    }
  }
  const sessionCalls = []
  const session = {
    protect(config) { sessionCalls.push('protect'); return config },
    currentToken() { return 'token-1' },
    currentUserId() { return '7' },
    redirect() { sessionCalls.push('redirect') },
    resume() {},
    unauthorized() { sessionCalls.push('unauthorized') }
  }

  global.wx = makeWx(store, toasts, relaunch)
  let definition
  const sandbox = {
    Page(value) { definition = value },
    require(name) {
      if (name.includes('utils/session')) return session
      if (name.includes('utils/user-api')) return api
      if (name.includes('utils/toast')) return require('../utils/toast')
      if (name.includes('utils/profile')) return require('../utils/profile')
      throw new Error('Unexpected dependency: ' + name)
    },
    wx: global.wx,
    getApp: () => ({ globalData: { apiBaseUrl: 'http://localhost:8000' } }),
    getCurrentPages: () => [{ route: 'pages/profile/index', options: {} }],
    setTimeout,
    console
  }
  vm.runInNewContext(
    fs.readFileSync(path.join(__dirname, '../pages/profile/index.js'), 'utf8'),
    sandbox
  )
  definition.data = JSON.parse(JSON.stringify(definition.data))
  definition.setData = values => Object.assign(definition.data, values)
  definition.onLoad()

  return {
    view: definition,
    store,
    toasts,
    relaunch,
    requests,
    sessionCalls,
    last: () => requests[requests.length - 1]
  }
}

// 加载真实的 user-api：用来验证会话切换后的迟到响应被丢弃
function loadUserApi() {
  const state = { token: 'token-A', requests: [], toasts: [], relaunch: [] }
  const store = {}
  global.wx = makeWx(store, state.toasts, state.relaunch)
  global.wx.request = opts => { state.requests.push(opts) }

  const sandbox = {
    module: { exports: {} },
    require(name) {
      if (name === './session') {
        return {
          currentToken: () => state.token,
          redirect: () => { state.redirected = true },
          unauthorized: () => { state.unauthorized = true }
        }
      }
      if (name === './userFeedback') return require('../utils/userFeedback')
      throw new Error('Unexpected dependency: ' + name)
    },
    wx: global.wx,
    getApp: () => ({ globalData: { apiBaseUrl: 'http://localhost:8000' } }),
    Promise, console
  }
  vm.runInNewContext(
    fs.readFileSync(path.join(__dirname, '../utils/user-api.js'), 'utf8'),
    sandbox
  )
  return { api: sandbox.module.exports, state }
}

const tick = () => new Promise(resolve => setImmediate(resolve))

// 与 main 的 UserResponse 契约一致：脱敏值来自 phone_masked，不带完整手机号
function profilePayload(extra = {}) {
  return Object.assign({
    id: 7,
    username: 'u_abc123',
    nickname: '测试用户',
    avatar: '',
    student_id: '20230001',
    phone_masked: '138****1111',
    identity_bound: true,
    interest_tags: ['篮球', '摄影']
  }, extra)
}

module.exports = { load, loadUserApi, tick, profilePayload }
