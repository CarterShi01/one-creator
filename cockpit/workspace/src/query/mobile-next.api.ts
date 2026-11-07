import type { MobileNextWorkPage } from "@oc/contract/mobile-next";
import { apiClient } from "./api-client";

export const mobileNextApi = {
  work: (signal?: AbortSignal) => apiClient.get<MobileNextWorkPage>("/mobile-next/work-items", signal),
};
