// frontend/utils/api.js
// 页面统一从这里引入请求能力；具体实现收敛在 utils/request.js，
// 这里只做转发，避免出现两套错误处理逻辑（issue #31）。

module.exports = require('./request')
