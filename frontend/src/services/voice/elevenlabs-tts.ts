import { api } from "@/services/api-client";
import type { TTSSynthesisRequest } from "@/types/api";
import type { SpeakOptions, TextToSpeechProvider } from "./types";

export interface ElevenLabsTtsDeps {
  synthesize?: (body: TTSSynthesisRequest, signal?: AbortSignal) => Promise<Blob>;
  createAudio?: (src: string) => HTMLAudioElement;
}

/**
 * ElevenLabs TTS adapter.
 *
 * Streams synthesized audio from the Explanix backend (/api/v1/voice/tts) so
 * ELEVENLABS_API_KEY never leaves the server. Supports explicit cancellation
 * and clean resource disposal.
 */
export class ElevenLabsTTS implements TextToSpeechProvider {
  readonly name = "elevenlabs";
  private abortController: AbortController | null = null;
  private audio: HTMLAudioElement | null = null;
  private objectUrl: string | null = null;
  private activeToken = 0;

  constructor(private readonly deps: ElevenLabsTtsDeps = {}) {}

  get isAvailable(): boolean {
    return typeof window !== "undefined" && typeof Audio !== "undefined";
  }

  async speak(text: string, { rate = 1, voiceName, language = "en-US", onStart, onEnd, onError }: SpeakOptions = {}): Promise<void> {
    this.cancel();
    if (!this.isAvailable || !text.trim()) {
      onEnd?.();
      return;
    }

    const token = ++this.activeToken;
    const abort = new AbortController();
    this.abortController = abort;
    let finished = false;
    const finish = () => {
      if (finished) return;
      finished = true;
      this.cleanupMedia();
      onEnd?.();
    };

    try {
      const synthesize = this.deps.synthesize ?? ((body, sig) => api.synthesizeSpeech(body, sig));
      const blob = await synthesize(
        {
          text,
          language,
          voice_id: voiceName ?? undefined,
          speech_rate: rate,
        },
        abort.signal,
      );

      if (token !== this.activeToken || abort.signal.aborted) {
        finish();
        return;
      }

      const url = URL.createObjectURL(blob);
      this.objectUrl = url;
      const audio = this.deps.createAudio ? this.deps.createAudio(url) : new Audio(url);
      this.audio = audio;

      audio.onplay = () => {
        if (token === this.activeToken) onStart?.();
      };
      audio.onended = () => finish();
      audio.onerror = () => {
        if (token === this.activeToken) onError?.("Audio playback failed.");
        finish();
      };

      await audio.play();
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        finish();
        return;
      }
      if (token === this.activeToken) {
        onError?.(err instanceof Error ? err.message : "Voice synthesis failed.");
      }
      finish();
    }
  }

  cancel(): void {
    this.activeToken += 1;
    this.abortController?.abort();
    this.abortController = null;
    this.cleanupMedia();
  }

  private cleanupMedia(): void {
    if (this.audio) {
      this.audio.onplay = null;
      this.audio.onended = null;
      this.audio.onerror = null;
      try {
        this.audio.pause();
        this.audio.src = "";
      } catch {
        /* noop */
      }
      this.audio = null;
    }
    if (this.objectUrl) {
      URL.revokeObjectURL(this.objectUrl);
      this.objectUrl = null;
    }
  }
}
