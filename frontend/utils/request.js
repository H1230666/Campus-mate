const session = require('./session')
// frontend/utils/request.js
const baseUrl = "http://127.0.0.1:8000"; // 后端接口地址，上线改成真实地址

// 业务错误码 → 兜底中文提示（后端返回 msg 时以 msg 为准）
const CODE_HINTS = {
  400: "请求参数有误",
  40001: "参数校验失败，请检查填写内容",
  401: "登录已失效，请重新登录",
  403: "没有权限执行该操作",
  404: "请求的内容不存在",
  405: "请求方式不支持",
  42001: "邀约不存在或已被删除",
  42002: "名额已满，无法加入",
  42003: "你已经加入过该邀约",
  42004: "你还没有加入该邀约",
  42005: "当前状态下不允许该操作",
  42006: "邀约已结束，无法继续操作",
  42007: "只有发布者可以进行该操作",
  50001: "服务器开小差了，请稍后再试"
};

const showToast = (msg) => {
  wx.showToast({
    title: msg,
    icon: "none",
    duration: 2000
  });
};

/**
 * 统一解析错误提示：优先使用后端 msg，其次按业务码兜底。
 */
const resolveMessage = (body, fallback) => {
  if (body && body.msg) return body.msg;
  if (body && CODE_HINTS[body.code]) return CODE_HINTS[body.code];
  return fallback;
};

const request = (options) => {
  const token = wx.getStorageSync("token")
  return new Promise((resolve, reject) => {
    wx.request({
      url: baseUrl + options.url,
      method: options.method || "GET",
      data: options.data || {},
      header: {
        "content-type": "application/json",
        "Authorization": token ? "Bearer " + token : ""
      },
      success: (res) => {
        const body = res.data || {};
        if (res.statusCode >= 200 && res.statusCode < 300) {
          // 捕获后端业务错误码（兼容 code=0 与历史接口的 code=200）
          if (body.code !== 0 && body.code !== 200) {
            showToast(resolveMessage(body, "业务请求异常"));
            reject(body);
            return;
          }
          resolve(body);
          return;
        }
        if (res.statusCode === 401) {
          // 统一交给 session.unauthorized：只校验“仍是当前令牌”才跳登录页，
          // 自身带防重复跳转和一次性提示，避免与这里重复 toast / 重复 navigateTo，
          // 也避免旧请求的 401 把用户重新登录后的新会话带回登录页。
          session.unauthorized(token);
          reject(body);
          return;
        }
        if (res.statusCode === 404) {
          showToast(resolveMessage(body, "请求的内容不存在"));
          wx.navigateTo({ url: "/pages/error/error" });
          reject(body);
          return;
        }
        // 403 / 409 / 422 等业务错误：只弹提示，不跳错误页
        showToast(resolveMessage(body, `请求失败（${res.statusCode}）`));
        reject(body);
      },
      fail: (err) => {
        // 网络失败、断网
        showToast("网络请求失败，请检查网络");
        wx.navigateTo({ url: "/pages/error/error" });
        reject(err);
      }
    });
  });
};

export default request;
