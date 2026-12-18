/**
 * 全局 toast 队列（issue #87）。
 *
 * 连续报错时 wx.showToast 会互相覆盖、闪烁，这里做三件事：
 * 1. 串行展示：上一条消失后再弹下一条（最多排队 2 条，超出丢弃最旧的）；
 * 2. 去重：1 秒内重复的同一句提示只弹一次；
 * 3. 统一时长：默认 1800ms，调用方可覆盖。
 */

const MAX_PENDING = 2
const DEFAULT_DURATION = 1800
const DEDUPE_WINDOW = 1000

const pending = []
let showing = false

function flush() {
  if (showing || pending.length === 0) return
  const item = pending.shift()
  showing = true
  wx.showToast({
    title: item.text,
    icon: 'none',
    duration: item.duration
  })
  setTimeout(() => {
    showing = false
    flush()
  }, item.duration + 100)
}

function showToast(text, options) {
  const message = String(text == null ? '' : text).trim()
  if (!message) return

  const opts = options || {}
  const duration = opts.duration || DEFAULT_DURATION
  const now = Date.now()
  const last = pending[pending.length - 1]

  if (last && last.text === message && now - last.at < DEDUPE_WINDOW) {
    return
  }
  if (pending.length >= MAX_PENDING) {
    pending.shift()
  }
  pending.push({ text: message, duration, at: now })
  flush()
}

module.exports = { showToast }
