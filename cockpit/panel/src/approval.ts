export interface ApprovalArgs {
  approval_ref: string;
  approval_choice: "once";
  approval_source: string;
}

export interface ToolCall {
  tool: string;
  args: Record<string, unknown>;
}

const EXPLICIT_CONFIRMATION_TOOLS = new Set([
  "project_upsert",
  "team_upsert",
  "goal_upsert",
  "area_upsert",
  "workitem_create",
  "workitem_update",
  "workitem_accept",
  "workitem_cancel",
  "workitem_abandon",
]);

export function approvalArgs(approvalRef: string, approvalSource: string): ApprovalArgs {
  return {
    approval_ref: approvalRef.slice(0, 128),
    approval_choice: "once",
    approval_source: approvalSource.slice(0, 64),
  };
}

export function withApproval<T extends ToolCall>(call: T, approval?: ApprovalArgs): T {
  if (!approval || !EXPLICIT_CONFIRMATION_TOOLS.has(call.tool)) return call;
  return {
    ...call,
    args: { ...call.args, ...approval },
  };
}
