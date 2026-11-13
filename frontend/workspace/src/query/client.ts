import { QueryClient } from "@tanstack/react-query";
import { createOperationQueryCache } from "./operation-context";

export const queryClient = new QueryClient({
  queryCache: createOperationQueryCache(),
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      retry: (failureCount, error) => {
        if (typeof error === "object" && error && "status" in error && (error.status === 401 || error.status === 403 || error.status === 409)) return false;
        return failureCount < 2;
      },
    },
    mutations: {
      retry: false,
    },
  },
});

export function invalidateAfterReceipt(keys: readonly (readonly unknown[])[]): Promise<void[]> {
  return Promise.all(keys.map((queryKey) => queryClient.invalidateQueries({ queryKey })));
}
