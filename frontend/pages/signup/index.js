const api = require('../../utils/api')

const STUDENT_ID_PATTERN = /^\d{8,20}$/
const PHONE_PATTERN = /^1[3-9]\d{9}$/
const NICKNAME_PATTERN = /^[\u4e00-\u9fffA-Za-z0-9_-]{1,32}$/
const FIELD_ORDER = ['studentId', 'phone', 'nickname', 'password', 'confirmPassword']

const FIELD_MESSAGES = {
  studentId: '学号须为8至20位数字，且不能与手机号格式相同',
  phone: '请输入正确的11位手机号',
  nickname: '昵称需为1至32个汉字、字母、数字、下划线或短横线',
  password: '密码需为6至32位，首尾不能有空格',
  confirmPassword: '两次输入的密码不一致'
}

function toast(title) {
  wx.showToast({ title, icon: 'none' })
}

Page({
  data: {
    studentId: '',
    phone: '',
    nickname: '',
    password: '',
    confirmPassword: '',
    showPassword: false,
    showConfirm: false,
    errors: {},
    focusField: '',
    submitting: false
  },

  onStudentIdInput(e) {
    this.updateField('studentId', e.detail.value)
  },

  onPhoneInput(e) {
    this.updateField('phone', e.detail.value)
  },

  onNicknameInput(e) {
    this.updateField('nickname', e.detail.value)
  },

  onPasswordInput(e) {
    this.updateField('password', e.detail.value)
  },

  onConfirmInput(e) {
    this.updateField('confirmPassword', e.detail.value)
  },

  updateField(field, value) {
    const patch = {}
    patch[field] = value
    patch[`errors.${field}`] = ''
    this.setData(patch)
  },

  onFieldBlur(event) {
    if (this.data.focusField === event.currentTarget.id) {
      this.setData({ focusField: '' })
    }
  },

  togglePassword() {
    this.setData({ showPassword: !this.data.showPassword })
  },

  toggleConfirm() {
    this.setData({ showConfirm: !this.data.showConfirm })
  },

  validate() {
    const errors = {}
    const studentId = this.data.studentId.trim()
    const phone = this.data.phone.trim()
    const nickname = this.data.nickname.trim()
    const password = this.data.password
    const confirm = this.data.confirmPassword

    if (!studentId) {
      errors.studentId = '请输入学号'
    } else if (!STUDENT_ID_PATTERN.test(studentId) || PHONE_PATTERN.test(studentId)) {
      errors.studentId = FIELD_MESSAGES.studentId
    }
    if (!phone) {
      errors.phone = '请输入手机号'
    } else if (!PHONE_PATTERN.test(phone)) {
      errors.phone = FIELD_MESSAGES.phone
    }
    if (!nickname) {
      errors.nickname = '请输入昵称'
    } else if (!NICKNAME_PATTERN.test(nickname)) {
      errors.nickname = FIELD_MESSAGES.nickname
    }
    if (!password) {
      errors.password = '请输入密码'
    } else if (
      password.length < 6 ||
      password.length > 32 ||
      password !== password.trim()
    ) {
      errors.password = FIELD_MESSAGES.password
    }
    if (!confirm) {
      errors.confirmPassword = '请再次输入密码'
    } else if (confirm !== password) {
      errors.confirmPassword = FIELD_MESSAGES.confirmPassword
    }

    this.setData({ errors })
    return errors
  },

  focusFirstError(errors) {
    const field = FIELD_ORDER.find((key) => errors[key])
    if (!field) return
    this.setData({ focusField: field })
    wx.pageScrollTo({
      selector: `#field-${field}`,
      duration: 200,
      fail: () => {}
    })
  },

  submit() {
    if (this.data.submitting) return
    const errors = this.validate()
    if (Object.keys(errors).length > 0) {
      this.focusFirstError(errors)
      toast('请检查注册信息')
      return
    }

    const payload = {
      student_id: this.data.studentId.trim(),
      phone: this.data.phone.trim(),
      nickname: this.data.nickname.trim(),
      password: this.data.password
    }
    this.setData({ submitting: true })
    api
      .request('/api/user/register', payload, { method: 'POST' })
      .then((body) => {
        if (!body || body.code !== 200) {
          this.handleRegisterError({ statusCode: 200, data: body || {} })
          return
        }
        // 不在页面/本地存储保留明文密码
        this.setData({ password: '', confirmPassword: '' })
        wx.showToast({ title: '注册成功', icon: 'success' })
        setTimeout(() => {
          wx.navigateBack({
            fail: () => wx.redirectTo({ url: '/pages/login/login' })
          })
        }, 600)
      })
      .catch((res) => this.handleRegisterError(res))
      .finally(() => this.setData({ submitting: false }))
  },

  handleRegisterError(res) {
    const statusCode = res && res.statusCode
    const body = (res && res.data) || {}
    if (!statusCode) {
      toast('网络连接失败，请检查网络后重试')
      return
    }
    if (statusCode >= 500) {
      toast('服务暂时不可用，请稍后重试')
      return
    }
    if (statusCode === 422 || body.code === 40001) {
      this.applyServerFieldErrors(body)
      toast('请检查注册信息')
      return
    }
    if (statusCode === 400 || statusCode === 409) {
      const message = String(body.msg || '')
      const errors = {}
      if (message.includes('学号')) {
        errors.studentId = '该学号已被绑定，请更换或直接登录'
      } else if (message.includes('手机号')) {
        errors.phone = '该手机号已被绑定，请更换或直接登录'
      }
      if (Object.keys(errors).length > 0) {
        this.setData({ errors })
        this.focusFirstError(errors)
      } else {
        toast('注册失败，请检查填写内容后重试')
      }
      return
    }
    toast('注册失败，请稍后重试')
  },

  applyServerFieldErrors(body) {
    const details = Array.isArray(body.data) ? body.data : []
    const fieldMap = {
      student_id: 'studentId',
      phone: 'phone',
      nickname: 'nickname',
      password: 'password'
    }
    const errors = {}
    details.forEach((item) => {
      const loc = item && item.loc
      const last = Array.isArray(loc) ? loc[loc.length - 1] : ''
      const field = fieldMap[last]
      if (field) {
        errors[field] = FIELD_MESSAGES[field] || '请检查填写内容'
      }
    })
    this.setData({ errors })
    this.focusFirstError(errors)
  },

  goLogin() {
    wx.navigateBack({
      fail: () => wx.redirectTo({ url: '/pages/login/login' })
    })
  }
})
