import { api } from "@/services/api-client";
import type { STTTokenResponse } from "@/types/api";
import type { SpeechRecognitionProvider, SttHandlers } from "./types";

export interface ElevenLabsSttDeps {
  createToken?: (language: string, signal?: AbortSignal) => Promise<STTTokenResponse>;
  createWebSocket?: (url: string) => WebSocket;
  attachAudioTap?: (listener: ((base64Pcm16: string) => void) | null) => void;
}

interface ScribeMessage {
  message_type?: string;
  text?: string;
  error?: string;
}

/**
 * ElevenLabs Scribe Realtime STT adapter.
 *
 * Obtains a short-lived single-use token from the backend (never exposing
 * ELEVENLABS_API_KEY in the browser) and streams transient 16kHz PCM16 frames
 * over WebSocket.
 */
export class ElevenLabsRealtimeSTT implements SpeechRecognitionProvider {
  readonly name = "elevenlabs-scribe";
  readonly processesRemotely = true;

  private ws: WebSocket | null = null;
  private abortController: AbortController | null = null;
  private active = false;
  private lastCommitted = "";
  private lastCommittedAt = 0;

  constructor(private readonly deps: ElevenLabsSttDeps = {}) {}

  get isAvailable(): boolean {
    return typeof window !== "undefined" && typeof WebSocket !== "undefined";
  }

  async start(language: string, handlers: SttHandlers): Promise<void> {
    this.stop();
    if (!this.isAvailable) {
      handlers.onStatusChange?.("error");
      handlers.onError("WebSocket is not supported in this browser.");
      return;
    }

    this.active = true;
    const abort = new AbortController();
    this.abortController = abort;
    handlers.onStatusChange?.("connecting");

    let tokenInfo: STTTokenResponse;
    try {
      const fetchToken = this.deps.createToken ?? ((lang, sig) => api.createSttToken(lang, sig));
      tokenInfo = await fetchToken(language, abort.signal);
    } catch (err) {
      if (!this.active || (err instanceof DOMException && err.name === "AbortError")) return;
      this.active = false;
      handlers.onStatusChange?.("error");
      handlers.onError(err instanceof Error ? err.message : "Could not initialize ElevenLabs STT.");
      return;
    }

    if (!this.active) return;

    const params = new URLSearchParams({
      model_id: tokenInfo.model_id,
      token: tokenInfo.token,
      audio_format: "pcm_16000",
      commit_strategy: "vad",
    });
    if (tokenInfo.language_code) {
      params.set("language_code", tokenInfo.language_code);
    }
    const url = `${tokenInfo.ws_url}?${params.toString()}`;
    const ws = this.deps.createWebSocket ? this.deps.createWebSocket(url) : new WebSocket(url);
    this.ws = ws;

    ws.onopen = () => {
      if (!this.active || this.ws !== ws) return;
      handlers.onStatusChange?.("listening");
      this.deps.attachAudioTap?.((base64Pcm16) => {
        if (this.active && this.ws?.readyState === WebSocket.OPEN) {
          this.ws.send(
            JSON.stringify({
              message_type: "input_audio_chunk",
              audio_base_64: base64Pcm16,
              commit: false,
              sample_rate: 16000,
            }),
          );
        }
      });
    };

    ws.onmessage = (event) => {
      if (!this.active || this.ws !== ws) return;
      let msg: ScribeMessage;
      try {
        msg = JSON.parse(String(event.data)) as ScribeMessage;
      } catch {
        return;
      }
      const text = typeof msg.text === "string" ? msg.text.trim() : "";
      if (msg.message_type === "partial_transcript") {
        if (text) handlers.onPartial(text);
      } else if (msg.message_type === "committed_transcript" || msg.message_type === "committed_transcript_with_timestamps") {
        const now = Date.now();
        if (text && (text !== this.lastCommitted || now - this.lastCommittedAt > 1500)) {
          this.lastCommitted = text;
          this.lastCommittedAt = now;
          handlers.onFinal(text, null);
        }
      } else if (msg.message_type === "error" || msg.message_type === "auth_error" || msg.message_type === "quota_exceeded") {
        handlers.onStatusChange?.("error");
        handlers.onError(msg.error ?? "ElevenLabs transcription error.");
      }
    };

    ws.onerror = () => {
      if (!this.active || this.ws !== ws) return;
      handlers.onStatusChange?.("error");
      handlers.onError("ElevenLabs transcription connection failed.");
    };

    ws.onclose = () => {
      this.deps.attachAudioTap?.(null);
      if (this.ws === ws) {
        this.ws = null;
      }
      this.active = false;
    };
  }

  stop(): void {
    this.active = false;
    this.deps.attachAudioTap?.(null);
    this.abortController?.abort();
    this.abortController = null;
    const ws = this.ws;
    this.ws = null;
    if (ws) {
      ws.onopen = null;
      ws.onmessage = null;
      ws.onerror = null;
      ws.onclose = null;
      if (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING) {
        ws.close(1000);
      }
    }
  }
}

/**
 * Coordinates a primary STT provider (ElevenLabs Scribe) and a fallback provider
 * (browser WebSpeechSTT), guaranteeing only one provider is active at a time
 * and preventing duplicate transcript delivery across failovers.
 */
export class FallbackSTTProvider implements SpeechRecognitionProvider {
  private activeProvider: SpeechRecognitionProvider;
  private usingFallback = false;
  private generation = 0;

  constructor(
    private readonly primary: SpeechRecognitionProvider,
    private readonly fallback: SpeechRecognitionProvider,
    private preferPrimary = true,
  ) {
    this.activeProvider = preferPrimary && primary.isAvailable ? primary : fallback;
  }

  get name(): string {
    return this.activeProvider.name;
  }

  get isAvailable(): boolean {
    return (this.preferPrimary && this.primary.isAvailable) || this.fallback.isAvailable;
  }

  get processesRemotely(): boolean {
    return this.activeProvider.processesRemotely;
  }

  setPreferPrimary(prefer: boolean): void {
    this.preferPrimary = prefer;
  }

  async start(language: string, handlers: SttHandlers): Promise<void> {
    this.stop();
    const gen = ++this.generation;
    this.usingFallback = !(this.preferPrimary && this.primary.isAvailable);
    this.activeProvider = this.usingFallback ? this.fallback : this.primary;

    if (this.usingFallback) {
      await this.fallback.start(language, handlers);
      return;
    }

    let settled = false;
    await this.primary.start(language, {
      onPartial: (text) => {
        if (gen !== this.generation || this.usingFallback) return;
        settled = true;
        handlers.onPartial(text);
      },
      onFinal: (text, confidence) => {
        if (gen !== this.generation || this.usingFallback) return;
        settled = true;
        handlers.onFinal(text, confidence);
      },
      onStatusChange: (status) => {
        if (gen !== this.generation || this.usingFallback) return;
        if (status === "listening") settled = true;
        handlers.onStatusChange?.(status);
      },
      onError: (message) => {
        if (gen !== this.generation || this.usingFallback) return;
        // If primary fails before/during streaming, seamlessly fall back to browser STT if available.
        if (!settled && this.fallback.isAvailable) {
          this.primary.stop();
          this.usingFallback = true;
          this.activeProvider = this.fallback;
          handlers.onStatusChange?.("fallback");
          void this.fallback.start(language, handlers);
          return;
        }
        handlers.onError(message);
      },
    });
  }

  stop(): void {
    this.generation += 1;
    this.primary.stop();
    this.fallback.stop();
  }
}
