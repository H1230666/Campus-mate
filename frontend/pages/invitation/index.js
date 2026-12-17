const api = require('../../utils/api')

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
  finished: '已结束'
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
    notFound: false
  },

  onLoad(options) {
    this.invitationId = options.id
    this.fetchDetail()
  },

  onShow() {
    // 从登录页返回时刷新“是否已加入”状态
    if (this.invitationId && this.data.detail) {
      this.fetchDetail()
    }
  },

  fetchDetail() {
    this.setData({ loading: true, error: false, notFound: false })
    api
      .request(`/api/invitations/${this.invitationId}`)
      .then((detail) => {
        const participants = detail.participants || []
        this.setData({
          detail: {
            ...detail,
            typeLabel: TYPE_LABELS[detail.type] || detail.type,
            statusLabel: STATUS_LABELS[detail.status] || detail.status,
            startTimeText: formatDateTime(detail.start_time)
          },
          participants,
          joined: !!detail.joined,
          canJoin: !detail.joined && detail.status === 'recruiting',
          canLeave:
            !detail.joined ? false : detail.status !== 'finished',
          loading: false
        })
      })
      .catch((res) => {
        const notFound = !!(res && res.statusCode === 404)
        this.setData({
          loading: false,
          notFound,
          error: !notFound
        })
      })
  },

  onJoin() {
    if (this.data.actionLoading) return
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
    if (this.data.actionLoading) return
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
    wx.navigateBack()
  }
})
