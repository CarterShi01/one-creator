import type { MobileNextWorkPage } from "@oc/contract/mobile-next";
import { ocReader } from "./views/client";
import { mobileNextWork } from "./views/runtime";

export const mobileNextApi = {
  work: (signal?: AbortSignal): Promise<MobileNextWorkPage> => mobileNextWork(ocReader, signal),
};
