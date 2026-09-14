import { useCallback, useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { speechApi } from "@/query";

export type SpeechLanguage = "auto" | "zh" | "en";
export type RecordingState = "idle" | "requesting" | "recording" | "transcribing";
export type PlaybackState = "idle" | "generating" | "ready" | "playing" | "paused";

function preferredMediaType(): string {
  const choices = ["audio/mp4", "audio/webm;codecs=opus", "audio/webm", "audio/aac"];
  return choices.find((value) => MediaRecorder.isTypeSupported(value)) ?? "";
}

export function useSpeechControls(onTranscript: (text: string) => void, onError: (message: string) => void, enabled = true) {
  const capabilities = useQuery({ queryKey: ["speech", "capabilities"], queryFn: ({ signal }) => speechApi.capabilities(signal), staleTime: 60_000, retry: false, enabled });
  const supported = enabled && typeof navigator !== "undefined" && Boolean(navigator.mediaDevices?.getUserMedia)
    && typeof MediaRecorder !== "undefined";
  const configured = capabilities.data?.configured === true;
  const available = supported && configured;
  const [language, setLanguage] = useState<SpeechLanguage>("auto");
  const [recording, setRecording] = useState<RecordingState>("idle");
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const [playback, setPlayback] = useState<{ id: string; state: PlaybackState }>({ id: "", state: "idle" });
  const recorder = useRef<MediaRecorder | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const chunks = useRef<Blob[]>([]);
  const chunkBytes = useRef(0);
  const tooLarge = useRef(false);
  const cancelled = useRef(false);
  const tick = useRef<number | null>(null);
  const transcriptController = useRef<AbortController | null>(null);
  const audioController = useRef<AbortController | null>(null);
  const audio = useRef<HTMLAudioElement | null>(null);
  const audioUrl = useRef("");

  const clearRecording = useCallback(() => {
    if (tick.current !== null) window.clearInterval(tick.current);
    tick.current = null;
    stream.current?.getTracks().forEach((track) => track.stop());
    stream.current = null;
    recorder.current = null;
  }, []);

  const stopRecording = useCallback(() => {
    if (recorder.current?.state === "recording") recorder.current.stop();
  }, []);

  const cancelRecording = useCallback(() => {
    cancelled.current = true;
    transcriptController.current?.abort();
    if (recorder.current?.state === "recording") recorder.current.stop();
    else clearRecording();
    chunks.current = [];
    chunkBytes.current = 0;
    tooLarge.current = false;
    setRecording("idle");
    setRecordingSeconds(0);
  }, [clearRecording]);

  const startRecording = useCallback(async () => {
    if (!available || recording !== "idle") return;
    onError("");
    cancelled.current = false;
    setRecording("requesting");
    setRecordingSeconds(0);
    try {
      const captured = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (cancelled.current) { captured.getTracks().forEach((track) => track.stop()); return; }
      stream.current = captured;
      const mimeType = preferredMediaType();
      const active = mimeType ? new MediaRecorder(captured, { mimeType }) : new MediaRecorder(captured);
      recorder.current = active;
      chunks.current = [];
      chunkBytes.current = 0;
      tooLarge.current = false;
      active.ondataavailable = (event) => {
        if (!event.data.size) return;
        chunkBytes.current += event.data.size;
        if (chunkBytes.current > (capabilities.data?.max_audio_bytes ?? 10 * 1024 * 1024)) {
          tooLarge.current = true;
          if (active.state === "recording") active.stop();
          return;
        }
        chunks.current.push(event.data);
      };
      active.onerror = () => { clearRecording(); setRecording("idle"); onError("录音中断，请重新录制。"); };
      active.onstop = () => {
        const parts = chunks.current;
        chunks.current = [];
        const type = active.mimeType || mimeType || "audio/mp4";
        clearRecording();
        setRecordingSeconds(0);
        if (cancelled.current) { setRecording("idle"); return; }
        if (tooLarge.current) { setRecording("idle"); onError("录音超过大小限制，请缩短后重新录制。"); return; }
        if (!parts.length) { setRecording("idle"); return; }
        const blob = new Blob(parts, { type });
        const current = new AbortController();
        transcriptController.current = current;
        setRecording("transcribing");
        void speechApi.transcribe(blob, language, current.signal).then((result) => {
          onTranscript(result.text);
          setRecording("idle");
        }).catch((error: unknown) => {
          if (!current.signal.aborted) onError(error instanceof Error ? error.message : "语音转写失败");
          setRecording("idle");
        });
      };
      active.start(500);
      setRecording("recording");
      tick.current = window.setInterval(() => setRecordingSeconds((value) => {
        if (value >= 89) { stopRecording(); return 90; }
        return value + 1;
      }), 1000);
    } catch (error) {
      clearRecording();
      setRecording("idle");
      onError((error as Error)?.name === "NotAllowedError" ? "麦克风权限未开启，请在 iPhone 设置中允许 Cockpit 使用麦克风。" : "无法启动麦克风。");
    }
  }, [available, capabilities.data?.max_audio_bytes, clearRecording, language, onError, onTranscript, recording, stopRecording]);

  const resetAudio = useCallback(() => {
    audioController.current?.abort();
    audio.current?.pause();
    audio.current = null;
    if (audioUrl.current) URL.revokeObjectURL(audioUrl.current);
    audioUrl.current = "";
  }, []);

  const speak = useCallback(async (id: string, text: string) => {
    onError("");
    if (playback.id === id && audio.current) {
      if (playback.state === "playing") { audio.current.pause(); setPlayback({ id, state: "paused" }); return; }
      try { await audio.current.play(); setPlayback({ id, state: "playing" }); }
      catch { setPlayback({ id, state: "ready" }); onError("音频已生成，请再点一次播报。") }
      return;
    }
    resetAudio();
    const current = new AbortController();
    audioController.current = current;
    setPlayback({ id, state: "generating" });
    try {
      const blob = await speechApi.synthesize(text.slice(0, 4096), language, current.signal);
      if (current.signal.aborted) return;
      const url = URL.createObjectURL(blob);
      audioUrl.current = url;
      const player = new Audio(url);
      audio.current = player;
      player.onended = () => setPlayback({ id, state: "ready" });
      player.onerror = () => { setPlayback({ id, state: "ready" }); onError("音频无法播放，请重新生成。"); };
      setPlayback({ id, state: "ready" });
      try { await player.play(); setPlayback({ id, state: "playing" }); }
      catch { onError("音频已生成，请再点一次播报。"); }
    } catch (error) {
      if (!current.signal.aborted) onError(error instanceof Error ? error.message : "回复播报生成失败");
      setPlayback({ id: "", state: "idle" });
    }
  }, [language, onError, playback, resetAudio]);

  useEffect(() => () => {
    cancelled.current = true;
    transcriptController.current?.abort();
    clearRecording();
    resetAudio();
  }, [clearRecording, resetAudio]);

  return {
    supported, configured, available, capabilityPending: capabilities.isPending,
    language, setLanguage, recording, recordingSeconds,
    startRecording, stopRecording, cancelRecording, playback, speak,
  };
}
