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
        setMessage(!result.saved ? "已取消这次附件包保存；没有执行新的发送或上传。"
          : result.digestVerified ? "附件包已交给保存，并核对当前 revision / SHA256；请在本地复核文件和 manifest。这次下载没有上传或修改源数据。"
            : "服务端已校验的本地附件包已交给保存，版本已复核；当前环境未进行客户端 SHA256 校验，请在本地核对 manifest。");
      } catch (reason) { setError(sharingFailure(reason)); }
      finally { setBusy(false); }
    },
  };
}
