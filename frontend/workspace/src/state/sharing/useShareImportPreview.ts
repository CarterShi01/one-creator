import { useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { ImportPreview, ShareRecord } from "@oc/contract/sharing";
import { sharingApi } from "@/query/sharing.api";
import { sharingKeys, sharingQueries } from "@/query/sharing.queries";
import { explicitCopyTarget, shareLocalHasChanges, shareLocalProjectSlug } from "@/query/sharing-model";
import { useOperationMutation } from "@/query/operation-mutation";

/** Restores this instance's durable preview; reads never create another copy. */
export function useShareImportPreview(item: ShareRecord | undefined, requested = false) {
  const client = useQueryClient();
  const local = item?.local, localId = local?.preview_id || "";
  const [prepared, setPrepared] = useState<ImportPreview | null>(null);
  const [dismissed, setDismissed] = useState("");
  const [copying, setCopying] = useState(false);
  const [copyFrom, setCopyFrom] = useState("");
  const [target, setTarget] = useState("");
  const restored = useQuery({ ...sharingQueries.importPreview(localId), enabled: Boolean(item && localId) });
  const saved = restored.data?.preview;
  const current = prepared && saved?.id === prepared.id ? saved : prepared;
  const preview = current || (!copying && saved?.id !== dismissed ? saved : null) || null;
  const needsRenew = Boolean(localId && !shareLocalHasChanges(local)
    && (local?.preview_expired || local?.state === "failed"));
  const readExisting = Boolean(localId && !needsRenew);
  const currentSlug = shareLocalProjectSlug(local) || saved?.target_slug || prepared?.target_slug || "";
  const existingSlug = copying ? copyFrom : currentSlug;
  const kind = copying ? "project" : saved?.kind || local?.result?.kind || prepared?.kind;
  const canCopy = kind === "project" && local?.state !== "unconfirmed" && !restored.isError
    && Boolean(saved?.result || local?.result || prepared?.result);
  const prepare = useOperationMutation({
    mutationFn: (copy: boolean) => {
      if (!item) throw new Error("请先读取分享记录。");
      let destination = target.trim() || undefined;
      if (copy) {
        if (!copying || kind !== "project" || local?.state === "unconfirmed" || restored.isError) {
          throw new Error("请先核对本实例原 Project 导入结果；待核对状态或读取失败时不创建另一份复制。");
        }
        destination = explicitCopyTarget(target, existingSlug);
      } else {
        if (shareLocalHasChanges(local)) throw new Error("本实例已有结果或待核对更改，请读取原预览 / 回执，不重新创建导入。");
        if (needsRenew) {
          if (!saved) throw new Error("请先读取原预览，确认原目标后再重新预览。");
          destination = saved.target_slug || undefined;
        }
      }
      return sharingApi.previewImport(item.id, destination);
    },
    retry: false,
    onSuccess: async (value) => {
      setPrepared(value.preview); setDismissed("");
      client.setQueryData(sharingKeys.importPreview(value.preview.id), value);
      await Promise.all([sharingKeys.item(item!.id), sharingKeys.mailbox("inbox"), sharingKeys.mailbox("sent")]
        .map((queryKey) => client.invalidateQueries({ queryKey })));
    },
  });
  const requestedPreview = useRef("");
  const { isPending: preparing, mutate: prepareImport } = prepare;
  useEffect(() => {
    if (!requested || !item || item.revoked_at || Date.parse(item.expires_at) <= Date.now()
        || requestedPreview.current === item.id || preparing || restored.isFetching || restored.isError
        || needsRenew && !saved) return;
    requestedPreview.current = item.id;
    if (!readExisting && !shareLocalHasChanges(local)) prepareImport(false);
  }, [requested, item, preparing, prepareImport, restored.isFetching, restored.isError, needsRenew, saved, readExisting, local]);
  return {
    preview, copying, target, setTarget, prepare, restored, readExisting, needsRenew, kind, existingSlug,
    busy: prepare.isPending || (readExisting && restored.isFetching),
    defaultAllowed: !shareLocalHasChanges(local) || Boolean(localId),
    canCopy,
    sameCopyTarget: Boolean(target.trim() && existingSlug && target.trim() === existingSlug),
    close: () => { setPrepared(null); setDismissed(preview?.id || localId); },
    beginCopy: () => {
      if (!canCopy) return;
      setCopyFrom(currentSlug); setPrepared(null); setDismissed(localId); setCopying(true); setTarget("");
    },
    cancelCopy: () => { setPrepared(null); setDismissed(""); setCopying(false); setCopyFrom(""); setTarget(""); },
    restore: () => { setDismissed(""); void restored.refetch(); },
    prepareDefault: () => {
      setDismissed("");
      if (readExisting) void restored.refetch();
      else prepare.mutate(false);
    },
  };
}
