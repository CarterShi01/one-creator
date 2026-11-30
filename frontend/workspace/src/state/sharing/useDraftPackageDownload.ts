import { useState } from "react";
import type { DraftRecord } from "@oc/contract/sharing";
import { downloadDraftPackage } from "@/query/sharing-download";
import { sharingFailure } from "@/query/sharing-model";
import { getPlatformBridge } from "@/platform/runtime";

export function useDraftPackageDownload(draft: DraftRecord) {
  const [busy, setBusy] = useState(false), [message, setMessage] = useState(""), [error, setError] = useState("");
  return {
    busy, message, error,
    download: async () => {
      if (busy) return;
      setBusy(true); setMessage(""); setError("");
      try {
        const result = await downloadDraftPackage(draft, (input) => getPlatformBridge().saveFile(input));
        setMessage(!result.saved ? "已取消保存。没有发送，也没有上传任何内容。"
          : result.digestVerified ? "附件已保存到本机，内容与这一版草稿一致。下载没有上传任何内容，也没有改动来源。"
            : "附件已保存到本机。这个环境没法再核对一次文件是否完整，请打开后自己看一遍。");
      } catch (reason) { setError(sharingFailure(reason)); }
      finally { setBusy(false); }
    },
  };
}
