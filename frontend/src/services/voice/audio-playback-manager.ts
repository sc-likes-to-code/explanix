import type { AudioPlaybackManager, SpeakOptions, TextToSpeechProvider } from "./types";

/**
 * Coordinates TTS playback across primary (ElevenLabs) and fallback (Browser)
 * providers, guaranteeing:
 * - balanced onStart / onEnd lifecycle callbacks (critical for CAIE holds)
 * - immediate cancellation on learner interruption
 * - automatic fallback if primary fails or is unconfigured
 * - duplicate-message suppression so interrupted responses are never replayed
 */
export class ManagedAudioPlayback implements AudioPlaybackManager {
  private _isPlaying = false;
  private _activeProviderName: string;
  private preferPrimary: boolean;
  private readonly spokenMessageIds = new Set<string>();
  private activeOptions: SpeakOptions | null = null;
  private generation = 0;

  constructor(
    private readonly primary: TextToSpeechProvider,
    private readonly fallback: TextToSpeechProvider,
    preferPrimary = true,
  ) {
    this.preferPrimary = preferPrimary;
    this._activeProviderName = preferPrimary && primary.isAvailable ? primary.name : fallback.name;
  }

  get isPlaying(): boolean {
    return this._isPlaying;
  }

  get activeProviderName(): string {
    return this._activeProviderName;
  }

  setPreferPrimary(prefer: boolean): void {
    this.preferPrimary = prefer;
  }

  markSpoken(messageId: string): void {
    this.spokenMessageIds.add(messageId);
  }

  hasSpoken(messageId: string): boolean {
    return this.spokenMessageIds.has(messageId);
  }

  async play(text: string, options: SpeakOptions & { messageId?: string } = {}): Promise<void> {
    if (options.messageId) {
      if (this.spokenMessageIds.has(options.messageId)) return;
      this.spokenMessageIds.add(options.messageId);
    }
    if (!text.trim()) {
      options.onEnd?.();
      return;
    }

    this.cancel();
    const gen = ++this.generation;
    this.activeOptions = options;

    let started = false;
    let ended = false;
    const emitStart = () => {
      if (gen !== this.generation || started || ended) return;
      started = true;
      this._isPlaying = true;
      options.onStart?.();
    };
    const emitEnd = () => {
      if (gen !== this.generation || ended) return;
      ended = true;
      this._isPlaying = false;
      this.activeOptions = null;
      options.onEnd?.();
    };

    const usePrimary = this.preferPrimary && this.primary.isAvailable;
    if (usePrimary) {
      this._activeProviderName = this.primary.name;
      let primaryFailed = false;
      await this.primary.speak(text, {
        ...options,
        onStart: emitStart,
        onError: () => {
          primaryFailed = true;
        },
        onEnd: () => {
          if (primaryFailed && gen === this.generation && this.fallback.isAvailable) {
            this._activeProviderName = this.fallback.name;
            this.fallback.speak(text, {
              ...options,
              onStart: emitStart,
              onEnd: emitEnd,
              onError: (msg) => {
                options.onError?.(msg);
                emitEnd();
              },
            });
            return;
          }
          emitEnd();
        },
      });
      return;
    }

    if (this.fallback.isAvailable) {
      this._activeProviderName = this.fallback.name;
      await this.fallback.speak(text, {
        ...options,
        onStart: emitStart,
        onEnd: emitEnd,
        onError: (msg) => {
          options.onError?.(msg);
          emitEnd();
        },
      });
      return;
    }

    emitEnd();
  }

  cancel(): void {
    this.generation += 1;
    this.primary.cancel();
    this.fallback.cancel();
    const wasPlaying = this._isPlaying;
    const opts = this.activeOptions;
    this._isPlaying = false;
    this.activeOptions = null;
    if (wasPlaying) {
      opts?.onEnd?.();
    }
  }

  dispose(): void {
    this.cancel();
    this.spokenMessageIds.clear();
  }
}
