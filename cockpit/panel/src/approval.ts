import { EXPLICIT_CONFIRMATION_TOOLS } from "../../contract/mutation-approvals.gen.js";

export interface ApprovalArgs {
  approval_ref: string;
  approval_choice: "once";
  approval_source: string;
  /** One-use digest binding returned by approval_binding_prepare. */
  approval_binding?: string;
}

export interface ToolCall {
  tool: string;
  args: Record<string, unknown>;
}

const EXPLICIT_CONFIRMATION_TOOL_SET = new Set<string>(EXPLICIT_CONFIRMATION_TOOLS);

export function approvalArgs(approvalRef: string, approvalSource: string): ApprovalArgs {
  return {
    approval_ref: approvalRef.slice(0, 128),
    approval_choice: "once",
    approval_source: approvalSource.slice(0, 64),
  };
}

export function withApproval<T extends ToolCall>(call: T, approval?: ApprovalArgs): T {
  if (!approval || !EXPLICIT_CONFIRMATION_TOOL_SET.has(call.tool)) return call;
  return {
    ...call,
    args: { ...call.args, ...approval },
  };
}
