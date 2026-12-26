// 个人中心展示与编辑的纯逻辑：字段归一、标签校验、缓存清理。
// 不依赖 wx 之外的能力，便于在 node 测试里直接引用。
// 契约以 main 的 UserResponse 为准：phone_masked / student_id / identity_bound / interest_tags，
// 前端不再自行从完整手机号推导脱敏值。
const TAG_LIMIT = 5
const TAG_TOTAL_MAX = 128
const PROFILE_CACHE_KEY = "profileCache"
const AVATAR_CACHE_KEY = "avatarCache"

// 与后端 UserUpdate.validate_tags 保持一致：最多 5 个、合计不超过 128 字符、单项不含逗号
function normalizeTags(input) {
  const raw = Array.isArray(input) ? input : String(input || "").split(/[,，;；、\s]+/)
  const tags = []
  for (let i = 0; i < raw.length; i += 1) {
    const tag = String(raw[i] == null ? "" : raw[i]).trim()
    if (!tag) continue
    if (tag.indexOf(",") !== -1 || tag.indexOf("，") !== -1) {
      return { tags, error: "单个标签不能包含逗号" }
    }
    if (tags.indexOf(tag) === -1) tags.push(tag)
  }
  if (tags.length > TAG_LIMIT) {
    return { tags: tags.slice(0, TAG_LIMIT), error: "最多 " + TAG_LIMIT + " 个兴趣标签" }
  }
  if (tags.join(",").length > TAG_TOTAL_MAX) {
    return { tags, error: "兴趣标签总长度不超过 " + TAG_TOTAL_MAX + " 个字符" }
  }
  return { tags, error: "" }
}

// 把接口返回整理成页面可直接渲染的字段；未绑定字段给出明确文案而不是空白
function buildProfileView(payload) {
  const data = payload || {}
  const studentId = data.student_id ? String(data.student_id) : ""
  const phoneMasked = data.phone_masked || ""
  const tags = Array.isArray(data.interest_tags) ? data.interest_tags.map(String) : []
  const identityBound = typeof data.identity_bound === "boolean"
    ? data.identity_bound
    : !!(studentId && phoneMasked)
  return {
    nickname: data.nickname || "校园搭子用户",
    avatar: data.avatar || "",
    studentId: studentId,
    studentIdBound: !!studentId,
    phoneMasked: phoneMasked,
    phoneBound: !!phoneMasked,
    identityBound: identityBound,
    tags: tags,
    tagsText: tags.join("、"),
    bindingHint: identityBound ? "" : "学号与手机号需同时绑定，绑定后不可自行修改，如需更正请联系管理员"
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
  TAG_TOTAL_MAX,
  normalizeTags,
  buildProfileView,
  rememberProfile,
  readProfileCache,
  clearProfileCache
}
