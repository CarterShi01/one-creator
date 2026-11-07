"use strict";

function navigationState(contents) {
  if (!contents || contents.isDestroyed()) return { back: false, forward: false, reload: false };
  return { back: contents.navigationHistory.canGoBack(),
    forward: contents.navigationHistory.canGoForward(), reload: true };
}
function navigateView(contents, action) {
  if (!["back", "forward", "reload"].includes(action)) throw new Error("不支持的工作面导航操作。");
  const state = navigationState(contents);
  if (!state[action]) throw new Error("当前没有可执行的工作面导航。");
  if (action === "reload") contents.reload();
  else if (action === "back") contents.navigationHistory.goBack();
  else contents.navigationHistory.goForward();
  return navigationState(contents);
}
module.exports = { navigationState, navigateView };
