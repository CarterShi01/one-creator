import { useCallback, useState } from "react";

/**
 * 对话栏的"展开/收起"是**跨全部频道的 shell 状态**,存 localStorage(不是 URL)——
 * 它不该出现在被分享的链接里:"我把对话栏开着"不是别人打开你链接时想继承的东西。
 * 默认收起 —— 常驻的是入口,不是信息流(见 ChatRail.tsx 头部四条红线)。
 */
const OPEN_KEY = "oc-cockpit:chat-open:v1";

export function useChatOpen(): [boolean, (v: boolean) => void] {
  const [open, setOpen] = useState(() => {
    try {
      return localStorage.getItem(OPEN_KEY) === "1";
    } catch {
      return false;
    }
  });
  const set = useCallback((v: boolean) => {
    setOpen(v);
    try {
      localStorage.setItem(OPEN_KEY, v ? "1" : "0");
    } catch {
      /* 记不住只是下次要再点一下 */
    }
  }, []);
  return [open, set];
}
