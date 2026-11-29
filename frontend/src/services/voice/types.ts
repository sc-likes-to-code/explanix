/**
 * Provider-independent voice interfaces. See docs/voice-architecture.md.
 *
 * Current implementations (development-grade, all in-browser):
 *   VAD  -> EnergyVAD (RMS threshold with hysteresis)
 *   STT  -> WebSpeechSTT (browser Web Speech API, where supported) or typed input
 *   TTS  -> BrowserTTS (speechSynthesis)
 * The next stage swaps in Silero VAD / a streaming STT provider / a hosted TTS
 * behind these same interfaces.
 */

export type VADEvent = "speech_start" | "speech_end";

export interface VoiceActivityDetector {
  /** Feed one level sample (0..1 RMS) at time `now` (ms). Returns a transition, if any. */
  process(level: number, now: number): VADEvent | null;
  reset(): void;
  readonly speaking: boolean;
}

export interface SttHandlers {
  onPartial: (text: string) => void;
  onFinal: (text: string, confidence: number | null) => void;
  onError: (message: string) => void;
}

export interface SpeechToTextProvider {
  readonly name: string;
  readonly isAvailable: boolean;
  /** Whether audio leaves the device (shown to the learner). */
  readonly processesRemotely: boolean;
  start(language: string, handlers: SttHandlers): void;
  stop(): void;
}

export interface SpeakOptions {
  rate?: number;
  voiceName?: string | null;
  language?: string;
  onStart?: () => void;
  onEnd?: () => void;
}

export interface TextToSpeechProvider {
  readonly name: string;
  readonly isAvailable: boolean;
  speak(text: string, options?: SpeakOptions): void;
  cancel(): void;
}
