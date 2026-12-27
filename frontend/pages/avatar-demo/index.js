// #127 验收页：只用来演示与截图头像组件，D 组集成个人中心后可整页删除。
const api = require('../../utils/api')
const avatarUtil = require('../../utils/avatar')

Page({
  data: {
    avatar: '',
    updatedAt: '',
    loadError: ''
  },

  onShow() {
    this.loadProfile()
  },

  loadProfile() {
    api
      .requestAsUser('/api/user/info', {}, { method: 'GET' })
      .then((body) => {
        const avatar = (body && body.data && body.data.avatar) || ''
        this.setData({
          avatar: avatarUtil.isHttpUrl(avatar) ? avatar : '',
          loadError: ''
        })
      })
      .catch((res) => {
        const status = (res && res.statusCode) || 0
        this.setData({
          loadError: status === 401 ? '未登录，请先登录后验收' : '资料加载失败，可下拉重试'
        })
      })
  },

  onAvatarUpdated(event) {
    const avatar = (event.detail && event.detail.avatar) || ''
    this.setData({
      avatar,
      updatedAt: new Date().toLocaleTimeString('zh-CN', { hour12: false })
    })
    wx.showToast({ title: '头像已更新', icon: 'success' })
  },

  copyAvatar() {
    if (!this.data.avatar) return
    wx.setClipboardData({ data: this.data.avatar })
  }
})
