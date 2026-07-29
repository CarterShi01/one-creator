import type { BotRun, BotRunEvent } from "../../../contract/bot-run.js";
import type { UiActionProposal } from "../../../contract/ui-action.js";

export function createBotRun(proposal: UiActionProposal, now = new Date().toISOString()): BotRun {
  const id = typeof crypto.randomUUID === "function"
    ? `bot-${crypto.randomUUID()}`
    : `bot-${now.replaceAll(/[^0-9]/g, "")}-${proposal.id}`;
  return { id, state: "awaiting_consent", proposal, steps: [] };
}

export function transitionBotRun(run: BotRun, event: BotRunEvent): BotRun {
  if (event.type === "consent") {
    if (run.state !== "awaiting_consent") return run;
    return {
      ...run,
      state: "running",
      steps: [...run.steps, { at: event.at, kind: "consent", summary: "用户授权本次只读页面动作" }],
    };
  }
  if (event.type === "cancel") {
    if (run.state !== "awaiting_consent" && run.state !== "running") return run;
    return {
      ...run,
      state: "canceled",
      steps: [...run.steps, { at: event.at, kind: "cancel", summary: "用户取消页面动作" }],
    };
  }
  if (run.state !== "running") return run;
  if (event.type === "effect-succeeded") {
    return {
      ...run,
      state: "succeeded",
      result: event.result,
      steps: [
        ...run.steps,
        { at: event.at, kind: "effect", summary: run.proposal.description },
        { at: event.at, kind: "observation", summary: event.result.observation },
      ],
    };
  }
  return {
    ...run,
    state: "failed",
    result: event.result,
    steps: [
      ...run.steps,
      { at: event.at, kind: "effect", summary: run.proposal.description },
      { at: event.at, kind: "observation", summary: event.result.observation },
    ],
  };
}
