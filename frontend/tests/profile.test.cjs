const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')
const { load, tick, profilePayload } = require('./profile-harness.cjs')
const profileUtil = require('../utils/profile')

const cases = []
function test(name, fn) { cases.push({ name, fn }) }

// ---------- 纯函数：脱敏与标签规则 ----------

test('maskPhone 只露前三后四，长度不对返回空', () => {
  assert.equal(profileUtil.maskPhone('13812345678'), '138****5678')
  assert.equal(profileUtil.maskPhone('138-1234-5678'), '138****5678')
  assert.equal(profileUtil.maskPhone('12345'), '')
  assert.equal(profileUtil.maskPhone(''), '')
  assert.equal(profileUtil.maskPhone(null), '')
})

test('buildProfileView 不返回完整手机号', () => {
  const view = profileUtil.buildProfileView(profilePayload())
  assert.equal(view.phoneMasked, '138****5678')
  assert.equal(view.phoneBound, true)
  assert.equal(view.studentId, '20230001')
  assert.equal(view.studentIdBound, true)
  assert.equal(view.bindingHint, '')
  assert.equal(JSON.stringify(view).includes('13812345678'), false)
})

test('未绑定学号与手机号时给出明确文案', () => {
  const view = profileUtil.buildProfileView({ nickname: '新用户', phone: null, student_id: null })
  assert.equal(view.phoneBound, false)
  assert.equal(view.studentIdBound, false)
  assert.match(view.bindingHint, /未绑定|联系管理员/)
  assert.match(view.bindingHint, /学号与手机号绑定后不可自行修改/)
})

test('normalizeTags 去空白去重，超限报错', () => {
  assert.deepEqual(profileUtil.normalizeTags('篮球， 篮球 ; 摄影、跑步').tags, ['篮球', '摄影', '跑步'])
  assert.equal(profileUtil.normalizeTags('').error, '')
  assert.deepEqual(profileUtil.normalizeTags(['一', '二', '三', '四', '五', '六']).error, '兴趣标签最多 5 个')
  assert.equal(profileUtil.normalizeTags(['超' + '长'.repeat(12)]).error, '单个标签不超过 12 个字符')
})

// ---------- 页面展示 ----------

test('进入页面拉取资料并按脱敏结果渲染', async () => {
  const page = load()
  const view = page.view
  view.onShow()
  assert.equal(view.data.loading, true)

  page.last().resolve(profilePayload())
  await tick()

  assert.equal(view.data.loading, false)
  assert.equal(view.data.nickname, '测试用户')
  assert.equal(view.data.phoneMasked, '138****5678')
  assert.equal(view.data.phoneBound, true)
  assert.equal(view.data.studentId, '20230001')
  assert.equal(view.data.studentIdBound, true)
  assert.deepEqual(view.data.tags, ['篮球', '摄影'])
  assert.equal(view.data.tagsText, '篮球、摄影')
  assert.equal(view.data.bindingHint, '')
  // 只缓存展示字段，缓存里不出现完整手机号
  assert.equal(JSON.stringify(page.store.profileCache).includes('13812345678'), false)
})

test('加载失败展示错误且不清空已有资料', async () => {
  const page = load()
  const view = page.view
  view.setData({ nickname: '旧昵称' })
  view.onShow()

  page.last().reject({ statusCode: 500, message: '服务开小差了' })
  await tick()

  assert.equal(view.data.loading, false)
  assert.equal(view.data.error, '服务开小差了')
  assert.equal(view.data.nickname, '旧昵称')
})

// ---------- 编辑与保存 ----------

test('保存成功后标签持久化并退出编辑态', async () => {
  const page = load()
  const view = page.view
  view.onShow()
  page.last().resolve(profilePayload())
  await tick()

  view.goEdit()
  assert.equal(view.data.editing, true)
  assert.equal(view.data.nameInput, '测试用户')

  view.editName({ detail: { value: '新昵称' } })
  view.removeTag({ currentTarget: { dataset: { index: 0 } } })
  view.editTags({ detail: { value: '考研' } })
  view.addTag()
  view.saveProfile()

  const req = page.last()
  assert.equal(req.method, 'PUT')
  // 页面在 vm 里构造 payload，跨 realm 比较前先转成普通对象
  assert.deepEqual(JSON.parse(JSON.stringify(req.payload)), { nickname: '新昵称', interest_tags: ['摄影', '考研'] })

  req.resolve(profilePayload({ nickname: '新昵称', interest_tags: ['摄影', '考研'] }))
  await tick()

  assert.equal(view.data.nickname, '新昵称')
  assert.deepEqual(view.data.tags, ['摄影', '考研'])
  assert.equal(view.data.editing, false)
  assert.equal(view.data.saving, false)
  assert.equal(page.store.profileCache.nickname, '新昵称')
})

test('保存失败保留原资料，编辑内容留在输入框可重试', async () => {
  const page = load()
  const view = page.view
  view.onShow()
  page.last().resolve(profilePayload())
  await tick()

  view.goEdit()
  view.editName({ detail: { value: '改坏的昵称' } })
  view.saveProfile()

  page.last().reject({ statusCode: 422, code: 40001, message: '昵称不符合要求' })
  await tick()

  assert.equal(view.data.nickname, '测试用户')
  assert.deepEqual(view.data.tags, ['篮球', '摄影'])
  assert.equal(view.data.editing, true)
  assert.equal(view.data.saving, false)
  assert.equal(view.data.tagError, '昵称不符合要求')
  assert.equal(view.data.nameInput, '改坏的昵称')
})

test('昵称为空时不发请求，直接提示', async () => {
  const page = load()
  const view = page.view
  view.onShow()
  page.last().resolve(profilePayload())
  await tick()

  const before = page.requests.length
  view.goEdit()
  view.editName({ detail: { value: '   ' } })
  view.saveProfile()

  assert.equal(page.requests.length, before)
  assert.equal(view.data.editing, true)
})

test('标签加到第六个被拦下，仍保留前五个', async () => {
  const page = load()
  const view = page.view
  view.setData({ editing: true, tags: ['一', '二', '三', '四', '五'] })

  view.editTags({ detail: { value: '六' } })
  view.addTag()

  assert.equal(view.data.tags.length, 5)
  assert.match(view.data.tagError, /最多 5 个/)
})

// ---------- 退出登录与缓存清理 ----------

test('退出登录清掉令牌、资料与头像缓存再回登录页', async () => {
  const page = load({
    token: 'token-1',
    userId: '7',
    profileCache: { nickname: '上一个用户', tags: ['篮球'] },
    avatarCache: 'https://cdn/avatar.png'
  })
  const view = page.view
  view.setData({ editing: false })

  view.logout()

  assert.equal(page.store.token, undefined)
  assert.equal(page.store.userId, undefined)
  assert.equal(page.store.profileCache, undefined)
  assert.equal(page.store.avatarCache, undefined)
  assert.deepEqual(page.relaunch, ['/pages/login/login'])
})

// ---------- 会话层：未登录访问与 401 ----------

function loadSession(storage) {
  const store = Object.assign({}, storage)
  const relaunch = []
  global.wx = {
    getStorageSync: key => (key in store ? store[key] : ''),
    setStorageSync: (key, value) => { store[key] = value },
    removeStorageSync: key => { delete store[key] },
    showToast() {},
    reLaunch: opts => relaunch.push(opts.url),
    base64ToArrayBuffer: b64 => Buffer.from(b64, 'base64')
  }
  const sandbox = {
    module: { exports: {} },
    require(name) {
      if (name === './profile') return require('../utils/profile')
      throw new Error('Unexpected dependency: ' + name)
    },
    wx: global.wx,
    getCurrentPages: () => [{ route: 'pages/profile/index', options: {} }],
    Promise, Date, Number, String, Buffer, console
  }
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../utils/session.js'), 'utf8'), sandbox)
  return { session: sandbox.module.exports, store, relaunch }
}

test('未登录进入个人中心被拦回登录页并清掉个人缓存', async () => {
  const { session, store, relaunch } = loadSession({ profileCache: { nickname: '上一个用户' }, avatarCache: 'x' })
  let entered = false
  const config = session.protect({ onLoad() { entered = true }, onShow() {} })
  const page = { route: 'pages/profile/index', options: {} }

  config.onLoad.call(page)

  assert.equal(entered, false)
  assert.deepEqual(relaunch, ['/pages/login/login'])
  assert.equal(store.profileCache, undefined)
  assert.equal(store.avatarCache, undefined)
})

test('接口返回 401 时 token 失效路径同时清掉个人缓存', () => {
  const { session, store, relaunch } = loadSession({
    token: 'token-1',
    profileCache: { nickname: '上一个用户' },
    avatarCache: 'x'
  })

  session.unauthorized('token-1')

  assert.equal(store.token, undefined)
  assert.equal(store.profileCache, undefined)
  assert.equal(store.avatarCache, undefined)
  assert.deepEqual(relaunch, ['/pages/login/login'])
})

// ---------- 头像回调（待 #127 组件接入） ----------

test('头像更新回调写入页面并刷新缓存', () => {
  const page = load({ profileCache: { nickname: '测试用户', avatar: '' } })
  const view = page.view

  view.onAvatarUpdated('https://cdn/new-avatar.png')

  assert.equal(view.data.avatar, 'https://cdn/new-avatar.png')
  assert.equal(page.store.profileCache.avatar, 'https://cdn/new-avatar.png')
})

;(async () => {
  let failed = 0
  for (const item of cases) {
    try {
      await item.fn()
      console.log('ok   ' + item.name)
    } catch (error) {
      failed += 1
      console.log('FAIL ' + item.name)
      console.log('     ' + (error && error.message ? error.message : error))
    }
  }
  console.log('')
  console.log(failed === 0 ? 'all ' + cases.length + ' passed' : failed + ' of ' + cases.length + ' failed')
  process.exitCode = failed === 0 ? 0 : 1
})()
