import type { SpeechToTextProvider, SttHandlers } from "./types";

// Minimal typings for the (still vendor-prefixed) Web Speech API.
interface RecognitionAlternative {
  transcript: string;
  confidence: number;
}
interface RecognitionResult {
  readonly isFinal: boolean;
  readonly length: number;
  [index: number]: RecognitionAlternative;
}
interface RecognitionEvent {
  resultIndex: number;
  results: { length: number; [index: number]: RecognitionResult };
}
interface Recognition {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  onresult: ((e: RecognitionEvent) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
}
type RecognitionCtor = new () => Recognition;

function recognitionCtor(): RecognitionCtor | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as { SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

const FATAL_ERRORS = new Set(["not-allowed", "service-not-allowed", "audio-capture", "language-not-supported"]);

/**
 * Browser STT adapter using the Web Speech API.
 * In Chromium browsers recognition is performed by the browser vendor's
 * cloud service, so `processesRemotely` is true and the UI says so.
 */
export class WebSpeechSTT implements SpeechToTextProvider {
  readonly name = "web-speech";
  readonly processesRemotely = true;
  private recognition: Recognition | null = null;
  private active = false;
  private consecutiveRestarts = 0;
  private lastFinalText = "";
  private lastFinalAt = 0;

  get isAvailable() {
    return recognitionCtor() !== null;
  }

  start(language: string, handlers: SttHandlers) {
    const Ctor = recognitionCtor();
    if (!Ctor) {
      handlers.onStatusChange?.("error");
      handlers.onError("Speech recognition isn't supported in this browser. You can type instead.");
      return;
    }
    this.stop();
    const recognition = new Ctor();
    recognition.lang = language;
    recognition.continuous = true;
    recognition.interimResults = true;
    this.consecutiveRestarts = 0;

    recognition.onresult = (event) => {
      this.consecutiveRestarts = 0;
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const result = event.results[i];
        const alt = result[0];
        if (!alt?.transcript) continue;
        if (result.isFinal) {
          const text = alt.transcript.trim();
          const now = Date.now();
          // Guard against duplicate final events emitted on browser engine restarts.
          if (text && (text !== this.lastFinalText || now - this.lastFinalAt > 1500)) {
            this.lastFinalText = text;
            this.lastFinalAt = now;
            handlers.onFinal(text, Number.isFinite(alt.confidence) ? alt.confidence : null);
          }
        } else {
          interim += alt.transcript;
        }
      }
      if (interim) handlers.onPartial(interim.trim());
    };

    recognition.onerror = (e) => {
      if (e.error === "no-speech" || e.error === "aborted") return;
      if (FATAL_ERRORS.has(e.error)) {
        this.active = false;
        handlers.onStatusChange?.("error");
      }
      if (e.error === "not-allowed" || e.error === "service-not-allowed") {
        handlers.onError("Microphone permission was denied.");
      } else if (e.error === "audio-capture") {
        handlers.onError("No microphone was found or it is in use by another app.");
      } else if (e.error === "network") {
        handlers.onError("Speech recognition network error. Check your connection or type instead.");
      } else {
        handlers.onError(`Speech recognition error: ${e.error}`);
      }
    };

    // Browsers end continuous recognition after silence; restart with a bound so
    // persistent failures do not spin in an infinite restart loop.
    recognition.onend = () => {
      if (!this.active || this.recognition !== recognition) return;
      if (this.consecutiveRestarts >= 5) {
        this.active = false;
        handlers.onStatusChange?.("error");
        handlers.onError("Speech recognition stopped unexpectedly. Restart microphone or type instead.");
        return;
      }
      this.consecutiveRestarts += 1;
      try {
        recognition.start();
      } catch {
        this.active = false;
      }
    };

    this.recognition = recognition;
    this.active = true;
    try {
      recognition.start();
      handlers.onStatusChange?.("listening");
    } catch {
      this.active = false;
      handlers.onStatusChange?.("error");
      handlers.onError("Could not start browser speech recognition.");
    }
  }

  stop() {
    this.active = false;
    const r = this.recognition;
    this.recognition = null;
    if (r) {
      r.onresult = null;
      r.onerror = null;
      r.onend = null;
      try {
        r.abort();
      } catch {
        /* noop */
      }
    }
  }
}
