const api = require('../../utils/api')
const toast = require('../../utils/toast')
const errors = require('../../utils/error')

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
    loading: true,
    error: false,
    notFound: false,
    joined: false,
    submitting: false,
    actionLabel: '加入邀约',
    actionType: 'join',
    actionDisabled: true
  },

  onLoad(options) {
    this.invitationId = options.id
    this.fetchDetail()
  },

  fetchDetail() {
    this.setData({ loading: true, error: false, notFound: false })
    return api
      .request(`/api/invitations/${this.invitationId}`, {}, { silent: true })
      .then((detail) => {
        this.applyDetail(detail, this.data.joined)
        this.fetchParticipants()
      })
      .catch((res) => {
        const notFound = !!(res && res.statusCode === 404)
        this.setData({
          loading: false,
          notFound,
          error: !notFound
        })
        if (!notFound) {
          toast.show(errors.messageOf(res, '网络异常，请稍后重试'))
        }
      })
  },

  // 查询「我是否已加入」，用于初始化按钮状态
  fetchParticipants() {
    const userId = wx.getStorageSync('userId')
    const options = userId
      ? { header: { 'X-User-Id': String(userId) }, silent: true }
      : { silent: true }
    return api
      .request(`/api/invitations/${this.invitationId}/participants`, {}, options)
      .then((data) => {
        this.applyDetail(this.data.detail, !!data.joined)
      })
      .catch(() => {
        // 参与者列表失败不影响详情展示
      })
  },

  /**
   * 把后端邀约 + 我的加入状态换算成页面展示数据。
   * 按钮三种形态：可加入 / 可退出 / 不可操作（已满、已结束）。
   */
  applyDetail(detail, joined) {
    if (!detail) return
    const status = detail.status
    const canJoin = status === 'recruiting' && !joined
    const canLeave = joined && status !== 'finished'

    let actionLabel = '加入邀约'
    let actionType = 'join'
    if (joined) {
      actionLabel = canLeave ? '退出邀约' : '已加入'
      actionType = 'leave'
    } else if (status === 'full') {
      actionLabel = '名额已满'
      actionType = ''
    } else if (status === 'finished') {
      actionLabel = '邀约已结束'
      actionType = ''
    }

    this.setData({
      detail: {
        ...detail,
        typeLabel: TYPE_LABELS[detail.type] || detail.type,
        statusLabel: STATUS_LABELS[status] || status,
        startTimeText: formatDateTime(detail.start_time)
      },
      joined,
      actionLabel,
      actionType,
      actionDisabled: !canJoin && !canLeave,
      loading: false,
      notFound: false,
      error: false
    })
  },

  onAction() {
    if (this.data.actionDisabled || this.data.submitting) return
    if (this.data.actionType === 'join') {
      this.onJoin()
    } else if (this.data.actionType === 'leave') {
      this.onLeave()
    }
  },

  onJoin() {
    this.setData({ submitting: true })
    api
      .requestAsUser(
        `/api/invitations/${this.invitationId}/join`,
        {},
        { method: 'POST', silent: true }
      )
      .then((detail) => {
        toast.show('加入成功', { icon: 'success' })
        this.applyDetail(detail, true)
      })
      .catch((res) => this.handleActionError(res, '加入失败，请稍后重试'))
      .finally(() => this.setData({ submitting: false }))
  },

  onLeave() {
    this.setData({ submitting: true })
    api
      .requestAsUser(
        `/api/invitations/${this.invitationId}/join`,
        {},
        { method: 'DELETE', silent: true }
      )
      .then((detail) => {
        toast.show('已退出邀约')
        this.applyDetail(detail, false)
      })
      .catch((res) => this.handleActionError(res, '退出失败，请稍后重试'))
      .finally(() => this.setData({ submitting: false }))
  },

  handleActionError(res, fallback) {
    const code = res && res.data && res.data.code
    toast.show(errors.messageOf(res, fallback))
    // 未登录：引导去登录页
    if (code === 40101 || (res && res.statusCode === 401)) {
      wx.navigateTo({ url: '/pages/login/login' })
      return
    }
    // 名额被抢光 / 邀约已结束：刷新一次详情，让按钮与人数跟上真实状态
    if (res && (res.statusCode === 409 || res.statusCode === 404)) {
      this.fetchDetail()
    }
  },

  onRetry() {
    this.fetchDetail()
  },

  onBack() {
    wx.navigateBack()
  }
})
