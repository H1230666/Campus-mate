const api = require('../../utils/square-api')
const { present } = require('../../utils/square-display')
Page({
  data: { detail: null, loading: true, error: false, notFound: false, errorMessage: '' },
  onLoad(options) {
    const raw = String((options || {}).id || '')
    this.validId = /^[1-9]\d{0,9}$/.test(raw) && Number(raw) <= 2147483647
    if (!this.validId) {
      this.setData({ loading: false, notFound: true, errorMessage: '邀约不存在，请从广场重新选择' })
      return
    }
    this.invitationId = Number(raw)
    this.fetchDetail().finally(() => { this.loaded = true })
  },
  onShow() { if (this.loaded && this.validId) this.fetchDetail() },
  onUnload() { this.disposed = true; this.sequence = (this.sequence || 0) + 1 },
  fetchDetail() {
    if (!this.validId || this.disposed) return Promise.resolve()
    const seq = this.sequence = (this.sequence || 0) + 1
    this.setData({ loading: true, error: false, notFound: false, errorMessage: '' })
    return api.getDetail(this.invitationId).then(detail => {
      if (seq === this.sequence && !this.disposed) this.setData({ detail: present(detail) })
    }).catch(err => {
      if (seq !== this.sequence || this.disposed) return
      const notFound = err.statusCode === 404 || err.statusCode === 422
      this.setData({ detail: null, notFound, error: !notFound,
        errorMessage: notFound ? '邀约不存在或已下线' : err.message || '详情加载失败，请重试' })
    }).finally(() => {
      if (seq === this.sequence && !this.disposed) this.setData({ loading: false })
    })
  },
  onRetry() { return this.fetchDetail() },
  onBack() { wx.navigateBack({ fail: () => wx.redirectTo({ url: '/pages/square/index' }) }) }
})
