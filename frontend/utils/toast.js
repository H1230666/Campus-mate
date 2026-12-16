// frontend/utils/toast.js
// 全局 toast 队列（issue #46）：同一时刻只展示 1 条，最多排队 2 条，
// 1 秒内的重复文案直接丢弃，避免连续报错时提示刷屏、互相覆盖。

const MAX_PENDING = 2
const DEDUPE_WINDOW = 1000
const DEFAULT_DURATION = 2000

let showing = false
let pending = []
let lastMessage = ''
let lastAt = 0
let timer = null

function play(item) {
  showing = true
  wx.showToast({
    title: item.message,
    icon: item.icon,
    duration: item.duration,
    mask: false
  })
  // wx.showToast 没有「展示结束」回调，按展示时长回收，留 100ms 缓冲
  timer = setTimeout(() => {
    timer = null
    showing = false
    const next = pending.shift()
    if (next) {
      play(next)
    }
  }, item.duration + 100)
}

/**
 * 展示一条提示。
 * @param {string} message 文案，空文案直接忽略
 * @param {object} [options] { icon, duration }
 */
function show(message, options) {
  const text = String(message || '').trim()
  if (!text) return

  const opts = options || {}
  const now = Date.now()
  if (text === lastMessage && now - lastAt < DEDUPE_WINDOW) {
    return
  }
  lastMessage = text
  lastAt = now

  const item = {
    message: text,
    icon: opts.icon || 'none',
    duration: opts.duration || DEFAULT_DURATION
  }

  if (showing) {
    // 队列满了丢最旧的一条，保证新错误一定能被看到
    if (pending.length >= MAX_PENDING) {
      pending.shift()
    }
    pending.push(item)
    return
  }

  play(item)
}

// 页面切换/退出时清空队列，避免旧提示飘到新页面
function clear() {
  pending = []
  showing = false
  if (timer) {
    clearTimeout(timer)
    timer = null
  }
  if (wx.hideToast) {
    wx.hideToast()
  }
}

module.exports = { show, clear }
