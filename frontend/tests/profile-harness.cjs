const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')

function deferred() {
  let resolve, reject
  const promise = new Promise((ok, fail) => { resolve = ok; reject = fail })
  return { promise, resolve, reject }
}

// 加载个人中心页面：profile 工具用真实实现，接口层换成可控的假实现
function load(storage = {}) {
  const store = Object.assign({}, storage)
  const toasts = []
  const relaunch = []
  const requests = []
  const pending = []

  global.wx = {
    getStorageSync: key => (key in store ? store[key] : ''),
    setStorageSync: (key, value) => { store[key] = value },
    removeStorageSync: key => { delete store[key] },
    showToast: opts => toasts.push(opts.title),
    reLaunch: opts => relaunch.push(opts.url),
    stopPullDownRefresh() {}
  }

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
  definition = mount(definition)

  return { view: definition, store, toasts, relaunch, requests, sessionCalls, last: () => requests[requests.length - 1] }
}

// onLoad 只做初始化，测试里显式调用，避免每次加载都自动发请求
function mount(view) {
  view.onLoad()
  return view
}

const tick = () => new Promise(resolve => setImmediate(resolve))

function profilePayload(extra = {}) {
  return Object.assign({
    id: 7,
    username: 'profile01',
    nickname: '测试用户',
    avatar: '',
    phone: '13812345678',
    masked_phone: '138****5678',
    student_id: '20230001',
    interest_tags: ['篮球', '摄影']
  }, extra)
}

module.exports = { load, tick, profilePayload }
