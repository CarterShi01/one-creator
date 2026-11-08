import { QueryClient } from "@tanstack/react-query";

export { admissionApi, officialLoginUrl } from "./admission";
export { homeApi, type HomeSessionView } from "./home.api";
export { homeQueries } from "./home.queries";
export { queryKeys } from "./keys";

export const queryClient = new QueryClient({
  defaultOptions: { queries: { refetchOnWindowFocus: false } },
});
