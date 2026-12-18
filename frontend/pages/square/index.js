const api = require('../../utils/square-api')
const { present } = require('../../utils/square-display')
const TYPES = [{ key: '', label: '全部' }, { key: 'study', label: '学习' }, { key: 'sport', label: '运动' },
  { key: 'food', label: '美食' }, { key: 'travel', label: '出行' }, { key: 'other', label: '其他' }]
const STATUSES = [{ key: '', label: '全部' }, { key: 'recruiting', label: '招募中' }, { key: 'full', label: '已满' }]

Page({
  data: { types: TYPES, statuses: STATUSES, activeType: '', activeStatus: '', startDate: '', endDate: '',
    invitations: [], page: 0, pageSize: 10, total: 0, loading: false, hasMore: true,
    error: false, errorMessage: '', empty: false, invalidDate: false },
  onLoad() { this.sequence = 0; this.fetchList(true).finally(() => { this.loaded = true }) },
  onShow() {
    if (!this.loaded) return
    if (this.returningFromDetail) {
      this.returningFromDetail = false
      return
    }
    return this.fetchList(true)
  },
  onUnload() { this.disposed = true; this.sequence = (this.sequence || 0) + 1 },
  onPullDownRefresh() { this.fetchList(true).finally(() => wx.stopPullDownRefresh()) },
  onReachBottom() { if (this.data.hasMore && !this.data.loading && !this.data.error) this.fetchList(false) },
  onFilterTap(e) {
    const key = e.currentTarget.dataset.key
    if (!TYPES.some(x => x.key === key) || key === this.data.activeType) return
    this.setData({ activeType: key }); return this.fetchList(true)
  },
  onStatusTap(e) {
    const key = e.currentTarget.dataset.key
    if (!STATUSES.some(x => x.key === key) || key === this.data.activeStatus) return
    this.setData({ activeStatus: key }); return this.fetchList(true)
  },
  onStartDate(e) { this.setData({ startDate: e.detail.value }); return this.fetchList(true) },
  onEndDate(e) { this.setData({ endDate: e.detail.value }); return this.fetchList(true) },
  onClearFilters() {
    this.setData({ activeType: '', activeStatus: '', startDate: '', endDate: '' })
    return this.fetchList(true)
  },
  onRetry() { return this.fetchList(this.retryReset !== false) },
  fetchList(reset) {
    if (this.disposed || (!reset && (this.data.loading || !this.data.hasMore))) return Promise.resolve()
    const seq = this.sequence = (this.sequence || 0) + 1
    const { activeType, activeStatus, startDate, endDate } = this.data
    if (startDate && endDate && startDate > endDate) {
      this.setData({ invitations: [], loading: false, error: false, invalidDate: true, empty: false, hasMore: false })
      return Promise.resolve()
    }
    const page = reset ? 1 : this.data.page + 1
    const params = { page, page_size: this.data.pageSize }
    if (activeType) params.type = activeType
    if (activeStatus) params.status = activeStatus
    if (startDate) params.start_from = new Date(`${startDate}T00:00:00`).toISOString()
    if (endDate) params.start_to = new Date(`${endDate}T23:59:59.999`).toISOString()
    if (!reset && this.nextCursor) params.cursor = this.nextCursor
    if (reset) { this.nextCursor = null; this.setData({ invitations: [], page: 0, total: 0, empty: false, hasMore: true }) }
    this.setData({ loading: true, error: false, errorMessage: '', invalidDate: false })
    this.retryReset = reset
    return api.getList(params).then(data => {
      if (seq !== this.sequence || this.disposed) return
      if (data.has_more && (data.next_cursor === params.cursor || data.list.length === 0)) {
        throw { message: '分页数据异常，请刷新列表', statusCode: 502 }
      }
      const unique = new Map((reset ? [] : this.data.invitations).map(item => [item.id, item]))
      data.list.forEach(item => unique.set(item.id, present(item)))
      const list = Array.from(unique.values())
      this.nextCursor = data.next_cursor
      this.setData({ invitations: list, page, total: data.total, hasMore: data.has_more, empty: list.length === 0 })
    }).catch(err => {
      if (seq !== this.sequence || this.disposed) return
      // 过期/失效的游标必须从首页重取，不能无限重试同一个凭据。
      if (params.cursor && err.statusCode === 422) this.retryReset = true
      this.setData({ error: true, errorMessage: err.message || '加载失败，请稍后重试' })
    }).finally(() => {
      if (seq === this.sequence && !this.disposed) this.setData({ loading: false })
    })
  },
  goDetail(e) {
    const id = Number(e.currentTarget.dataset.id)
    if (Number.isInteger(id) && id > 0 && id <= 2147483647) {
      this.returningFromDetail = true
      wx.navigateTo({ url: `/pages/invitation/index?id=${id}`,
        fail: () => { this.returningFromDetail = false } })
    }
  },
  goPublish() { wx.navigateTo({ url: '/pages/publish/index' }) }
})
