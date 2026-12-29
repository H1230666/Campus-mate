const test = require('node:test')
const assert = require('node:assert/strict')
const { page, item, result, tick, reader } = require('./square-harness.cjs')

test('detail rejects malformed ids without making an HTTP request', () => {
  for (const id of ['0', '-1', 'NaN', '1.5', '2147483648', '1&x=2', '']) {
    const { view, requests } = page('../pages/invitation/index.js')
    view.onLoad({ id }); assert.equal(view.data.notFound, true); assert.equal(requests.length, 0)
    assert.match(view.data.errorMessage, /重新选择/)
  }
})

test('finished detail has a clear label and is not joinable', async () => {
  const { view, requests } = page('../pages/invitation/index.js')
  view.onLoad({ id: '1' })
  requests[0].resolve(item(1, { status: 'finished', display_status: 'finished', can_join: false }))
  await tick()
  assert.equal(view.data.detail.statusLabel, '已结束')
  assert.equal(view.data.detail.can_join, false)
})

test('only eligible members see the leave action', async () => {
  for (const [status, canLeave] of [['recruiting', false], ['full', true], ['canceled', false]]) {
    const { view, requests } = page('../pages/invitation/index.js')
    view.onLoad({ id: '1' })
    requests[0].resolve(item(1, { status, display_status: status, joined: true,
      can_join: false, can_leave: canLeave }))
    await tick()
    assert.equal(view.data.canJoin, false)
    assert.equal(view.data.canLeave, canLeave)
  }
})

test('detail distinguishes the organizer from signed-up members', async () => {
  const cases = [
    { isPublisher: true, joined: true, canJoin: false, canLeave: false, hint: '你是本邀约的发起人' },
    { isPublisher: false, joined: true, canJoin: false, canLeave: true, hint: '你已在该邀约中' },
    { isPublisher: false, joined: false, canJoin: true, canLeave: false, hint: '' }
  ]
  for (const { isPublisher, joined, canJoin, canLeave, hint } of cases) {
    const { view, requests } = page('../pages/invitation/index.js')
    view.onLoad({ id: '1' })
    requests[0].resolve(item(1, { is_publisher: isPublisher, joined,
      can_join: canJoin, can_leave: canLeave }))
    await tick()
    assert.equal(view.data.detail.membershipHint, hint)
    assert.equal(view.data.canJoin, canJoin)
    assert.equal(view.data.canLeave, canLeave)
  }
})

test('a detail link without a page underneath can return to the square', () => {
  const { view, navigation, wx } = page('../pages/invitation/index.js')
  wx.navigateBack = opts => opts.fail()
  view.onBack()
  assert.deepEqual(navigation, ['/pages/square/index'])
})

test('missing detail is a friendly missing state, not a generic crash', async () => {
  const { view, requests } = page('../pages/invitation/index.js')
  view.onLoad({ id: '1' }); requests[0].reject({ statusCode: 404 }); await tick()
  assert.equal(view.data.notFound, true); assert.equal(view.data.loading, false)
})

test('detail network failure can be retried successfully', async () => {
  const { view, requests } = page('../pages/invitation/index.js')
  view.onLoad({ id: '1' }); requests[0].reject({ statusCode: 0, message: '网络异常' }); await tick()
  assert.equal(view.data.error, true)
  const retry = view.onRetry(); requests[1].resolve(item(1)); await retry
  assert.equal(view.data.error, false); assert.equal(view.data.detail.id, 1)
})

test('detail uses the current session and remains public after logout', async () => {
  let token = 'test-viewer'
  const r = reader({ statusCode: 200, data: item(1) }, null, undefined, () => token)
  await r.api.getDetail(1)
  assert.equal(r.captured.header.Authorization, 'Bearer test-viewer')
  token = ''
  await r.api.getDetail(1)
  assert.equal(r.captured.header.Authorization, undefined)
})

test('query requests have a bounded timeout', async () => {
  const r = reader({ statusCode: 200, data: result([]) })
  await r.api.getList({ type: 'study' }); assert.equal(r.captured.timeout, 10000)
})

test('HTTP500 and request timeouts become readable error messages', async () => {
  const bad = reader({ statusCode: 500, data: { msg: '服务暂不可用' } })
  await assert.rejects(bad.api.getList({}), e => e.message === '服务暂不可用')
  const timeout = reader(null, { errMsg: 'request:fail timeout' })
  await assert.rejects(timeout.api.getList({}), e => e.message.includes('超时'))
})

test('malformed detail and unrecognized status are rejected safely', async () => {
  const r = reader({ statusCode: 200, data: item(1, { display_status: 'unexpected' }) })
  await assert.rejects(r.api.getDetail(1), e => e.statusCode === 502)
})

test('each request uses the current API config even after a cold start', async () => {
  let app
  const r = reader({ statusCode: 200, data: result([]) }, null, () => app)
  app = { globalData: { apiBaseUrl: 'https://api.example.test/first/' } }
  await r.api.getList({})
  assert.equal(r.captured.url, 'https://api.example.test/first/api/invitations')
  app = { globalData: { apiBaseUrl: 'https://api.example.test/second' } }
  await r.api.getList({})
  assert.equal(r.captured.url, 'https://api.example.test/second/api/invitations')
})

test('missing config makes no request and a detail retry can recover', async () => {
  let app
  const r = reader({ statusCode: 200, data: item(1) }, null, () => app)
  await assert.rejects(r.api.getDetail(1), e => e.statusCode === 0 && e.message.includes('稍后重试'))
  assert.equal(r.captured, undefined)
  app = { globalData: { apiBaseUrl: 'https://api.example.test' } }
  assert.equal((await r.api.getDetail(1)).id, 1)
  assert.equal(r.captured.url, 'https://api.example.test/api/invitations/1')
})
