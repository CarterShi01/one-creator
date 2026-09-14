import { CockpitApiError, apiErrorKind } from "@cockpit/frontend-core";
import { apiClient } from "./api-client";

export interface SpeechCapabilities {
  readonly ok: true;
  readonly configured: boolean;
  readonly provider: string;
  readonly transcription_model: string;
  readonly tts_model: string;
  readonly default_voice: string;
  readonly max_audio_bytes: number;
  readonly max_text_chars: number;
  readonly media_types: readonly string[];
}

export interface TranscriptResult {
  readonly ok: true;
  readonly text: string;
  readonly language: "auto" | "zh" | "en";
}

const base = () => import.meta.env.VITE_API_BASE ?? "/api";

async function checked(path: string, init: RequestInit): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`${base()}${path}`, { credentials: "same-origin", ...init });
  } catch (error) {
    throw new CockpitApiError(0, "network", error instanceof Error ? error.message : "语音服务连接失败", true);
  }
  if (!response.ok) {
    const failure = await response.clone().json().catch(() => null) as { detail?: unknown } | null;
    const detail = typeof failure?.detail === "string" ? failure.detail : `语音服务返回 HTTP ${response.status}`;
    throw new CockpitApiError(response.status, apiErrorKind(response.status), detail, response.status === 429 || response.status >= 500);
  }
  return response;
}

export const speechApi = {
  capabilities: (signal?: AbortSignal) => apiClient.get<SpeechCapabilities>("/speech/capabilities", signal),
  transcribe: async (audio: Blob, language: "auto" | "zh" | "en", signal?: AbortSignal): Promise<TranscriptResult> => {
    const response = await checked(`/speech/transcriptions?language=${encodeURIComponent(language)}`, {
      method: "POST", headers: { accept: "application/json", "content-type": audio.type || "audio/mp4" },
      body: audio, ...(signal ? { signal } : {}),
    });
    return response.json() as Promise<TranscriptResult>;
  },
  synthesize: async (text: string, language: "auto" | "zh" | "en", signal?: AbortSignal): Promise<Blob> => {
    const response = await checked("/speech/synthesis", {
      method: "POST", headers: { accept: "audio/aac", "content-type": "application/json" },
      body: JSON.stringify({ text, language }), ...(signal ? { signal } : {}),
    });
    return response.blob();
  },
};
