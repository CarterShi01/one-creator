import { useEffect } from "react";
import { usageApi } from "@/query";

/**
 * Tell the usage ledger that a person opened this object (Contexture ADR 026).
 * Once per object a page opens; the server merges repeats within ten minutes,
 * so a re-render or a quick back-and-forth does not inflate anything.
 */
export function useReportView(subject: string | null | undefined): void {
  useEffect(() => {
    if (subject) void usageApi.reportView([subject]);
  }, [subject]);
}
