/**
 * Provider-independent voice interfaces. See docs/voice-architecture.md.
 *
 * Implementations:
 *   VAD  -> AdaptiveSpeechVAD (speech-band + adaptive noise floor) or EnergyVAD
 *   STT  -> ElevenLabsRealtimeSTT (Scribe v2 Realtime) with WebSpeechSTT fallback
 *   TTS  -> ElevenLabsTTS (backend-streamed) with BrowserTTS fallback
 *   Playback -> ManagedAudioPlayback (echo/interruption coordination)
 */

export type VADEvent = "speech_start" | "speech_end";

export interface VoiceActivityDetector {
  /** Feed one level sample (0..1 RMS) at time `now` (ms). Returns a transition, if any. */
  process(level: number, now: number): VADEvent | null;
  /** Feed speech-band energy (300-3400 Hz) and broadband level for noise-resistant detection. */
  processBands?(speechBandLevel: number, broadbandLevel: number, now: number): VADEvent | null;
  /** Raise/lower detection guard while Explanix is speaking (barge-in vs echo suppression). */
  setSpeakingGuard?(active: boolean, now?: number): void;
  reset(): void;
  readonly speaking: boolean;
}

export interface SttHandlers {
  onPartial: (text: string) => void;
  onFinal: (text: string, confidence: number | null) => void;
  onError: (message: string) => void;
  onStatusChange?: (status: "idle" | "connecting" | "listening" | "fallback" | "error") => void;
}

export interface SpeechToTextProvider {
  readonly name: string;
  readonly isAvailable: boolean;
  /** Whether audio leaves the device (shown to the learner). */
  readonly processesRemotely: boolean;
  start(language: string, handlers: SttHandlers): void | Promise<void>;
  stop(): void;
}

/** Alias matching the domain naming convention. */
export type SpeechRecognitionProvider = SpeechToTextProvider;

export interface SpeakOptions {
  rate?: number;
  voiceName?: string | null;
  language?: string;
  onStart?: () => void;
  onEnd?: () => void;
  onError?: (message: string) => void;
}

export interface TextToSpeechProvider {
  readonly name: string;
  readonly isAvailable: boolean;
  speak(text: string, options?: SpeakOptions): void | Promise<void>;
  cancel(): void;
}

export interface AudioPlaybackManager {
  readonly isPlaying: boolean;
  readonly activeProviderName: string;
  play(text: string, options?: SpeakOptions & { messageId?: string }): Promise<void>;
  cancel(): void;
  dispose(): void;
}
