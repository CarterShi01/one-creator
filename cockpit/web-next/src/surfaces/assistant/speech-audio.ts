const TRANSCRIPTION_SAMPLE_RATE = 16_000;

function writeAscii(view: DataView, offset: number, value: string): void {
  for (let index = 0; index < value.length; index += 1) {
    view.setUint8(offset + index, value.charCodeAt(index));
  }
}

/** Encode browser-decoded audio as mono 16-bit PCM WAV for the ASR boundary. */
export function encodePcm16Wav(
  channels: readonly Float32Array[],
  inputSampleRate: number,
  outputSampleRate = TRANSCRIPTION_SAMPLE_RATE,
): ArrayBuffer {
  if (!channels.length || !Number.isFinite(inputSampleRate) || inputSampleRate <= 0
    || !Number.isFinite(outputSampleRate) || outputSampleRate <= 0) {
    throw new Error("recording has no decodable audio");
  }
  const inputLength = Math.min(...channels.map((channel) => channel.length));
  if (!inputLength) throw new Error("recording has no decodable audio");
  const outputLength = Math.max(1, Math.floor(inputLength * outputSampleRate / inputSampleRate));
  const buffer = new ArrayBuffer(44 + outputLength * 2);
  const view = new DataView(buffer);

  writeAscii(view, 0, "RIFF");
  view.setUint32(4, 36 + outputLength * 2, true);
  writeAscii(view, 8, "WAVE");
  writeAscii(view, 12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, outputSampleRate, true);
  view.setUint32(28, outputSampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeAscii(view, 36, "data");
  view.setUint32(40, outputLength * 2, true);

  for (let outputIndex = 0; outputIndex < outputLength; outputIndex += 1) {
    const position = outputIndex * inputSampleRate / outputSampleRate;
    const left = Math.min(Math.floor(position), inputLength - 1);
    const right = Math.min(left + 1, inputLength - 1);
    const fraction = position - left;
    let sample = 0;
    for (const channel of channels) {
      sample += channel[left]! * (1 - fraction) + channel[right]! * fraction;
    }
    sample = Math.max(-1, Math.min(1, sample / channels.length));
    view.setInt16(44 + outputIndex * 2, sample < 0 ? sample * 0x8000 : sample * 0x7fff, true);
  }
  return buffer;
}

type AudioContextConstructor = new () => AudioContext;

/** Decode the device-specific MediaRecorder container and return canonical WAV. */
export async function recordingToWav(recording: Blob): Promise<Blob> {
  const scope = globalThis as typeof globalThis & {
    AudioContext?: AudioContextConstructor;
    webkitAudioContext?: AudioContextConstructor;
  };
  const Context = scope.AudioContext ?? scope.webkitAudioContext;
  if (!Context) throw new Error("当前浏览器无法处理录音格式。");
  const context = new Context();
  try {
    const decoded = await context.decodeAudioData(await recording.arrayBuffer());
    const channels = Array.from(
      { length: decoded.numberOfChannels },
      (_, index) => decoded.getChannelData(index),
    );
    return new Blob([encodePcm16Wav(channels, decoded.sampleRate)], { type: "audio/wav" });
  } catch (error) {
    throw new Error("无法读取手机录音，请重新录制。", { cause: error });
  } finally {
    await context.close().catch(() => undefined);
  }
}
