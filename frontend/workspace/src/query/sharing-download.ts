import type { DraftRecord } from "@oc/contract/sharing";
import type { SaveFileInput } from "@/platform/contract";
import { changedRequestError, requestConnectionEpoch, requestEpoch } from "@/platform/request-context";
import { sharingApi } from "./sharing.api";
import { attachmentDigest } from "./sharing-model";

export async function downloadDraftPackage(
  draft: Pick<DraftRecord, "id" | "revision" | "attachments">,
  save: (input: SaveFileInput) => Promise<boolean>,
  api: Pick<typeof sharingApi, "draftPackage" | "draft"> = sharingApi,
): Promise<{ readonly saved: boolean; readonly digestVerified: boolean }> {
  const epoch = requestEpoch();
  const connectionEpoch = requestConnectionEpoch();
  const assertCurrent = () => {
    if (epoch !== requestEpoch() || connectionEpoch !== requestConnectionEpoch()) throw changedRequestError();
  };
  const expected = attachmentDigest(draft);
  const bytes = await api.draftPackage(draft.id);
  assertCurrent();
  const digest = expected.replace(/^sha256:/, "").toLowerCase();
  let digestVerified = false;
  if (/^[a-f0-9]{64}$/.test(digest) && globalThis.crypto?.subtle) {
    const hash = new Uint8Array(await globalThis.crypto.subtle.digest("SHA-256", bytes.slice().buffer));
    const actual = Array.from(hash, (value) => value.toString(16).padStart(2, "0")).join("");
    if (actual !== digest) throw new Error("下载包与当前显示的附件摘要不同，没有保存。请重读草稿后核对版本，再下载复核。");
    digestVerified = true;
  }
  assertCurrent();
  const current = (await api.draft(draft.id)).draft;
  assertCurrent();
  if (current.revision !== draft.revision || attachmentDigest(current) !== expected) {
    throw new Error("下载期间草稿版本或附件已更新，没有保存。请重读当前 revision / digest 后重新下载复核。");
  }
  const saved = await save({ suggestedName: "oc-share-draft.zip", type: "application/zip", bytes });
  return { saved, digestVerified };
}
