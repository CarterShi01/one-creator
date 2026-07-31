import { randomUUID } from "node:crypto";
import type { CockpitSnapshot } from "../../../contract/cockpit.js";
import type {
  BotToolCall,
  BotToolResult,
  ToolDescriptor,
} from "../../../contract/bot-tool.js";
import type {
  AuditStatus,
  RecordAppendRequest,
} from "../../../contract/receipt.js";
import { CONSULT_TIMEOUT_MS } from "../../../contract/consult.js";
import type { Principal } from "../principal.js";
import { accept as acceptConsult } from "../consult.js";
import { accept as acceptIntent } from "../intents.js";
import { intentToolCall } from "../intent-tool.js";
import {
  acceptWorkItemCreate,
  workItemResult,
  workItemToolCall,
} from "../work-items.js";
import { intentRecord } from "../records.js";
import { acceptBoardAction, boardActionToolCall, boardCardVisible } from "../board.js";
import { BOARD_ACTIONS, type BoardAction } from "../../../contract/board.js";

const INFRA_REF =
  /^(?:infra:\/\/|infra:)?([a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?)$/;

function infraSlug(raw: unknown): string | undefined {
  return typeof raw === "string" ? INFRA_REF.exec(raw)?.[1] : undefined;
}

export interface BotRouterPorts {
  callBrain: (
    tool: string,
    args: Record<string, unknown>,
    timeoutMs?: number,
  ) => Promise<unknown>;
  appendAudit?: (record: RecordAppendRequest) => Promise<AuditStatus>;
  onMutation?: () => void;
}

export interface BotRouterContext {
  principal: Principal;
  snapshot: CockpitSnapshot;
}

function failed(
  call: BotToolCall,
  error: string,
  detail?: string,
  content?: unknown,
): BotToolResult {
  return {
    call_id: call.call_id,
    state: "failed",
    error,
    ...(detail ? { detail } : {}),
    ...(content === undefined ? {} : { content }),
  };
}

function boardAction(id: string): id is BoardAction {
  return (BOARD_ACTIONS as readonly string[]).includes(id);
}

function boardTarget(args: { board?: unknown; task_id?: unknown }): { board: string; taskId: string } | null {
  const board = typeof args.board === "string" ? args.board : "";
  const taskId = typeof args.task_id === "string" ? args.task_id : "";
  return /^[A-Za-z0-9._~-]{1,128}$/.test(board) && /^[A-Za-z0-9._~-]{1,128}$/.test(taskId)
    ? { board, taskId }
    : null;
}

function brainError(raw: unknown): string | null {
  if (raw == null || typeof raw !== "object" || Array.isArray(raw)) return null;
  const value = raw as Record<string, unknown>;
  if (value.ok === false || value.error)
    return JSON.stringify(value.error ?? value).slice(0, 500);
  return null;
}

function returnedContextRefs(raw: unknown): string[] {
  if (raw == null || typeof raw !== "object" || Array.isArray(raw)) return [];
  const items = (raw as { items?: unknown }).items;
  if (!Array.isArray(items)) return [];
  return items.flatMap((item) => {
    if (item == null || typeof item !== "object" || Array.isArray(item))
      return [];
    const value = item as { ref?: unknown; error?: unknown };
    return typeof value.ref === "string" && value.error == null
      ? [value.ref]
      : [];
  });
}

export async function executeBotTool(
  tool: ToolDescriptor,
  call: BotToolCall,
  context: BotRouterContext,
  ports: BotRouterPorts,
): Promise<BotToolResult> {
  if (call.id !== tool.id) return failed(call, "tool_not_in_manifest");

  try {
    if (tool.id === "context.read") {
      const args = {
        ...call.arguments,
        audience: context.principal.kind,
        allowed_project_refs:
          context.principal.kind === "partner"
            ? context.principal.projects.map(
                (project) => `project://${project}`,
              )
            : null,
        byte_budget: call.arguments.byte_budget ?? 12_000,
      };
      const content = await ports.callBrain("context_read", args, 15_000);
      const error = brainError(content);
      return error
        ? failed(call, "brain_rejected", error)
        : {
            call_id: call.call_id,
            state: "succeeded",
            content,
            refs: returnedContextRefs(content),
          };
    }

    if (tool.id === "profile.ask" || tool.id === "infra.manage") {
      const requestedInfra = infraSlug(call.arguments.infra_ref);
      const request =
        tool.id === "infra.manage"
          ? {
              profile: "infra-manager",
              task: "manage",
              scope: requestedInfra ? { infra: requestedInfra } : undefined,
              verbatim: call.arguments.verbatim,
            }
          : call.arguments;
      const checked = acceptConsult(request);
      if (!checked.ok) return failed(call, checked.code, checked.reason);
      const content = await ports.callBrain(
        "profile_ask",
        checked.req as unknown as Record<string, unknown>,
        CONSULT_TIMEOUT_MS[checked.req.task],
      );
      const error = brainError(content);
      if (error) return failed(call, "brain_rejected", error);
      if (tool.id === "infra.manage") {
        ports.onMutation?.();
        const infraRef = requestedInfra ?? "unknown";
        const audit = await ports.appendAudit?.({
          receipt_id: `bot:${call.call_id}`,
          type: "change",
          timestamp: new Date().toISOString(),
          actor: "infra-manager",
          target_refs: [`infra://${infraRef}`],
          outcome: "applied",
          evidence_refs: [],
        });
        return {
          call_id: call.call_id,
          state: "succeeded",
          content,
          receipt: {
            type: "change",
            target: `infra://${infraRef}`,
            state: "applied",
            audit,
          },
        };
      }
      return { call_id: call.call_id, state: "succeeded", content };
    }

    if (tool.id === "declaration.upsert") {
      const checked = acceptIntent(call.arguments);
      if (!checked.ok)
        return failed(call, "invalid_declaration", checked.reason);
      const request = intentToolCall(checked.intent);
      const content = await ports.callBrain(request.tool, request.args);
      const error = brainError(content);
      if (error) return failed(call, "brain_rejected", error);
      ports.onMutation?.();
      const target = `${checked.intent.target}://${checked.intent.slug ?? "unknown"}`;
      const audit = await ports.appendAudit?.(
        intentRecord(checked.intent, [{ href: target }]),
      );
      return {
        call_id: call.call_id,
        state: "succeeded",
        content: { target, result: content },
        refs: [target],
        receipt: {
          type: "change",
          id: checked.intent.id,
          target,
          state: "applied",
          audit,
        },
      };
    }

    if (tool.id === "workitem.create") {
      const draft = { ...call.arguments, request_id: randomUUID() };
      const checked = acceptWorkItemCreate(context.snapshot, draft);
      if (!checked.ok) return failed(call, "invalid_work_item", checked.reason);
      const request = workItemToolCall(checked.value);
      const raw = await ports.callBrain(request.tool, request.args);
      const parsed = workItemResult(raw);
      if (!parsed.ok) return failed(call, "brain_rejected", parsed.reason);
      ports.onMutation?.();
      const project = checked.value.project_ref.slice("project://".length);
      const ref = `workitem://${project}/${parsed.value.id}`;
      const audit = await ports.appendAudit?.({
        receipt_id: `workitem:${parsed.value.id}:created`,
        type: "change",
        timestamp: new Date().toISOString(),
        actor: "cockpit",
        target_refs: [ref],
        outcome: "staged",
        evidence_refs: [checked.value.project_ref],
      });
      return {
        call_id: call.call_id,
        state: "succeeded",
        content: parsed.value,
        refs: [ref],
        receipt: {
          type: "change",
          id: parsed.value.id,
          state: parsed.value.business_status,
          audit,
        },
      };
    }

    if (boardAction(tool.id)) {
      if (context.principal.kind !== "founder") return failed(call, "not_allowed");
      const checked = acceptBoardAction({ ...call.arguments, action: tool.id });
      if (!checked.ok) return failed(call, "invalid_board_action", checked.reason);
      const target = boardTarget(checked.value);
      if (!target || !boardCardVisible(context.snapshot, target.board, target.taskId)) {
        return failed(call, "card_not_in_scoped_snapshot");
      }
      // Exactly one upstream call. In particular, stale run-id rejections are never retried.
      const upstream = boardActionToolCall(checked.value, context.principal.id);
      const raw = await ports.callBrain(upstream.tool, upstream.args);
      const response = raw != null && typeof raw === "object" && !Array.isArray(raw)
        ? raw as Record<string, unknown>
        : null;
      if (response?.stale === true) {
        ports.onMutation?.();
        return failed(call, "stale_run", "这张卡已被推进，请刷新后重新决定。", raw);
      }
      const error = brainError(raw);
      if (error) return failed(call, "brain_rejected", error, raw);
      ports.onMutation?.();
      const ref = `kanban://${target.board}/${target.taskId}`;
      const audit = await ports.appendAudit?.({
        receipt_id: `board:${call.call_id}`,
        type: "change",
        timestamp: new Date().toISOString(),
        actor: "cockpit",
        target_refs: [ref],
        outcome: "applied",
        evidence_refs: [ref],
      });
      return {
        call_id: call.call_id,
        state: "succeeded",
        content: raw,
        refs: [ref],
        receipt: { type: "change", target: ref, state: "applied", audit },
      };
    }

    return failed(call, "executor_not_implemented", tool.id);
  } catch (error) {
    return failed(
      call,
      "tool_execution_failed",
      error instanceof Error ? error.message : String(error),
    );
  }
}
