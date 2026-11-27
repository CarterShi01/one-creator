export interface ShareHandoff {
  readonly shareId: string;
  readonly instanceId: string;
  readonly origin: string | null;
}

export function readShareHandoff(search: string): ShareHandoff | null {
  const query = new URLSearchParams(search);
  if (!query.has("share") && !query.has("share_instance")) return null;
  const shareId = query.get("share"), instanceId = query.get("share_instance");
  if (!shareId || !/^share_[A-Za-z0-9_-]{24}$/.test(shareId)
      || !instanceId || !/^[A-Za-z0-9._~-]{1,128}$/.test(instanceId)
      || [...query.keys()].some((key) => !["share", "share_instance", "endpoint"].includes(key))
      || [...query.keys()].some((key) => query.getAll(key).length !== 1)) {
    throw new TypeError("分享导入链接不完整或包含不支持的参数。");
  }
  let origin: string | null = null;
  if (query.has("endpoint")) {
    const address = query.get("endpoint")!;
    if (address.length > 2048 || /[\s\\]/.test(address)
        || Array.from(address).some((char) => char.charCodeAt(0) < 32 || char.charCodeAt(0) === 127)) {
      throw new TypeError("分享目标地址不能包含空白或控制字符。");
    }
    const url = new URL(address);
    if (url.username || url.password || url.pathname !== "/" || url.search || url.hash
        || url.protocol !== "https:" && !(url.protocol === "http:" && ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname))) {
      throw new TypeError("分享目标必须是 HTTPS OC 地址或本机 HTTP 地址。");
    }
    origin = url.origin;
  }
  return { shareId, instanceId, origin };
}

export function shareHandoffHref(handoff: ShareHandoff): string {
  return `/cockpit?${new URLSearchParams({
    v: "user", share: handoff.shareId, share_intent: "import", share_instance: handoff.instanceId,
  })}`;
}

export function shareHandoffConnectHref(handoff: ShareHandoff): string {
  return `/connect?${new URLSearchParams({
    share: handoff.shareId, share_instance: handoff.instanceId,
    ...(handoff.origin ? { endpoint: handoff.origin } : {}),
  })}`;
}
