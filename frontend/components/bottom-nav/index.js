Component({
  properties: {
    current: String
  },
  data: {
    tabs: [
      { key: 'square', label: '广场' },
      { key: 'publish', label: '发布' },
      { key: 'drafts', label: '草稿箱' },
      { key: 'profile', label: '我的' }
    ]
  },
  methods: {
    changeTab(event) {
      const key = event.currentTarget.dataset.key
      if (key === this.data.current || this.switching) return
      this.switching = true
      wx.reLaunch({
        url: '/pages/' + key + '/index',
        fail: () => {
          this.switching = false
          wx.showToast({ title: '页面打开失败，请重试', icon: 'none' })
        }
      })
    }
  }
})
