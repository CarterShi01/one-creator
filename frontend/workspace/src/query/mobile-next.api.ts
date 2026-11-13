import type { MobileNextWorkPage } from "@oc/contract/mobile-next";
import { operationReader } from "./views/client";
import { mobileNextWork } from "./views/mobile-next";

export const mobileNextApi = {
  work: (signal?: AbortSignal): Promise<MobileNextWorkPage> => mobileNextWork(operationReader(), signal),
};
