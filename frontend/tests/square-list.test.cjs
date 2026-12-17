const test = require('node:test')
const assert = require('node:assert/strict')
const { page, result, reader, tick } = require('./square-harness.cjs')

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

test('malformed list responses are rejected with a recoverable error', async () => {
  const r = reader({ statusCode: 200, data: { list: null } })
  await assert.rejects(r.api.getList({}), e => e.statusCode === 502)
})

test('returning from detail preserves loaded pages and cursor', async () => {
  const { view, requests, navigation } = page('../pages/square/index.js')
  const first = view.fetchList(true); requests[0].resolve(result([1], 'cursor-1')); await first
  const next = view.fetchList(false); requests[1].resolve(result([2], 'cursor-2')); await next
  view.loaded = true
  view.goDetail({ currentTarget: { dataset: { id: 2 } } })
  assert.equal(navigation[0], '/pages/invitation/index?id=2')
  view.onShow()
  assert.equal(requests.length, 2)
  assert.equal(view.data.page, 2)
  assert.equal(view.nextCursor, 'cursor-2')
  assert.deepEqual(Array.from(view.data.invitations, x => x.id), [1, 2])
  const more = view.fetchList(false)
  assert.equal(requests[2].params.cursor, 'cursor-2')
  requests[2].resolve(result([3])); await more
})

test('pull-to-refresh still reloads the first page after detail return', async () => {
  const { view, requests } = page('../pages/square/index.js')
  const first = view.fetchList(true); requests[0].resolve(result([1], 'cursor')); await first
  view.loaded = true
  view.goDetail({ currentTarget: { dataset: { id: 1 } } }); view.onShow()
  view.onPullDownRefresh()
  assert.equal(requests[1].params.page, 1)
  assert.equal(requests[1].params.cursor, undefined)
  requests[1].resolve(result([2])); await tick()
  assert.deepEqual(Array.from(view.data.invitations, x => x.id), [2])
})

test('returning from publishing keeps automatic refresh', async () => {
  const { view, requests, navigation } = page('../pages/square/index.js')
  const first = view.fetchList(true); requests[0].resolve(result([1])); await first
  view.loaded = true
  view.goPublish()
  assert.equal(navigation[0], '/pages/publish/index')
  const refresh = view.onShow()
  assert.equal(requests.length, 2); assert.equal(requests[1].params.page, 1)
  requests[1].resolve(result([2])); await refresh
  assert.equal(view.data.invitations[0].id, 2)
})
