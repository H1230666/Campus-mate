const TYPE_LABELS = { study: '学习', sport: '运动', food: '美食', travel: '出行', other: '其他' }
const STATUS_LABELS = { recruiting: '招募中', full: '已满', finished: '已结束', canceled: '已取消' }
function pad(v) { return String(v).padStart(2, '0') }
function formatDateTime(value) {
  const d = new Date(value)
  if (!value || Number.isNaN(d.getTime())) return '时间待确认'
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}
function present(item) {
  const status = item.display_status || item.status
  return Object.assign({}, item, { typeLabel: TYPE_LABELS[item.type] || '其他',
    statusLabel: STATUS_LABELS[status] || '状态待确认', stateClass: status,
    startTimeText: formatDateTime(item.start_time) })
}
module.exports = { present, formatDateTime }
