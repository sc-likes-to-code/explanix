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

/**
 * Development STT adapter using the browser's Web Speech API.
 * In Chromium browsers recognition is performed by the browser vendor's
 * cloud service, so `processesRemotely` is true and the UI says so.
 */
export class WebSpeechSTT implements SpeechToTextProvider {
  readonly name = "web-speech";
  readonly processesRemotely = true;
  private recognition: Recognition | null = null;
  private active = false;

  get isAvailable() {
    return recognitionCtor() !== null;
  }

  start(language: string, handlers: SttHandlers) {
    const Ctor = recognitionCtor();
    if (!Ctor) return handlers.onError("Speech recognition isn't supported in this browser.");
    this.stop();
    const recognition = new Ctor();
    recognition.lang = language;
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.onresult = (event) => {
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const result = event.results[i];
        const alt = result[0];
        if (result.isFinal) handlers.onFinal(alt.transcript.trim(), Number.isFinite(alt.confidence) ? alt.confidence : null);
        else interim += alt.transcript;
      }
      if (interim) handlers.onPartial(interim.trim());
    };
    recognition.onerror = (e) => {
      if (e.error === "no-speech" || e.error === "aborted") return;
      handlers.onError(e.error === "not-allowed" ? "Microphone permission was denied." : `Speech recognition error: ${e.error}`);
    };
    // Browsers end continuous recognition after a while; restart while active.
    recognition.onend = () => {
      if (this.active && this.recognition === recognition) {
        try {
          recognition.start();
        } catch {
          /* already started */
        }
      }
    };
    this.recognition = recognition;
    this.active = true;
    recognition.start();
  }

  stop() {
    this.active = false;
    const r = this.recognition;
    this.recognition = null;
    if (r) {
      r.onend = null;
      try {
        r.abort();
      } catch {
        /* noop */
      }
    }
  }
}
