import {
  useMutation, notifyManager, type DefaultError, type MutateOptions, type MutationFunctionContext, type QueryClient,
  type UseMutateAsyncFunction, type UseMutateFunction, type UseMutationOptions, type UseMutationResult,
} from "@tanstack/react-query";
import { CockpitApiError } from "@frontend/frontend-core";
import { currentOperationId, recordDiagnostic, withOperation } from "../platform/diagnostics";
import { changedRequestError, requestEpoch } from "../platform/request-context";
import { connectionState, updateConnectionState } from "./connection-state";
import type { OptimisticPolicy, OptimisticSnapshot } from "./optimistic";

const optimisticSnapshots = new WeakMap<object, readonly OptimisticSnapshot[]>();

export interface OperationMutationContext extends MutationFunctionContext {
  readonly operationId: string | null;
  run<T>(action: () => T): T;
}

interface OperationVariables<T> { readonly value: T; readonly operationId: string | null; readonly epoch: number; }
type Callbacks<TData, TError, TVariables, TContext> = MutateOptions<TData, TError, TVariables, TContext | undefined>;

export type OperationMutationOptions<TData, TError, TVariables, TContext> =
  Omit<UseMutationOptions<TData, TError, TVariables, TContext | undefined>, "mutationFn" | "onMutate" | "onSuccess" | "onError" | "onSettled"> & {
    optimistic?: OptimisticPolicy<TVariables, TData>;
    mutationFn: (variables: TVariables, context: OperationMutationContext) => Promise<TData>;
    onMutate?: (variables: TVariables, context: OperationMutationContext) => TContext | Promise<TContext>;
    onSuccess?: (data: TData, variables: TVariables, result: TContext | undefined, context: OperationMutationContext) => unknown;
    onError?: (error: TError, variables: TVariables, result: TContext | undefined, context: OperationMutationContext) => unknown;
    onSettled?: (data: TData | undefined, error: TError | null, variables: TVariables, result: TContext | undefined, context: OperationMutationContext) => unknown;
  };

function operationContext(context: MutationFunctionContext, id: string | null): OperationMutationContext {
  const epoch = requestEpoch();
  return { ...context, operationId: id, run: (action) => {
    if (epoch !== requestEpoch()) throw changedRequestError();
    return withOperation(id, action);
  } };
}

function assertWritable(epoch: number): void {
  if (epoch !== requestEpoch()) throw changedRequestError();
  if (!connectionState().identityVerified) throw new Error("正在确认当前账号，操作尚未提交。请稍后重试。");
  if (!connectionState().compatible) throw new Error("服务端版本尚未确认或不兼容，操作没有提交。");
  if (connectionState().network === "offline" || (typeof navigator !== "undefined" && navigator.onLine === false)) {
    throw new Error("当前离线，操作没有提交。恢复连接后请重试。");
  }
}

function failureMessage(error: unknown): string {
  if (error instanceof CockpitApiError && error.details?.committed === true) {
    return "服务器确认更改已经发生，但本次请求的回执处理失败。请核对现有结果，不要另建资源或盲目重复提交。";
  }
  const status = error && typeof error === "object" && "status" in error ? error.status : null;
  if (status === 0) return "无法确认操作结果，请恢复连接后重新读取并检查，不要重复提交。";
  if (status === 401) return "无法确认这次操作的身份，请检查连接和登录。";
  if (status === 403) return "当前账号没有执行此操作的权限。";
  if (status === 404) return "内容已不存在或当前账号不可见，请重新读取。";
  if (status === 409) return "内容或连接已改变，请重新读取后检查结果，再决定是否重试。";
  if (status === 426) return "服务端版本暂不兼容，请更新客户端或检查连接。";
  if (typeof status === "number" && status >= 500) return "服务端暂时不可用，未能确认操作结果；恢复后请先检查。";
  if (error instanceof Error && /[\u3400-\u9fff]/.test(error.message)) return error.message.slice(0, 400);
  return "操作没有完成，请检查后重试。";
}

export function operationVariables<T>(value: T): OperationVariables<T> {
  return { value, operationId: currentOperationId(), epoch: requestEpoch() };
}

export function operationMutationOptions<TData, TError, TVariables, TContext>(
  options: OperationMutationOptions<TData, TError, TVariables, TContext>,
): UseMutationOptions<TData, TError, OperationVariables<TVariables>, TContext | undefined> {
  const { onMutate, optimistic, ...rest } = options;
  if (optimistic && onMutate) throw new TypeError("Use the shared optimistic policy instead of a separate onMutate patch");
  return {
    ...rest,
    ...(optimistic ? { scope: { id: optimistic.scope } } : {}),
    networkMode: "always",
    mutationFn: async (variables, context) => {
      const { value, operationId, epoch } = variables;
      assertWritable(epoch);
      if (optimistic) {
        await Promise.all(optimistic.updates.map((update) => context.client.cancelQueries(update.filters)));
        assertWritable(epoch);
        const snapshots: OptimisticSnapshot[] = [];
        optimisticSnapshots.set(variables, snapshots);
        for (const update of optimistic.updates) snapshots.push(...update.apply(context.client, value));
      }
      assertWritable(epoch);
      return withOperation(operationId, () => options.mutationFn(value, operationContext(context, operationId)));
    },
    onMutate: ({ value, operationId, epoch }, context) => {
      assertWritable(epoch);
      return withOperation(operationId, () => onMutate?.(value, operationContext(context, operationId)));
    },
    onSuccess: (data, variables, result, context) => {
      const { value, operationId, epoch } = variables;
      if (epoch !== requestEpoch()) throw changedRequestError();
      updateConnectionState({ actionError: null, actionNotice: null });
      return withOperation(operationId, () => {
        const owned = (optimisticSnapshots.get(variables) ?? []).filter((snapshot) => snapshot.current());
        notifyManager.batch(() => {
          for (const snapshot of [...owned].reverse()) snapshot.rollback();
          optimistic?.confirm?.(data, value, context.client, owned.map((snapshot) => snapshot.key));
        });
        return options.onSuccess?.(data, value, result, operationContext(context, operationId));
      });
    },
    onError: (error, variables, result, context) => {
      const { value, operationId, epoch } = variables;
      return withOperation(operationId, () => {
      recordDiagnostic("error", { event: "mutation-failed", error: error instanceof Error ? error.name : "Error" }, operationId);
      if (epoch !== requestEpoch()) return;
      updateConnectionState({ actionError: failureMessage(error), actionNotice: null });
      for (const snapshot of [...optimisticSnapshots.get(variables) ?? []].reverse()) snapshot.rollback();
      return options.onError?.(error, value, result, operationContext(context, operationId));
      });
    },
    onSettled: async (data, error, variables, result, context) => {
      const { value, operationId, epoch } = variables;
      optimisticSnapshots.delete(variables);
      if (epoch !== requestEpoch()) return;
      const settled = withOperation(operationId, () => options.onSettled?.(data, error, value, result, operationContext(context, operationId)));
      await Promise.all([
        settled,
        ...(optimistic?.updates ?? []).map((update) => withOperation(operationId, () =>
          context.client.invalidateQueries(update.filters, { cancelRefetch: false }))),
      ]);
    },
  };
}

export function useOperationMutation<TData = unknown, TError = DefaultError, TVariables = void, TContext = unknown>(
  options: OperationMutationOptions<TData, TError, TVariables, TContext>, client?: QueryClient,
): UseMutationResult<TData, TError, TVariables, TContext | undefined> {
  const result = useMutation(operationMutationOptions(options), client);
  const adapt = (callbacks?: Callbacks<TData, TError, TVariables, TContext>): Callbacks<TData, TError, OperationVariables<TVariables>, TContext> => ({
    onSuccess: (data, variables, context, invocation) => variables.epoch === requestEpoch()
      ? withOperation(variables.operationId, () => callbacks?.onSuccess?.(data, variables.value, context, operationContext(invocation, variables.operationId))) : undefined,
    onError: (error, variables, context, invocation) => variables.epoch === requestEpoch()
      ? withOperation(variables.operationId, () => callbacks?.onError?.(error, variables.value, context, operationContext(invocation, variables.operationId))) : undefined,
    onSettled: (data, error, variables, context, invocation) => variables.epoch === requestEpoch()
      ? withOperation(variables.operationId, () => callbacks?.onSettled?.(data, error, variables.value, context, operationContext(invocation, variables.operationId))) : undefined,
  });
  const mutate: UseMutateFunction<TData, TError, TVariables, TContext | undefined> =
    (...args) => { const [value, callbacks] = args; result.mutate(operationVariables(value as TVariables), adapt(callbacks)); };
  const mutateAsync: UseMutateAsyncFunction<TData, TError, TVariables, TContext | undefined> =
    (...args) => { const [value, callbacks] = args; return result.mutateAsync(operationVariables(value as TVariables), adapt(callbacks)); };
  return { ...result, variables: result.variables?.value, mutate, mutateAsync } as UseMutationResult<TData, TError, TVariables, TContext | undefined>;
}
