import type { CockpitOverview } from "@oc/contract/experience";
import { currentPrincipal, operationReader } from "./views/client";
import { overviewPage } from "./views/space";

export const todayApi = {
  overview: async (signal?: AbortSignal): Promise<CockpitOverview> => overviewPage(operationReader(), await currentPrincipal(signal)),
};
