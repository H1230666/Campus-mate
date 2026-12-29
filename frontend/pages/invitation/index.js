const api = require('../../utils/api')
const squareApi = require('../../utils/square-api')

const TYPE_LABELS = {
  study: '学习',
  sport: '运动',
  food: '美食',
  travel: '出行',
  other: '其他'
}

const STATUS_LABELS = {
  recruiting: '招募中',
  full: '已满',
  finished: '已结束',
  canceled: '已取消'
}

function pad(value) {
  return value < 10 ? `0${value}` : `${value}`
}

function formatDateTime(value) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

Page({
  data: {
    detail: null,
    participants: [],
    joined: false,
    canJoin: false,
    canLeave: false,
    loading: true,
    actionLoading: false,
    error: false,
    notFound: false,
    errorMessage: ''
  },

  onLoad(options) {
    const raw = String((options || {}).id || '')
    this.validId = /^[1-9]\d{0,9}$/.test(raw) && Number(raw) <= 2147483647
    if (!this.validId) {
      this.setData({ loading: false, notFound: true, errorMessage: '邀约链接无效，请从广场重新选择' })
      return
    }
    this.invitationId = Number(raw)
    this.fetchDetail()
  },

  onUnload() {
    this.disposed = true
    this.sequence = (this.sequence || 0) + 1
  },

  onShow() {
    // 从登录页返回时刷新“是否已加入”状态
    if (this.invitationId && this.validId && this.data.detail) {
      this.fetchDetail()
    }
  },

  fetchDetail() {
    if (!this.validId || this.disposed) return
    const seq = (this.sequence = (this.sequence || 0) + 1)
    this.setData({ loading: true, error: false, notFound: false, errorMessage: '' })
    squareApi
      .getDetail(this.invitationId)
      .then((detail) => {
        if (seq !== this.sequence || this.disposed) return
        const participants = detail.participants || []
        const joined = !!detail.joined
        this.setData({
          detail: {
            ...detail,
            typeLabel: TYPE_LABELS[detail.type] || detail.type,
            statusLabel: STATUS_LABELS[detail.status] || detail.status,
            stateClass: `status-${detail.status}`,
            startTimeText: formatDateTime(detail.start_time),
            membershipHint: detail.is_publisher === true
              ? '你是本邀约的发起人'
              : (joined ? '你已在该邀约中' : '')
          },
          participants,
          joined,
          canJoin: !joined && detail.can_join !== false && detail.status === 'recruiting',
          canLeave: detail.can_leave === true,
          loading: false
        })
      })
      .catch((res) => {
        if (seq !== this.sequence || this.disposed) return
        const statusCode = res && res.statusCode
        const notFound = statusCode === 404 || statusCode === 422
        this.setData({
          loading: false,
          notFound,
          error: !notFound,
          errorMessage: notFound
            ? '邀约不存在或已下线，请从广场重新选择'
            : (res && res.message) || '详情加载失败，请重试'
        })
      })
  },

  onJoin() {
    if (this.data.actionLoading || !this.data.canJoin) return
    this.setData({ actionLoading: true })
    api
      .requestAsUser(`/api/invitations/${this.invitationId}/join`, {}, { method: 'POST' })
      .then(() => {
        wx.showToast({ title: '已加入', icon: 'success', duration: 1500 })
        this.fetchDetail()
      })
      .catch((res) => {
        const body = (res && res.data) || {}
        wx.showToast({ title: body.msg || '加入失败', icon: 'none', duration: 2000 })
      })
      .then(() => this.setData({ actionLoading: false }))
  },

  onLeave() {
    if (this.data.actionLoading || !this.data.canLeave) return
    wx.showModal({
      title: '退出邀约',
      content: '确定要退出这个邀约吗？',
      success: (res) => {
        if (!res.confirm) return
        this.setData({ actionLoading: true })
        api
          .requestAsUser(`/api/invitations/${this.invitationId}/leave`, {}, { method: 'POST' })
          .then(() => {
            wx.showToast({ title: '已退出', icon: 'success', duration: 1500 })
            this.fetchDetail()
          })
          .catch((err) => {
            const body = (err && err.data) || {}
            wx.showToast({ title: body.msg || '退出失败', icon: 'none', duration: 2000 })
          })
          .then(() => this.setData({ actionLoading: false }))
      }
    })
  },

  onRetry() {
    this.fetchDetail()
  },

  onBack() {
    wx.navigateBack({ fail: () => wx.reLaunch({ url: '/pages/square/index' }) })
  }
})
