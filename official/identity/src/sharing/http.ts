import type { IncomingMessage, ServerResponse } from "node:http";
import { TextDecoder } from "node:util";
import { SHARING_LIMITS, type ShareRecord } from "../../contract/sharing.js";
import { shareViewPath } from "../../contract/share-links.js";
import { homeMutationRejection } from "../home/http.js";
import { HOME_SESSION_COOKIE } from "../home/session.js";
import type { HomeService } from "../home/service.js";
import { cookieFrom } from "../session.js";
import {
  hasSharingSignature, type SharingInstanceAuthenticator, type SharingPrincipal,
} from "./auth.js";
import { SharingError } from "./errors.js";
import type { SharingService } from "./service.js";

const ROUTES: Readonly<Record<string, { readonly method: string; readonly query: readonly string[] }>> = {
  "/api/sharing/status": { method: "GET", query: [] },
  "/api/sharing/send": { method: "POST", query: [] },
  "/api/sharing/mailbox": { method: "GET", query: ["folder", "cursor", "limit"] },
  "/api/sharing/item": { method: "GET", query: ["share_id"] },
  "/api/sharing/package": { method: "GET", query: ["share_id"] },
  "/api/sharing/preview": { method: "GET", query: ["share_id", "path"] },
  "/api/sharing/send-status": { method: "GET", query: ["intent_id"] },
  "/api/sharing/revoke": { method: "POST", query: [] },
};

function respond(
  res: ServerResponse,
  status: number,
  body: unknown,
  headers: Readonly<Record<string, string>> = {},
): void {
  res.writeHead(status, {
    "content-type": "application/json; charset=utf-8",
    "cache-control": "no-store",
    "x-content-type-options": "nosniff",
    ...headers,
  });
  res.end(JSON.stringify(body));
}

async function readRawBody(req: IncomingMessage): Promise<Buffer> {
  const declared = req.headers["content-length"];
  if (declared !== undefined && Number(declared) > SHARING_LIMITS.json_max_bytes) {
    req.resume();
    throw new SharingError(413, "sharing_json_too_large", "Sharing JSON exceeds 12 MiB.");
  }
  const chunks: Buffer[] = [];
  let size = 0;
  for await (const chunk of req.iterator({ destroyOnReturn: false })) {
    const bytes = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk as string);
    size += bytes.length;
    if (size > SHARING_LIMITS.json_max_bytes) {
      req.resume();
      throw new SharingError(413, "sharing_json_too_large", "Sharing JSON exceeds 12 MiB.");
    }
    chunks.push(bytes);
  }
  return Buffer.concat(chunks, size);
}

function jsonBody(bytes: Buffer): unknown {
  try { return JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes)) as unknown; }
  catch { throw new SharingError(400, "invalid_json", "Sharing body must be valid UTF-8 JSON."); }
}

function requireJson(req: IncomingMessage): void {
  const contentType = req.headers["content-type"];
  if (typeof contentType !== "string"
      || contentType.split(";", 1)[0]?.trim().toLowerCase() !== "application/json") {
    throw new SharingError(415, "json_required", "Sharing changes require application/json.");
  }
}

function requireSameOriginMutation(req: IncomingMessage, publicOrigin: string | null): void {
  const rejection = homeMutationRejection(req.headers);
  if (rejection) throw new SharingError(rejection.status, rejection.error, rejection.detail);
  const origin = req.headers.origin;
  if (!publicOrigin || typeof origin !== "string" || origin !== publicOrigin) {
    throw new SharingError(403, "same_origin_required", "Cookie-authenticated sharing changes require the official Origin.");
  }
}

export class SharingHttp {
  constructor(
    private readonly home: HomeService | null,
    private readonly service: SharingService | null,
    private readonly instances: SharingInstanceAuthenticator | null,
    private readonly publicOrigin: string | null,
  ) {}

  private item(item: ShareRecord): ShareRecord {
    if (!this.publicOrigin) throw new SharingError(503, "sharing_disabled", "Official sharing origin is not configured.");
    return { ...item, share_url: `${new URL(this.publicOrigin).origin}${shareViewPath(item.id)}` };
  }

  async handle(req: IncomingMessage, res: ServerResponse, url: URL): Promise<boolean> {
    if (!url.pathname.startsWith("/api/sharing/")) return false;
    const route = ROUTES[url.pathname];
    if (!route) {
      respond(res, 404, { error: "not_found" });
      return true;
    }
    if (!this.service || !this.home || !this.instances || !this.publicOrigin) {
      respond(res, 503, {
        enabled: false, account: null, instance_id: null, limits: SHARING_LIMITS,
        error: "sharing_disabled",
      });
      return true;
    }
    if (req.method !== route.method) {
      respond(res, 405, { error: "method_not_allowed" }, { allow: route.method });
      return true;
    }
    try {
      for (const [name] of url.searchParams) {
        if (!route.query.includes(name) || url.searchParams.getAll(name).length !== 1) {
          throw new SharingError(400, "invalid_sharing_query", "Unknown or repeated sharing query parameter.");
        }
      }
      const rawBody = await readRawBody(req);
      if (req.method === "GET" && rawBody.length !== 0) {
        throw new SharingError(400, "sharing_get_body_forbidden", "Sharing GET requests must have an empty body.");
      }
      if (req.headers.authorization !== undefined) {
        throw new SharingError(401, "sharing_credential_not_supported", "Bearer and Agent tokens are not sharing credentials.");
      }
      let principal: SharingPrincipal;
      if (hasSharingSignature(req.headers)) {
        principal = this.instances.authenticate(req.headers, req.method!, `${url.pathname}${url.search}`, rawBody);
      } else {
        const account = this.home.authenticate(cookieFrom(req.headers.cookie, HOME_SESSION_COOKIE));
        if (!account) {
          respond(res, 401, {
            error: "sharing_authentication_required",
            ...(url.pathname === "/api/sharing/status"
              ? { enabled: true, account: null, instance_id: null, limits: SHARING_LIMITS } : {}),
          });
          return true;
        }
        principal = { account, instanceId: null };
        if (req.method === "POST") requireSameOriginMutation(req, this.publicOrigin);
      }
      if (req.method === "POST") requireJson(req);
      switch (url.pathname) {
        case "/api/sharing/status":
          respond(res, 200, this.service.status(principal));
          break;
        case "/api/sharing/send": {
          const result = this.service.send(principal, jsonBody(rawBody));
          respond(res, result.replayed ? 200 : 201, { ...result, item: this.item(result.item) });
          break;
        }
        case "/api/sharing/mailbox": {
          const mailbox = this.service.mailbox(
            principal, url.searchParams.get("folder"), url.searchParams.get("cursor"), url.searchParams.get("limit"),
          );
          respond(res, 200, { ...mailbox, items: mailbox.items.map((item) => this.item(item)) });
          break;
        }
        case "/api/sharing/item":
          respond(res, 200, { item: this.item(this.service.item(principal, url.searchParams.get("share_id")).item) });
          break;
        case "/api/sharing/preview": {
          const result = await this.service.preview(principal, url.searchParams.get("share_id"), url.searchParams.get("path"));
          respond(res, 200, { ...result, account_id: principal.account.id, item: this.item(result.item) });
          break;
        }
        case "/api/sharing/package":
          respond(res, 200, this.service.package(principal, url.searchParams.get("share_id")));
          break;
        case "/api/sharing/send-status": {
          const result = this.service.sendStatus(principal, url.searchParams.get("intent_id"));
          respond(res, 200, result.state === "accepted" ? { ...result, item: this.item(result.item) } : result);
          break;
        }
        case "/api/sharing/revoke":
          respond(res, 200, { item: this.item(this.service.revoke(principal, jsonBody(rawBody)).item) });
          break;
      }
    } catch (error) {
      if (!(error instanceof SharingError)) throw error;
      respond(res, error.status, { error: error.code, detail: error.message });
    }
    return true;
  }
}
