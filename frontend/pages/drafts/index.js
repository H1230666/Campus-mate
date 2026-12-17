const session = require('../../utils/session')
const api = require('../../utils/api')

const TYPE_LABELS = {
  study: '学习',
  sport: '运动',
  food: '美食',
  travel: '出行',
  other: '其他'
}

function pad(value) {
  return value < 10 ? `0${value}` : `${value}`
}

function formatTime(value) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  return `${date.getMonth() + 1}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

Page(session.protect({
  data: {
    drafts: [],
    loading: true,
    error: false
  },

  onShow() {
    this.loadDrafts()
  },

  onPullDownRefresh() {
    this.loadDrafts().finally(() => wx.stopPullDownRefresh())
  },

  loadDrafts() {
    this.setData({ loading: true, error: false })
    return api
      .requestAsUser('/api/invitations/drafts')
      .then((list) => {
        const drafts = (list || []).map((item) => ({
          ...item,
          titleText: item.title || '未命名草稿',
          typeLabel: TYPE_LABELS[item.type] || '未选择类型',
          locationText: item.location || '未填写地点',
          updatedText: formatTime(item.updated_at)
        }))
        this.setData({ drafts, loading: false })
      })
      .catch(() => {
        this.setData({ loading: false, error: true })
      })
  },

  onEdit(event) {
    const id = event.currentTarget.dataset.id
    wx.navigateTo({ url: `/pages/publish/index?draftId=${id}` })
  },

  onDelete(event) {
    const id = event.currentTarget.dataset.id
    wx.showModal({
      title: '删除草稿',
      content: '删除后不可恢复，确定继续吗？',
      confirmColor: '#e5484d',
      success: (res) => {
        if (res.confirm) {
          this.doDelete(id)
        }
      }
    })
  },

  doDelete(id) {
    api
      .requestAsUser(`/api/invitations/drafts/${id}`, {}, { method: 'DELETE' })
      .then(() => {
        wx.showToast({ title: '已删除', icon: 'success' })
        this.loadDrafts()
      })
      .catch(() => {
        wx.showToast({ title: '删除失败，请稍后重试', icon: 'none' })
      })
  },

  onCreate() {
    wx.navigateTo({ url: '/pages/publish/index' })
  },

  onRetry() {
    this.loadDrafts()
  }
}))
