const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')

function createTimers() {
  let nextId = 1
  const tasks = new Map()
  return {
    setTimeout(fn, ms) {
      const id = nextId++
      tasks.set(id, { fn, ms })
      return id
    },
    clearTimeout(id) {
      tasks.delete(id)
    },
    has(id) {
      return tasks.has(id)
    }
  }
}

function createHarness(api, timers) {
  const storage = {}
  const wx = {
    getStorageSync(key) {
      return storage[key]
    },
    setStorageSync(key, value) {
      storage[key] = value
    },
    removeStorageSync(key) {
      delete storage[key]
    },
    showToast() {},
    navigateBack() {},
    navigateTo() {},
    redirectTo() {},
    pageScrollTo() {}
  }

  const session = { exports: {} }
  wx.base64ToArrayBuffer = value => Uint8Array.from(Buffer.from(value, 'base64')).buffer
  vm.runInNewContext(
    fs.readFileSync(path.join(__dirname, '..', 'utils', 'session.js'), 'utf8'),
    { module: session, wx }
  )
  let pageConfig
  const sandbox = {
    Page(config) {
      pageConfig = config
    },
    wx,
    require(modulePath) {
      if (modulePath === '../../utils/session') return session.exports
      if (modulePath === '../../utils/api') return api
      throw new Error(`unexpected require: ${modulePath}`)
    },
    setTimeout: timers.setTimeout,
    clearTimeout: timers.clearTimeout,
    console
  }

  const code = fs.readFileSync(
    path.join(__dirname, '..', 'pages', 'publish', 'index.js'),
    'utf8'
  )
  vm.runInNewContext(code, sandbox, { filename: 'pages/publish/index.js' })

  const page = Object.assign({}, pageConfig)
  page.data = JSON.parse(JSON.stringify(pageConfig.data))
  page.draftKey = 'publish_draft_test'
  page.published = false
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
  return { page, storage }
}

function fillValidForm(page) {
  const tomorrow = new Date(Date.now() + 24 * 60 * 60 * 1000)
  const pad = (value) => (value < 10 ? `0${value}` : `${value}`)
  page.data.form = {
    title: '周末羽毛球搭子',
    type: 'sport',
    location: '东区体育馆',
    date: `${tomorrow.getFullYear()}-${pad(tomorrow.getMonth() + 1)}-${pad(
      tomorrow.getDate()
    )}`,
    time: '19:00',
    maxCount: 4,
    description: ''
  }
  page.data.errors = {}
}

test('连续点击存草稿只发出一次创建请求', async () => {
  let calls = 0
  let resolveRequest
  const api = {
    requestAsUser() {
      calls += 1
      return new Promise((resolve) => {
        resolveRequest = resolve
      })
    }
  }
  const { page, storage } = createHarness(api, createTimers())
  fillValidForm(page)

  page.onSaveDraft()
  page.onSaveDraft()

  assert.equal(calls, 1)
  assert.equal(page.data.savingDraft, true)
  assert.ok(storage.publish_draft_test)

  resolveRequest({ id: 10 })
  await new Promise((resolve) => setImmediate(resolve))

  assert.equal(page.data.draftId, 10)
  assert.equal(page.data.savingDraft, false)
})

test('发布成功后清除本地保存定时器，不再写回已发布内容', async () => {
  const timers = createTimers()
  const api = {
    requestAsUser() {
      return Promise.resolve({ id: 20 })
    }
  }
  const { page, storage } = createHarness(api, timers)
  fillValidForm(page)

  page.scheduleLocalSave()
  const saveTimer = page.saveTimer
  assert.equal(timers.has(saveTimer), true)

  page.onSubmit()
  await new Promise((resolve) => setImmediate(resolve))

  assert.equal(page.published, true)
  assert.equal(timers.has(saveTimer), false)
  assert.equal(page.saveTimer, null)
  assert.equal(storage.publish_draft_test, undefined)

  // 即使外部又触发一次持久化，published 标记也会阻止写回
  page.persistLocalDraft()
  assert.equal(storage.publish_draft_test, undefined)
})

test('发布页按登录账号区分本地草稿，不读取 guest 或其他账号内容', async () => {
  const {page, storage} = createHarness({requestAsUser: async () => null}, createTimers())
  const token = sub => {
    const payload = {sub, type: 'user_id', exp: Math.floor(Date.now() / 1000) + 600}
    return 'h.' + Buffer.from(JSON.stringify(payload)).toString('base64url') + '.s'
  }
  storage.publish_draft_guest = {form: {title: 'guest'}}
  storage.token = token('7')
  page.onLoad({})
  assert.equal(page.draftKey, 'publish_draft_7')
  assert.equal(page.data.form.title, '')
  page.data.form.title = 'A的草稿'
  page.onUnload()
  assert.equal(storage.publish_draft_7.form.title, 'A的草稿')
  const second = createHarness({requestAsUser: async () => null}, createTimers())
  Object.assign(second.storage, storage, {token: token('8')})
  second.page.onLoad({})
  assert.equal(second.page.draftKey, 'publish_draft_8')
  assert.equal(second.page.data.form.title, '')
})
