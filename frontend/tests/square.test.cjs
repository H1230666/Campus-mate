const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const vm = require('node:vm')

function deferred() {
  let resolve, reject
  const promise = new Promise((ok, fail) => { resolve = ok; reject = fail })
  return { promise, resolve, reject }
}
function page(relative) {
  let definition
  const requests = []
  const navigation = []
  const api = {
    getList(params) { const d = deferred(); requests.push({ params, ...d }); return d.promise },
    getDetail(id) { const d = deferred(); requests.push({ id, ...d }); return d.promise }
  }
  const display = require('../utils/square-display')
  const sandbox = {
    Page(value) { definition = value },
    require(name) { return name.includes('square-display') ? display : api },
    wx: { stopPullDownRefresh() {}, navigateTo(opts) { navigation.push(opts.url) },
      navigateBack() {}, redirectTo(opts) { navigation.push(opts.url) } },
    Promise, Map, Date, Number, String
  }
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, relative), 'utf8'), sandbox)
  definition.data = JSON.parse(JSON.stringify(definition.data))
  definition.setData = values => Object.assign(definition.data, values)
  return { view: definition, requests, navigation }
}
function item(id, extra = {}) {
  return { id, title: '广场测试邀约', type: 'study', status: 'recruiting', display_status: 'recruiting',
    start_time: '2027-01-01T12:00:00Z', can_join: true, ...extra }
}
function result(ids, cursor = null) {
  return { list: ids.map(id => item(id)), total: 10, has_more: !!cursor, next_cursor: cursor }
}
const tick = () => new Promise(resolve => setImmediate(resolve))

test('a new type filter wins when an older request finishes last', async () => {
  const { view, requests } = page('../pages/square/index.js')
  const old = view.fetchList(true)
  const fresh = view.onFilterTap({ currentTarget: { dataset: { key: 'sport' } } })
  requests[1].resolve(result([2])); await fresh
  requests[0].resolve(result([1])); await old
  assert.deepEqual(Array.from(view.data.invitations, x => x.id), [2])
  assert.equal(view.data.activeType, 'sport')
})
test('an old failed request does not overwrite the latest successful result', async () => {
  const { view, requests } = page('../pages/square/index.js')
  const old = view.fetchList(true)
  const fresh = view.onStatusTap({ currentTarget: { dataset: { key: 'full' } } })
  requests[1].resolve(result([3])); await fresh
  requests[0].reject({ message: 'old error' }); await old
  assert.equal(view.data.error, false)
  assert.equal(view.data.invitations[0].id, 3)
})
test('pagination keeps type, status, both dates and the next cursor', async () => {
  const { view, requests } = page('../pages/square/index.js')
  view.setData({ activeType: 'study', activeStatus: 'full', startDate: '2027-01-01', endDate: '2027-01-03' })
  const first = view.fetchList(true); requests[0].resolve(result([1], 'cursor-1')); await first
  const next = view.fetchList(false)
  assert.equal(requests[1].params.type, 'study')
  assert.equal(requests[1].params.status, 'full')
  assert.equal(requests[1].params.start_from, new Date('2027-01-01T00:00:00').toISOString())
  assert.equal(requests[1].params.start_to, new Date('2027-01-03T23:59:59.999').toISOString())
  assert.equal(requests[1].params.cursor, 'cursor-1')
  requests[1].resolve(result([2])); await next
  assert.deepEqual(Array.from(view.data.invitations, x => x.id), [1, 2])
})
test('failed pagination retains cards and retries the same cursor', async () => {
  const { view, requests } = page('../pages/square/index.js')
  const first = view.fetchList(true); requests[0].resolve(result([1], 'cursor-1')); await first
  const next = view.fetchList(false); requests[1].reject({ message: '离线' }); await next
  assert.equal(view.data.page, 1); assert.equal(view.data.invitations.length, 1)
  const retry = view.onRetry()
  assert.equal(requests[2].params.cursor, 'cursor-1')
  requests[2].resolve(result([2])); await retry
  assert.equal(view.data.page, 2); assert.equal(view.data.error, false)
})
test('expired pagination restarts at the first page', async () => {
  const { view, requests } = page('../pages/square/index.js')
  const first = view.fetchList(true); requests[0].resolve(result([1], 'expired')); await first
  const next = view.fetchList(false); requests[1].reject({ statusCode: 422 }); await next
  const retry = view.onRetry()
  assert.equal(requests[2].params.cursor, undefined)
  assert.equal(requests[2].params.page, 1)
  requests[2].resolve(result([2])); await retry
})
test('overlapping page data is deduplicated by invitation id', async () => {
  const { view, requests } = page('../pages/square/index.js')
  const a = view.fetchList(true); requests[0].resolve(result([1], 'cursor')); await a
  const b = view.fetchList(false); requests[1].resolve(result([1, 2])); await b
  assert.deepEqual(Array.from(view.data.invitations, x => x.id), [1, 2])
})
test('repeated next cursor is reported as an error instead of looping', async () => {
  const { view, requests } = page('../pages/square/index.js')
  const a = view.fetchList(true); requests[0].resolve(result([1], 'cursor')); await a
  const b = view.fetchList(false); requests[1].resolve(result([2], 'cursor')); await b
  assert.equal(view.data.error, true); assert.equal(view.data.page, 1)
})
test('duplicate scroll requests are ignored while loading', async () => {
  const { view, requests } = page('../pages/square/index.js')
  const a = view.fetchList(true); requests[0].resolve(result([1], 'cursor')); await a
  const b = view.fetchList(false); await view.fetchList(false)
  assert.equal(requests.length, 2)
  requests[1].resolve(result([2])); await b
})
test('reversed dates stop querying and show an actionable validation state', async () => {
  const { view, requests } = page('../pages/square/index.js')
  view.setData({ startDate: '2027-01-02', endDate: '2027-01-01' })
  await view.fetchList(true)
  assert.equal(requests.length, 0); assert.equal(view.data.invalidDate, true)
})
test('clear filters removes type, status and dates', async () => {
  const { view, requests } = page('../pages/square/index.js')
  view.setData({ activeType: 'sport', activeStatus: 'full', startDate: '2027-01-01', endDate: '2027-01-02' })
  const a = view.onClearFilters()
  assert.equal(requests[0].params.type, undefined)
  assert.equal(requests[0].params.start_from, undefined)
  assert.equal(requests[0].params.start_to, undefined)
  requests[0].resolve(result([])); await a
  assert.equal(view.data.empty, true)
})
test('page unload prevents a pending response updating the view', async () => {
  const { view, requests } = page('../pages/square/index.js')
  const a = view.fetchList(true); view.onUnload()
  requests[0].resolve(result([1])); await a
  assert.equal(view.data.invitations.length, 0)
})
test('initial network failure exposes a retry and stops loading', async () => {
  const { view, requests } = page('../pages/square/index.js')
  const a = view.fetchList(true); requests[0].reject({ message: '请求超时' }); await a
  assert.equal(view.data.errorMessage, '请求超时')
  assert.equal(view.data.loading, false); assert.equal(view.data.error, true)
})
test('detail rejects malformed ids without making an HTTP request', () => {
  for (const id of ['0', '-1', 'NaN', '1.5', '2147483648', '1&x=2', '']) {
    const { view, requests } = page('../pages/invitation/index.js')
    view.onLoad({ id }); assert.equal(view.data.notFound, true); assert.equal(requests.length, 0)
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

function reader(response, failure) {
  let captured
  const sandbox = { getApp: () => ({ globalData: { apiBaseUrl: 'http://localhost:8000' } }),
    wx: { request(opts) { captured = opts; failure ? opts.fail(failure) : opts.success(response) } },
    module: { exports: {} }, Promise }
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../utils/square-api.js'), 'utf8'), sandbox)
  return { api: sandbox.module.exports, get captured() { return captured } }
}
test('query requests have a bounded timeout', async () => {
  const r = reader({ statusCode: 200, data: result([]) })
  await r.api.getList({ type: 'study' }); assert.equal(r.captured.timeout, 10000)
})
test('malformed list responses are rejected with a recoverable error', async () => {
  const r = reader({ statusCode: 200, data: { list: null } })
  await assert.rejects(r.api.getList({}), e => e.statusCode === 502)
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
