import type { VADEvent, VoiceActivityDetector } from "./types";

export interface EnergyVADOptions {
  /** RMS level above which audio counts as voiced. */
  threshold?: number;
  /** Voiced audio must persist this long before speech_start (ms). */
  attackMs?: number;
  /** Silence must persist this long before speech_end (ms). */
  releaseMs?: number;
}

/**
 * Energy-based voice activity detector with hysteresis.
 * Deliberately simple and deterministic; replace with Silero VAD for
 * robustness to background noise.
 */
export class EnergyVAD implements VoiceActivityDetector {
  private readonly threshold: number;
  private readonly attackMs: number;
  private readonly releaseMs: number;
  private voicedSince: number | null = null;
  private silentSince: number | null = null;
  private _speaking = false;

  constructor({ threshold = 0.045, attackMs = 120, releaseMs = 900 }: EnergyVADOptions = {}) {
    this.threshold = threshold;
    this.attackMs = attackMs;
    this.releaseMs = releaseMs;
  }

  get speaking() {
    return this._speaking;
  }

  process(level: number, now: number): VADEvent | null {
    const voiced = level >= this.threshold;
    if (!this._speaking) {
      if (!voiced) {
        this.voicedSince = null;
        return null;
      }
      this.voicedSince ??= now;
      if (now - this.voicedSince >= this.attackMs) {
        this._speaking = true;
        this.silentSince = null;
        return "speech_start";
      }
      return null;
    }
    if (voiced) {
      this.silentSince = null;
      return null;
    }
    this.silentSince ??= now;
    if (now - this.silentSince >= this.releaseMs) {
      this._speaking = false;
      this.voicedSince = null;
      return "speech_end";
    }
    return null;
  }

  reset() {
    this._speaking = false;
    this.voicedSince = null;
    this.silentSince = null;
  }
}
