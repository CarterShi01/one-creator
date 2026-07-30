import type { CockpitSnapshot } from "../../../contract/cockpit.js";
import type { BotRunView } from "../../../contract/bot-run.js";
import type {
  BotToolCall,
  ToolDescriptor,
} from "../../../contract/bot-tool.js";
import type { SemanticBundle } from "../../../contract/semantic.js";
import type { LlmUsage } from "../../../contract/semantic.js";
import type { Principal } from "../principal.js";
import type { ProviderMessage } from "./provider.js";

export interface StoredBotRun {
  view: BotRunView;
  owner: string;
  principal: Principal;
  snapshotGeneratedAt: string;
  snapshot?: CockpitSnapshot;
  semantic?: SemanticBundle;
  tools?: readonly ToolDescriptor[];
  messages?: ProviderMessage[];
  pendingTool?: ToolDescriptor;
  pendingCall?: BotToolCall;
  modelSteps: number;
  usage: LlmUsage;
  providerCalls: number;
  estimatedCalls: number;
  evidenceRefs: string[];
}

const PENDING_TTL_MS = 5 * 60_000;
const RUNNING_TTL_MS = 30 * 60_000;
const TERMINAL_TTL_MS = 24 * 60 * 60_000;
const MAX_RUNS = 1024;

function terminal(state: BotRunView["state"]): boolean {
  return state === "succeeded" || state === "failed" || state === "canceled";
}

function ttl(state: BotRunView["state"]): number {
  if (terminal(state)) return TERMINAL_TTL_MS;
  return state === "running" ? RUNNING_TTL_MS : PENDING_TTL_MS;
}

export class BotRunStore {
  private readonly runs = new Map<string, StoredBotRun>();
  private readonly listeners = new Map<
    string,
    Set<(view: BotRunView) => void>
  >();

  save(run: StoredBotRun, now = Date.now()): BotRunView {
    this.sweep(now);
    if (!this.runs.has(run.view.id) && this.runs.size >= MAX_RUNS) {
      throw new Error(`BotRun Store 已达上限 ${MAX_RUNS}`);
    }
    run.view.updated_at = new Date(now).toISOString();
    run.view.expires_at = new Date(now + ttl(run.view.state)).toISOString();
    this.runs.set(run.view.id, run);
    for (const listener of this.listeners.get(run.view.id) ?? [])
      listener(run.view);
    return run.view;
  }

  get(id: string, owner: string, now = Date.now()): StoredBotRun | null {
    this.sweep(now);
    const run = this.runs.get(id);
    return run?.owner === owner ? run : null;
  }

  subscribe(
    id: string,
    owner: string,
    listener: (view: BotRunView) => void,
  ): (() => void) | null {
    const run = this.get(id, owner);
    if (!run) return null;
    const listeners =
      this.listeners.get(id) ?? new Set<(view: BotRunView) => void>();
    listeners.add(listener);
    this.listeners.set(id, listeners);
    return () => {
      listeners.delete(listener);
      if (listeners.size === 0) this.listeners.delete(id);
    };
  }

  delete(id: string, owner: string): boolean {
    const run = this.runs.get(id);
    if (!run || run.owner !== owner) return false;
    this.runs.delete(id);
    this.listeners.delete(id);
    return true;
  }

  compact(id: string, owner: string): boolean {
    const run = this.runs.get(id);
    if (!run || run.owner !== owner || !terminal(run.view.state)) return false;
    run.snapshot = undefined;
    run.semantic = undefined;
    run.tools = undefined;
    run.messages = undefined;
    run.pendingCall = undefined;
    run.pendingTool = undefined;
    return true;
  }

  sweep(now = Date.now()): number {
    let removed = 0;
    for (const [id, run] of this.runs) {
      if (Date.parse(run.view.expires_at) <= now) {
        this.runs.delete(id);
        this.listeners.delete(id);
        removed += 1;
      }
    }
    return removed;
  }
}
