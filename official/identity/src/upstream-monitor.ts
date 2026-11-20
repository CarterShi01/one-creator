/**
 * Low-frequency reachability check of the identity provider.
 *
 * "This process is alive" does not mean "a person can sign in": the code
 * exchange needs an outbound connection to the provider. The monitor makes a
 * credential-free request to the provider's origin and records only whether
 * an HTTP answer came back and how long it took. Any HTTP status counts as
 * reachable; nothing about an Account is sent or learned.
 */

import { stageEvent, statusClassOf, type AuthStageSink, type UpstreamStatusClass } from "./auth-log.js";

export interface UpstreamHealth {
  readonly state: "unknown" | "reachable" | "unreachable";
  readonly checked_at: string | null;
  readonly latency_ms: number | null;
  readonly consecutive_failures: number;
}

export class UpstreamMonitor {
  private current: UpstreamHealth = { state: "unknown", checked_at: null, latency_ms: null, consecutive_failures: 0 };
  private timer: ReturnType<typeof setInterval> | null = null;
  private readonly target: string;

  constructor(
    endpoint: string,
    private readonly log: AuthStageSink,
    private readonly fetcher: typeof fetch = fetch,
    private readonly clock: () => number = Date.now,
    private readonly timeoutMs = 10_000,
  ) {
    this.target = new URL(endpoint).origin;
  }

  get health(): UpstreamHealth { return this.current; }

  async check(): Promise<UpstreamHealth> {
    const started = this.clock();
    let reachable = false;
    let statusClass: UpstreamStatusClass = "network";
    try {
      const response = await this.fetcher(this.target, {
        method: "HEAD", redirect: "manual", signal: AbortSignal.timeout(this.timeoutMs),
      });
      await response.body?.cancel().catch(() => undefined);
      reachable = true;
      statusClass = statusClassOf(response.status);
    } catch (error) {
      statusClass = error instanceof Error && error.name === "TimeoutError" ? "timeout" : "network";
    }
    const finished = this.clock();
    const previous = this.current.state;
    this.current = {
      state: reachable ? "reachable" : "unreachable",
      checked_at: new Date(finished).toISOString(),
      latency_ms: reachable ? Math.max(0, Math.round(finished - started)) : null,
      consecutive_failures: reachable ? 0 : this.current.consecutive_failures + 1,
    };
    // Steady state is quiet: only a change (or a continuing outage) is logged.
    if (previous !== this.current.state || !reachable) {
      this.log(stageEvent({
        event: "identity_upstream", stage: "probe", result: reachable ? "ok" : "failed",
        publicErrorCode: reachable ? null : "identity_upstream_unreachable",
        upstreamStatusClass: statusClass,
        durationMs: finished - started, now: finished,
      }));
    }
    return this.current;
  }

  start(intervalMs: number): void {
    if (this.timer || intervalMs <= 0) return;
    void this.check();
    this.timer = setInterval(() => { void this.check(); }, intervalMs);
    this.timer.unref();
  }

  stop(): void {
    if (this.timer) clearInterval(this.timer);
    this.timer = null;
  }
}
