const session = require('../../utils/session')
const api = require('../../utils/api')

const MAX_DESCRIPTION = 500
const MIN_MAX_COUNT = 2
const MAX_MAX_COUNT = 20
const MIN_LEAD_MINUTES = 10

const TYPES = [
  { key: 'study', label: '学习' },
  { key: 'sport', label: '运动' },
  { key: 'food', label: '美食' },
  { key: 'travel', label: '出行' },
  { key: 'other', label: '其他' }
]

const QUICK_TIMES = [
  { key: 'today-19', label: '今天 19:00', day: 0, time: '19:00' },
  { key: 'tomorrow-12', label: '明天 12:00', day: 1, time: '12:00' },
  { key: 'tomorrow-19', label: '明天 19:00', day: 1, time: '19:00' }
]

const FIELD_ORDER = ['title', 'type', 'location', 'date', 'time', 'maxCount', 'description']

function pad(value) {
  return value < 10 ? `0${value}` : `${value}`
}

function formatDate(date) {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

function addDays(date, days) {
  const next = new Date(date)
  next.setDate(next.getDate() + days)
  return next
}

function splitDateTime(value) {
  if (!value) {
    return { date: '', time: '' }
  }
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) {
    return { date: '', time: '' }
  }
  return {
    date: formatDate(date),
    time: `${pad(date.getHours())}:${pad(date.getMinutes())}`
  }
}

function generateRequestId() {
  return `req_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 10)}`
}

Page(session.protect({
  data: {
    types: TYPES,
    quickTimes: QUICK_TIMES,
    typeIndex: -1,
    typeLabel: '',
    draftId: null,
    form: {
      title: '',
      type: '',
      location: '',
      date: '',
      time: '19:00',
      maxCount: 4,
      description: ''
    },
    errors: {},
    focusField: '',
    canSubmit: false,
    submitting: false,
    savingDraft: false,
    today: '',
    maxDate: '',
    descriptionLength: 0,
    draftTip: ''
  },

  onLoad(options) {
    const query = options || {}
    const now = new Date()
    this.draftKey = `publish_draft_${session.currentUserId()}`
    this.published = false
    this.setData({
      today: formatDate(now),
      maxDate: formatDate(addDays(now, 30))
    })

    const draftId = Number(query.draftId)
    if (Number.isInteger(draftId) && draftId > 0) {
      this.setData({ draftId })
      this.loadDraftById(draftId)
      return
    }
    this.restoreDraft()
  },

  onUnload() {
    clearTimeout(this.saveTimer)
    this.saveTimer = null
    // 发布成功后不再把已提交内容写回本地草稿，避免下次进入又“复活”
    if (!this.published) {
      this.persistLocalDraft()
    }
  },

  restoreDraft() {
    const local = wx.getStorageSync(this.draftKey)
    if (local && local.form) {
      this.applyForm(local.form, '已恢复上次未提交的本地草稿', local.draftId || null)
      return
    }
    this.loadServerDraft()
  },

  loadDraftById(draftId) {
    api
      .requestAsUser(`/api/invitations/drafts/${draftId}`)
      .then((draft) => {
        if (!draft) return
        this.applyForm(this.toForm(draft), '已打开草稿箱中的草稿', draft.id)
      })
      .catch(() => {
        this.setData({ draftTip: '草稿不存在或已被清理' })
      })
  },

  loadServerDraft() {
    api
      .requestAsUser('/api/invitations/draft')
      .then((draft) => {
        if (!draft) return
        this.applyForm(this.toForm(draft), '已恢复服务端草稿', draft.id)
      })
      .catch(() => {})
  },

  toForm(draft) {
    const time = splitDateTime(draft.start_time)
    return {
      title: draft.title || '',
      type: draft.type || '',
      location: draft.location || '',
      date: time.date,
      time: time.time || '19:00',
      maxCount: draft.max_count || 4,
      description: draft.description || ''
    }
  },

  applyForm(form, tip, draftId) {
    const typeIndex = TYPES.findIndex((item) => item.key === form.type)
    const merged = Object.assign({}, this.data.form, form)
    this.setData(
      {
        form: merged,
        draftId: draftId || this.data.draftId,
        typeIndex,
        typeLabel: typeIndex >= 0 ? TYPES[typeIndex].label : '',
        descriptionLength: (merged.description || '').length,
        draftTip: tip || ''
      },
      () => this.refreshCanSubmit()
    )
  },

  updateField(field, value) {
    const patch = {}
    patch[`form.${field}`] = value
    patch[`errors.${field}`] = ''
    patch.focusField = ''
    this.pendingRequestId = null
    this.setData(patch, () => {
      this.refreshCanSubmit()
      this.scheduleLocalSave()
    })
  },

  onTitleInput(event) {
    this.updateField('title', event.detail.value)
  },

  onLocationInput(event) {
    this.updateField('location', event.detail.value)
  },

  onDescriptionInput(event) {
    const value = event.detail.value
    this.pendingRequestId = null
    this.setData(
      {
        'form.description': value,
        'errors.description': '',
        focusField: '',
        descriptionLength: value.length
      },
      () => {
        this.refreshCanSubmit()
        this.scheduleLocalSave()
      }
    )
  },

  onTypeChange(event) {
    const index = Number(event.detail.value)
    const type = TYPES[index]
    if (!type) return
    this.pendingRequestId = null
    this.setData(
      {
        typeIndex: index,
        typeLabel: type.label,
        'form.type': type.key,
        'errors.type': '',
        focusField: ''
      },
      () => {
        this.refreshCanSubmit()
        this.scheduleLocalSave()
      }
    )
  },

  onDateChange(event) {
    this.updateField('date', event.detail.value)
  },

  onTimeChange(event) {
    this.updateField('time', event.detail.value)
  },

  onQuickTime(event) {
    const { day, time } = event.currentTarget.dataset
    const date = formatDate(addDays(new Date(), Number(day)))
    this.pendingRequestId = null
    this.setData(
      {
        'form.date': date,
        'form.time': time,
        'errors.date': '',
        'errors.time': '',
        focusField: ''
      },
      () => {
        this.refreshCanSubmit()
        this.scheduleLocalSave()
      }
    )
  },

  changeCount(event) {
    const delta = Number(event.currentTarget.dataset.delta)
    const next = Math.min(MAX_MAX_COUNT, Math.max(MIN_MAX_COUNT, this.data.form.maxCount + delta))
    if (next === this.data.form.maxCount) return
    this.updateField('maxCount', next)
  },

  refreshCanSubmit() {
    const form = this.data.form
    const canSubmit = Boolean(
      form.title.trim() &&
        form.type &&
        form.location.trim() &&
        form.date &&
        form.time &&
        !this.data.submitting &&
        !this.data.savingDraft
    )
    this.setData({ canSubmit })
  },

  composeStartTime() {
    const { date, time } = this.data.form
    if (!date || !time) return null
    // 选择器给的是手机本地时间；toISOString() 统一转成 UTC，后端按 UTC 存储与校验
    const start = new Date(`${date}T${time}:00`)
    return Number.isNaN(start.getTime()) ? null : start
  },

  validate() {
    const form = this.data.form
    const errors = {}
    const title = form.title.trim()
    const location = form.location.trim()

    if (title.length < 4 || title.length > 30) {
      errors.title = '标题需 4-30 个字符'
    }
    if (!form.type) {
      errors.type = '请选择搭子类型'
    }
    if (location.length < 2 || location.length > 50) {
      errors.location = '地点需 2-50 个字符'
    }
    if (!form.date) {
      errors.date = '请选择日期'
    }
    if (!form.time) {
      errors.time = '请选择时间'
    }

    const start = this.composeStartTime()
    if (start && start.getTime() < Date.now() + MIN_LEAD_MINUTES * 60 * 1000) {
      errors.time = `开始时间需晚于当前 ${MIN_LEAD_MINUTES} 分钟`
    }
    if (form.maxCount < MIN_MAX_COUNT || form.maxCount > MAX_MAX_COUNT) {
      errors.maxCount = `人数需在 ${MIN_MAX_COUNT}-${MAX_MAX_COUNT} 之间`
    }
    if (form.description.length > MAX_DESCRIPTION) {
      errors.description = `备注最多 ${MAX_DESCRIPTION} 字`
    }

    this.setData({ errors })
    if (Object.keys(errors).length > 0) {
      this.focusFirstError(errors)
      return false
    }
    return true
  },

  focusFirstError(errors) {
    const field = FIELD_ORDER.find((key) => errors[key])
    if (!field) return
    // 日期与时间共用一个“开始时间”区块
    const anchor = field === 'date' || field === 'time' ? 'time' : field
    this.setData({ focusField: field })
    wx.pageScrollTo({
      selector: `#field-${anchor}`,
      duration: 200,
      fail: () => {}
    })
  },

  onSubmit() {
    if (this.data.submitting || this.data.savingDraft) return
    if (!this.validate()) {
      const firstError = Object.values(this.data.errors)[0]
      wx.showToast({ title: firstError || '请检查表单填写', icon: 'none' })
      return
    }

    const form = this.data.form
    const start = this.composeStartTime()
    if (!start) {
      wx.showToast({ title: '请选择有效的开始时间', icon: 'none' })
      return
    }
    // 同一次填写复用同一个幂等键：网络重试不会重复创建；改字段后会重新生成
    const requestId = this.pendingRequestId || generateRequestId()
    this.pendingRequestId = requestId
    this.setData({ submitting: true, draftTip: '' }, () => this.refreshCanSubmit())

    api
      .requestAsUser(
        '/api/invitations',
        {
          title: form.title.trim(),
          type: form.type,
          location: form.location.trim(),
          start_time: start.toISOString(),
          max_count: form.maxCount,
          description: form.description.trim() || null,
          draft_id: this.data.draftId || null,
          client_request_id: requestId
        },
        { method: 'POST' }
      )
      .then(() => {
        this.published = true
        this.pendingRequestId = null
        clearTimeout(this.saveTimer)
        this.saveTimer = null
        wx.removeStorageSync(this.draftKey)
        wx.showToast({ title: '发布成功', icon: 'success' })
        setTimeout(() => {
          wx.navigateBack({
            fail: () => wx.redirectTo({ url: '/pages/square/index' })
          })
        }, 800)
      })
      .catch((res) => this.handleSubmitError(res))
      .finally(() => {
        this.setData({ submitting: false }, () => this.refreshCanSubmit())
      })
  },

  handleSubmitError(res) {
    if (res && res.statusCode === 401) {
      this.pendingRequestId = null
      wx.showToast({ title: '请先登录后再发布', icon: 'none' })
      return
    }
    if (res && res.statusCode === 422 && res.data && Array.isArray(res.data.data)) {
      const errors = {}
      res.data.data.forEach((item) => {
        const last = item.loc && item.loc[item.loc.length - 1]
        const field = last === 'start_time' ? 'time' : last
        if (field) {
          errors[field] = String(item.msg).replace('Value error, ', '')
        }
      })
      this.setData({ errors })
      this.focusFirstError(errors)
      wx.showToast({ title: '请检查表单填写', icon: 'none' })
      return
    }
    if (res && res.data && res.data.code === 40001) {
      wx.showToast({ title: res.data.msg || '参数不合法', icon: 'none' })
      return
    }
    wx.showToast({ title: '发布失败，请稍后重试', icon: 'none' })
  },

  onSaveDraft() {
    if (this.data.submitting || this.data.savingDraft) return
    this.persistLocalDraft()

    const form = this.data.form
    const start = this.composeStartTime()
    const draftId = this.data.draftId
    const path = draftId ? `/api/invitations/drafts/${draftId}` : '/api/invitations/drafts'
    const method = draftId ? 'PUT' : 'POST'
    // 立即置位，第一次 POST 返回前再次点击不会重复创建草稿
    this.setData({ savingDraft: true, draftTip: '正在保存…' }, () => this.refreshCanSubmit())

    api
      .requestAsUser(
        path,
        {
          title: form.title.trim(),
          type: form.type || null,
          location: form.location.trim(),
          start_time: start ? start.toISOString() : null,
          max_count: form.maxCount,
          description: form.description.trim() || null
        },
        { method }
      )
      .then((draft) => {
        this.setData({
          draftId: draft.id,
          draftTip: '草稿已保存，可在「草稿箱」继续编辑'
        })
        this.persistLocalDraft()
      })
      .catch((res) => {
        if (res && res.statusCode === 404) {
          // 草稿已被清理或删除：下次保存自动新建一份
          this.setData({ draftId: null })
        }
        const tip =
          res && res.statusCode === 401
            ? '请先登录后再保存到服务端'
            : '已保存到本地，服务端暂不可用'
        this.setData({ draftTip: tip })
      })
      .finally(() => {
        this.setData({ savingDraft: false }, () => this.refreshCanSubmit())
      })
  },

  goDrafts() {
    wx.navigateTo({ url: '/pages/drafts/index' })
  },

  scheduleLocalSave() {
    if (this.published) return
    clearTimeout(this.saveTimer)
    this.saveTimer = setTimeout(() => this.persistLocalDraft(), 600)
  },

  persistLocalDraft() {
    if (this.published) return
    const form = this.data.form
    if (!form.title && !form.location && !form.description) return
    wx.setStorageSync(this.draftKey, {
      form,
      draftId: this.data.draftId,
      savedAt: Date.now()
    })
  }
}))
