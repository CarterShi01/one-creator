import { deadSources, loadSnapshot } from "@/lib/snapshot";

/** 频道页共用的加载 + 元信息计算。 */
export async function loadForChannel() {
  const res = await loadSnapshot();
  if (!res.ok) return { ok: false as const, error: res.error };
  const { snap, ageMinutes, stale } = res;
  const dead = deadSources(snap);
  return {
    ok: true as const,
    snap,
    ageMinutes,
    stale,
    deadCount: dead.length,
    sourceCount: Object.keys(snap.sources).length,
    srcErr: (k: string) => (snap.sources[k]?.ok ? null : snap.sources[k]?.error || "源不可用"),
  };
}
