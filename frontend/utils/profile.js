// 个人中心展示与编辑的纯逻辑：脱敏、标签校验、缓存清理。
// 不依赖 wx，便于在 node 测试里直接引用。
const TAG_LIMIT = 5
const TAG_MAX_LENGTH = 12
const PROFILE_CACHE_KEY = "profileCache"
const AVATAR_CACHE_KEY = "avatarCache"

// 手机号只用于展示：13812345678 -> 138****5678
function maskPhone(phone) {
  const digits = String(phone || "").replace(/\D/g, "")
  if (digits.length !== 11) return ""
  return digits.slice(0, 3) + "****" + digits.slice(7)
}

// 标签输入支持中英文逗号、分号、顿号分隔；去空白去重后再判断上限
function normalizeTags(input) {
  const raw = Array.isArray(input) ? input : String(input || "").split(/[,，;；、\s]+/)
  const tags = []
  for (let i = 0; i < raw.length; i += 1) {
    const tag = String(raw[i] == null ? "" : raw[i]).trim()
    if (!tag) continue
    if (tag.length > TAG_MAX_LENGTH) {
      return { tags, error: "单个标签不超过 " + TAG_MAX_LENGTH + " 个字符" }
    }
    if (tags.indexOf(tag) === -1) tags.push(tag)
    if (tags.length > TAG_LIMIT) {
      return { tags: tags.slice(0, TAG_LIMIT), error: "兴趣标签最多 " + TAG_LIMIT + " 个" }
    }
  }
  return { tags, error: "" }
}

// 把接口返回整理成页面可直接渲染的字段；未绑定字段给出明确文案而不是空白
function buildProfileView(payload) {
  const data = payload || {}
  const studentId = data.student_id ? String(data.student_id) : ""
  const phoneMasked = data.masked_phone || maskPhone(data.phone)
  const tags = Array.isArray(data.interest_tags) ? data.interest_tags.map(String) : []
  return {
    nickname: data.nickname || "校园搭子用户",
    avatar: data.avatar || "",
    studentId: studentId,
    studentIdBound: !!studentId,
    phoneMasked: phoneMasked,
    phoneBound: !!phoneMasked,
    tags: tags,
    tagsText: tags.join("、"),
    bindingHint: studentId && phoneMasked ? "" : "学号与手机号绑定后不可自行修改，如需更正请联系管理员"
  }
}

function rememberProfile(payload) {
  try {
    const view = buildProfileView(payload)
    // 只缓存展示所需字段，不落完整手机号与令牌
    wx.setStorageSync(PROFILE_CACHE_KEY, {
      nickname: view.nickname,
      avatar: view.avatar,
      studentId: view.studentId,
      phoneMasked: view.phoneMasked,
      tags: view.tags
    })
  } catch (_) {}
}

function readProfileCache() {
  try {
    return wx.getStorageSync(PROFILE_CACHE_KEY) || null
  } catch (_) {
    return null
  }
}

// 退出或切换账号时调用：清掉上一个用户的资料与头像，避免串号
function clearProfileCache() {
  try {
    wx.removeStorageSync(PROFILE_CACHE_KEY)
    wx.removeStorageSync(AVATAR_CACHE_KEY)
  } catch (_) {}
}

module.exports = {
  TAG_LIMIT,
  TAG_MAX_LENGTH,
  maskPhone,
  normalizeTags,
  buildProfileView,
  rememberProfile,
  readProfileCache,
  clearProfileCache
}
