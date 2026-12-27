const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')
const { load, loadUserApi, tick, profilePayload } = require('./profile-harness.cjs')
const profileUtil = require('../utils/profile')

const cases = []
function test(name, fn) { cases.push({ name, fn }) }

// ---------- 纯函数：展示模型与标签规则 ----------

test('buildProfileView 使用 phone_masked，不依赖完整手机号', () => {
  const view = profileUtil.buildProfileView(profilePayload())
  assert.equal(view.phoneMasked, '138****1111')
  assert.equal(view.phoneBound, true)
  assert.equal(view.studentId, '20230001')
  assert.equal(view.studentIdBound, true)
  assert.equal(view.identityBound, true)
  assert.equal(view.bindingHint, '')
})

test('buildProfileView 在缺少脱敏字段时不自行拼接号码', () => {
  const view = profileUtil.buildProfileView({ nickname: '新用户', phone: '13812345678' })
  assert.equal(view.phoneMasked, '')
  assert.equal(view.phoneBound, false)
  assert.equal(view.identityBound, false)
  assert.equal(JSON.stringify(view).includes('13812345678'), false)
})

test('未绑定时给出明确提示', () => {
  const view = profileUtil.buildProfileView({ nickname: '新用户', identity_bound: false })
  assert.match(view.bindingHint, /学号与手机号需同时绑定/)
})

test('normalizeTags 与后端规则一致：最多 5 个、合计 128 字符', () => {
  assert.deepEqual(profileUtil.normalizeTags('篮球， 篮球 ; 摄影、跑步').tags, ['篮球', '摄影', '跑步'])
  assert.equal(profileUtil.normalizeTags('').error, '')
  assert.equal(profileUtil.normalizeTags(['一', '二', '三', '四', '五', '六']).error, '最多 5 个兴趣标签')
  const longTags = ['超'.repeat(40), '长'.repeat(40), '标'.repeat(40), '签'.repeat(40)]
  assert.equal(profileUtil.normalizeTags(longTags).error, '兴趣标签总长度不超过 128 个字符')
  assert.equal(profileUtil.normalizeTags(['篮球,摄影']).error, '单个标签不能包含逗号')
})

// ---------- 页面展示 ----------

test('进入页面拉取资料并按脱敏结果渲染', async () => {
  const page = load()
  page.view.onShow()
  assert.equal(page.view.data.loading, true)

  page.last().resolve(profilePayload())
  await tick()

  const data = page.view.data
  assert.equal(data.loading, false)
  assert.equal(data.nickname, '测试用户')
  assert.equal(data.phoneMasked, '138****1111')
  assert.equal(data.phoneBound, true)
  assert.equal(data.studentId, '20230001')
  assert.equal(data.identityBound, true)
  assert.deepEqual(data.tags, ['篮球', '摄影'])
  assert.equal(data.tagsText, '篮球、摄影')
  // 缓存只存展示字段，不出现完整号码
  assert.equal(JSON.stringify(page.store.profileCache).includes('13812345678'), false)
})

test('加载失败展示错误且不清空已有资料', async () => {
  const page = load()
  page.view.setData({ nickname: '旧昵称' })
  page.view.onShow()

  page.last().reject({ statusCode: 500, message: '服务暂时不可用，请稍后重试' })
  await tick()

  assert.equal(page.view.data.loading, false)
  assert.equal(page.view.data.error, '服务暂时不可用，请稍后重试')
  assert.equal(page.view.data.nickname, '旧昵称')
})

test('换账号后返回的旧响应被静默丢弃', async () => {
  const page = load()
  page.view.setData({ nickname: '当前账号' })
  page.view.onShow()

  page.last().reject({ stale: true })
  await tick()

  assert.equal(page.view.data.nickname, '当前账号')
  assert.equal(page.view.data.error, '')
  assert.equal(page.view.data.loading, true)
})

// ---------- 标签草稿：取消与失败都不得改动已保存数据 ----------

test('删除标签后取消编辑，已保存标签保持不变', async () => {
  const page = load()
  page.view.onShow()
  page.last().resolve(profilePayload())
  await tick()

  page.view.goEdit()
  page.view.removeTag({ currentTarget: { dataset: { index: 0 } } })
  assert.deepEqual(page.view.data.draftTags, ['摄影'])
  assert.deepEqual(page.view.data.tags, ['篮球', '摄影'])

  page.view.cancelEdit()

  assert.deepEqual(page.view.data.tags, ['篮球', '摄影'])
  assert.equal(page.view.data.draftTags.length, 0)
  assert.equal(page.view.data.editing, false)
})

test('新增标签后保存失败，展示数据仍是原标签且草稿保留', async () => {
  const page = load()
  page.view.onShow()
  page.last().resolve(profilePayload())
  await tick()

  page.view.goEdit()
  page.view.editTags({ detail: { value: '跑步' } })
  page.view.addTag()
  assert.deepEqual(page.view.data.draftTags, ['篮球', '摄影', '跑步'])

  page.view.saveProfile()
  page.last().reject({ statusCode: 422, code: 40001, message: '请检查填写内容后重试' })
  await tick()

  assert.deepEqual(page.view.data.tags, ['篮球', '摄影'])
  assert.deepEqual(page.view.data.draftTags, ['篮球', '摄影', '跑步'])
  assert.equal(page.view.data.editing, true)
  assert.equal(page.view.data.tagError, '请检查填写内容后重试')
})

test('保存成功后才把草稿提交为展示标签', async () => {
  const page = load()
  page.view.onShow()
  page.last().resolve(profilePayload())
  await tick()

  page.view.goEdit()
  page.view.editName({ detail: { value: '新昵称' } })
  page.view.removeTag({ currentTarget: { dataset: { index: 0 } } })
  page.view.editTags({ detail: { value: '考研' } })
  page.view.addTag()
  page.view.saveProfile()

  const req = page.last()
  assert.equal(req.method, 'PUT')
  // 页面在 vm 里构造 payload，跨 realm 比较前先转成普通对象
  const payload = JSON.parse(JSON.stringify(req.payload))
  assert.deepEqual(payload, { nickname: '新昵称', interest_tags: ['摄影', '考研'] })
  // 头像由 avatar-picker 自行持久化，保存资料时不能再带 avatar 覆盖它
  assert.equal('avatar' in payload, false)

  req.resolve(profilePayload({ nickname: '新昵称', interest_tags: ['摄影', '考研'] }))
  await tick()

  assert.deepEqual(page.view.data.tags, ['摄影', '考研'])
  assert.equal(page.view.data.nickname, '新昵称')
  assert.equal(page.view.data.editing, false)
  assert.equal(page.view.data.draftTags.length, 0)
  assert.equal(page.store.profileCache.nickname, '新昵称')
})

test('昵称为空时不发请求，直接提示', async () => {
  const page = load()
  page.view.onShow()
  page.last().resolve(profilePayload())
  await tick()

  const before = page.requests.length
  page.view.goEdit()
  page.view.editName({ detail: { value: '   ' } })
  page.view.saveProfile()

  assert.equal(page.requests.length, before)
  assert.equal(page.view.data.editing, true)
})

test('标签加到第六个被拦下，草稿仍保留前五个', async () => {
  const page = load()
  page.view.setData({ editing: true, draftTags: ['一', '二', '三', '四', '五'] })

  page.view.editTags({ detail: { value: '六' } })
  page.view.addTag()

  assert.equal(page.view.data.draftTags.length, 5)
  assert.match(page.view.data.tagError, /最多 5 个/)
})

test('头像组件回传后页面即时回显并同步缓存', async () => {
  const page = load()
  page.view.onShow()
  page.last().resolve(profilePayload())
  await tick()

  // avatar-picker 的 updated 事件契约：detail.avatar 为服务端持久化地址
  page.view.onAvatarUpdated({ detail: { avatar: 'https://cdn.example.com/avatar/7.png' } })

  assert.equal(page.view.data.avatar, 'https://cdn.example.com/avatar/7.png')
  assert.equal(page.store.profileCache.avatar, 'https://cdn.example.com/avatar/7.png')
})

test('头像回调缺少地址时不改页面状态', async () => {
  const page = load()
  page.view.setData({ avatar: 'https://cdn.example.com/old.png' })

  page.view.onAvatarUpdated({ detail: {} })

  assert.equal(page.view.data.avatar, 'https://cdn.example.com/old.png')
})

// ---------- 退出登录与缓存清理 ----------

test('退出登录清掉令牌、资料与头像缓存再回登录页', () => {
  const page = load({
    token: 'token-1',
    userId: '7',
    profileCache: { nickname: '上一个用户', tags: ['篮球'] },
    avatarCache: 'https://cdn/avatar.png'
  })

  page.view.logout()

  assert.equal(page.store.token, undefined)
  assert.equal(page.store.userId, undefined)
  assert.equal(page.store.profileCache, undefined)
  assert.equal(page.store.avatarCache, undefined)
  assert.deepEqual(page.relaunch, ['/pages/login/login'])
})

// ---------- 会话层：未登录与 401 ----------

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

test('未登录进入个人中心被拦回登录页并清掉个人缓存', () => {
  const { session, store, relaunch } = loadSession({ profileCache: { nickname: '上一个用户' }, avatarCache: 'x' })
  let entered = false
  const config = session.protect({ onLoad() { entered = true }, onShow() {} })

  config.onLoad.call({ route: 'pages/profile/index', options: {} })

  assert.equal(entered, false)
  assert.deepEqual(relaunch, ['/pages/login/login'])
  assert.equal(store.profileCache, undefined)
  assert.equal(store.avatarCache, undefined)
})

test('401 失效路径同时清掉个人缓存', () => {
  const { session, store, relaunch } = loadSession({
    token: 'token-1',
    profileCache: { nickname: '上一个用户' },
    avatarCache: 'x'
  })

  session.unauthorized('token-1')

  assert.equal(store.token, undefined)
  assert.equal(store.profileCache, undefined)
  assert.deepEqual(relaunch, ['/pages/login/login'])
})

// ---------- 接口层：迟到响应与会话校验 ----------

test('请求期间切换账号，旧会话的 200 响应被丢弃', async () => {
  const { api, state } = loadUserApi()
  const pending = api.getInfo()

  assert.equal(state.requests.length, 1)
  assert.equal(state.requests[0].header.Authorization, 'Bearer token-A')

  // 切换账号后再返回 A 的响应
  state.token = 'token-B'
  state.requests[0].success({
    statusCode: 200,
    data: { code: 200, msg: '查询成功', data: profilePayload({ nickname: 'A 账号' }) }
  })

  await assert.rejects(pending, err => err.stale === true)
})

test('请求期间退出登录，旧会话的失败回调同样丢弃', async () => {
  const { api, state } = loadUserApi()
  const pending = api.updateInfo({ nickname: '新昵称' })

  state.token = ''
  state.requests[0].fail({ errMsg: 'request:fail timeout' })

  await assert.rejects(pending, err => err.stale === true)
})

test('当前会话正常返回时解析出 data', async () => {
  const { api, state } = loadUserApi()
  const pending = api.getInfo()
  state.requests[0].success({
    statusCode: 200,
    data: { code: 200, msg: '查询成功', data: profilePayload() }
  })

  const data = await pending
  assert.equal(data.phone_masked, '138****1111')
})

test('401 交给 session 处理并给出登录失效文案', async () => {
  const { api, state } = loadUserApi()
  const pending = api.getInfo()
  state.requests[0].success({ statusCode: 401, data: { code: 40002, msg: '登录已失效' } })

  await assert.rejects(pending, err => {
    assert.equal(err.statusCode, 401)
    assert.equal(state.unauthorized, true)
    return true
  })
})

test('422 用统一文案而不是后端原始校验信息', async () => {
  const { api, state } = loadUserApi()
  const pending = api.updateInfo({ interest_tags: ['一', '二', '三', '四', '五', '六'] })
  state.requests[0].success({
    statusCode: 422,
    data: { code: 40001, msg: 'Value error', data: [{ loc: ['body', 'interest_tags'], msg: 'too many' }] }
  })

  await assert.rejects(pending, err => {
    assert.equal(err.message, '最多5个兴趣标签，总长度不超过128个字符')
    return true
  })
})

// ---------- 头像组件接入（#127 avatar-picker） ----------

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
