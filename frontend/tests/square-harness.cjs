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
      navigateBack() {}, redirectTo(opts) { navigation.push(opts.url) },
      reLaunch(opts) { navigation.push(opts.url) } },
    Promise, Map, Date, Number, String
  }
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, relative), 'utf8'), sandbox)
  definition.data = JSON.parse(JSON.stringify(definition.data))
  definition.setData = values => Object.assign(definition.data, values)
  return { view: definition, requests, navigation, wx: sandbox.wx }
}
function item(id, extra = {}) {
  return { id, title: '广场测试邀约', type: 'study', status: 'recruiting', display_status: 'recruiting',
    start_time: '2027-01-01T12:00:00Z', can_join: true, ...extra }
}
function result(ids, cursor = null) {
  return { list: ids.map(id => item(id)), total: 10, has_more: !!cursor, next_cursor: cursor }
}
const tick = () => new Promise(resolve => setImmediate(resolve))

function reader(response, failure, getApp = () => ({ globalData: { apiBaseUrl: 'http://localhost:8000' } }), currentToken = () => '') {
  let captured
  const sandbox = { getApp,
    require(name) {
      if (name === './session') return { currentToken }
      throw new Error('Unexpected dependency: ' + name)
    },
    wx: { request(opts) { captured = opts; failure ? opts.fail(failure) : opts.success(response) } },
    module: { exports: {} }, Promise }
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../utils/square-api.js'), 'utf8'), sandbox)
  return { api: sandbox.module.exports, get captured() { return captured } }
}

module.exports = { page, item, result, tick, reader }
