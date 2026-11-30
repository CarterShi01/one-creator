import type {
  CreateShareDraft, DraftFile, DraftRecord, EditDraftFile, ExpertCatalog, ImportCommitResponse, ImportPreview, MailboxFolder,
  SendShareDraft, ShareMailbox, ShareRecord, SharingStatus, UpdateShareDraft,
} from "@oc/contract/sharing";
import { apiClient, type ApiClient } from "./api-client";

type SharingClient = Pick<ApiClient, "get" | "request" | "bytes">;
const root = "/v1/account/sharing";

export function createSharingApi(client: SharingClient) {
  const post = <T>(path: string, body: unknown) => client.request<T>(`${root}${path}`, {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body),
  });
  return {
    status: (signal?: AbortSignal) => client.get<SharingStatus>(`${root}/status`, signal),
    drafts: (signal?: AbortSignal) => client.get<{ readonly drafts: readonly DraftRecord[] }>(`${root}/drafts`, signal),
    draft: (id: string, signal?: AbortSignal) =>
      client.get<{ readonly draft: DraftRecord }>(`${root}/draft?id=${encodeURIComponent(id)}`, signal),
    draftFile: (id: string, path: string, signal?: AbortSignal) =>
      client.get<DraftFile>(`${root}/draft-file?${new URLSearchParams({ id, path })}`, signal),
    draftPackage: (id: string, signal?: AbortSignal) =>
      client.bytes(`${root}/draft-package?id=${encodeURIComponent(id)}`, signal),
    createDraft: (request: CreateShareDraft) => post<{ readonly draft: DraftRecord }>("/drafts/create", request),
    updateDraft: (request: UpdateShareDraft) => post<{ readonly draft: DraftRecord }>("/drafts/update", request),
    editDraftFile: (request: EditDraftFile) => post<{ readonly draft: DraftRecord }>("/drafts/file", request),
    deleteDraft: (id: string, revision: number) =>
      post<{ readonly deleted: true }>("/drafts/delete", { draft_id: id, expected_revision: revision }),
    sendDraft: (request: SendShareDraft) =>
      post<{ readonly draft: DraftRecord; readonly item?: ShareRecord; readonly replayed?: boolean }>("/drafts/send", request),
    mailbox: (folder: MailboxFolder, cursor = "", signal?: AbortSignal) => {
      const query = new URLSearchParams({ folder, ...(cursor ? { cursor } : {}) });
      return client.get<ShareMailbox>(`${root}/mailbox?${query}`, signal);
    },
    item: (id: string, signal?: AbortSignal) =>
      client.get<{ readonly item: ShareRecord }>(`${root}/item?share_id=${encodeURIComponent(id)}`, signal),
    revoke: (id: string) => post<{ readonly item: ShareRecord }>("/revoke", { share_id: id }),
    previewImport: (id: string, targetSlug?: string) =>
      post<{ readonly preview: ImportPreview }>("/import/preview", {
        share_id: id, ...(targetSlug ? { target_slug: targetSlug } : {}),
      }),
    importPreview: (id: string, signal?: AbortSignal) =>
      client.get<{ readonly preview: ImportPreview }>(`${root}/import/preview?id=${encodeURIComponent(id)}`, signal),
    commitImport: (preview: Pick<ImportPreview, "id" | "digest">) =>
      post<ImportCommitResponse>("/import/commit", { preview_id: preview.id, expected_digest: preview.digest }),
    catalog: (query = "", harness = "", signal?: AbortSignal) =>
      client.get<ExpertCatalog>(`${root}/catalog?${new URLSearchParams({ query, harness })}`, signal),
    previewCatalog: (entryId: string) => post<{ readonly preview: ImportPreview }>("/catalog/preview", { entry_id: entryId }),
    sourceVersion: async (ref: string, signal?: AbortSignal): Promise<string | null> => {
      if (ref.startsWith("project://")) {
        const slug = ref.slice("project://".length);
        const value = await client.get<{ readonly projects: readonly { readonly slug: string; readonly revision: number }[] }>("/v1/projects", signal);
        const project = value.projects.find((item) => item.slug === slug);
        if (!project) throw new Error("来源项目已移除或当前账号不可见。");
        return String(project.revision);
      }
      if (ref.startsWith("team/")) {
        const name = ref.slice("team/".length);
        const value = await client.get<{ readonly roles: readonly { readonly name: string; readonly graph_version?: { readonly revision: string } }[] }>("/v1/team/roster", signal);
        const member = value.roles.find((item) => item.name === name);
        if (!member) throw new Error("来源成员已移除或尚未接纳。");
        return member.graph_version?.revision ?? null;
      }
      throw new Error("无法识别的分享来源，不能推断当前版本。");
    },
  };
}

export const sharingApi = createSharingApi(apiClient);
