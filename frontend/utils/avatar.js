// 头像选择的纯逻辑：只做校验与地址处理，不调用 wx.*，便于在 node 里单测。
const MAX_AVATAR_BYTES = 2 * 1024 * 1024
const ALLOWED_EXTENSIONS = ['jpg', 'jpeg', 'png', 'webp']

function extensionOf(filePath) {
  const name = String(filePath || '')
  const index = name.lastIndexOf('.')
  return index === -1 ? '' : name.slice(index + 1).toLowerCase()
}

function formatSize(bytes) {
  const value = Number(bytes)
  if (!Number.isFinite(value) || value <= 0) return ''
  if (value >= 1024 * 1024) {
    const mb = value / (1024 * 1024)
    // 2MB 就显示 2MB，别写成 2.0MB
    return (Number.isInteger(mb) ? String(mb) : mb.toFixed(1)) + 'MB'
  }
  return Math.ceil(value / 1024) + 'KB'
}

/**
 * 选择阶段的本地预检：只拦明显不该发出去的请求，真实类型仍由服务端判定。
 * @returns {{ok: boolean, message?: string}}
 */
function validatePickedFile(file, maxBytes) {
  const limit = Number(maxBytes) > 0 ? Number(maxBytes) : MAX_AVATAR_BYTES
  const path = String((file && file.path) || '')
  if (!path) return { ok: false, message: '请选择头像图片' }

  if (ALLOWED_EXTENSIONS.indexOf(extensionOf(path)) === -1) {
    return { ok: false, message: '仅支持 JPG、PNG、WEBP 格式的头像' }
  }

  const size = Number((file && file.size) || 0)
  if (size < 0) return { ok: false, message: '无法读取所选图片，请重新选择' }
  if (size > limit) {
    return { ok: false, message: '头像图片不能超过 ' + formatSize(limit) }
  }
  return { ok: true }
}

function displayUrl(avatar) {
  return String(avatar || '').trim()
}

function isHttpUrl(url) {
  return /^https?:\/\/\S+$/i.test(String(url || '').trim())
}

function fileName(filePath) {
  const name = String(filePath || '')
  const index = name.lastIndexOf('/')
  return index === -1 ? name : name.slice(index + 1)
}

module.exports = {
  MAX_AVATAR_BYTES,
  ALLOWED_EXTENSIONS,
  extensionOf,
  formatSize,
  validatePickedFile,
  displayUrl,
  isHttpUrl,
  fileName
}
