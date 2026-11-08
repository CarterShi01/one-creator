import type { CockpitOverview } from "@oc/contract/experience";
import { currentPrincipal, ocReader } from "./views/client";
import { overviewPage } from "./views/space";

export const todayApi = {
  overview: async (signal?: AbortSignal): Promise<CockpitOverview> => overviewPage(ocReader, await currentPrincipal(signal)),
};
