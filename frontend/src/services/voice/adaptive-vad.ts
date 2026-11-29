import type { VADEvent, VoiceActivityDetector } from "./types";

export interface AdaptiveSpeechVADOptions {
  /** Minimum RMS/band threshold above which audio can count as voiced. */
  minThreshold?: number;
  /** Multiplier above the adaptive noise floor required to trigger speech. */
  noiseMultiplier?: number;
  /** Minimum ratio of speech-band energy (300-3400 Hz) to broadband energy. */
  minSpeechRatio?: number;
  /** Voiced audio must persist this long before speech_start (ms). */
  attackMs?: number;
  /** Silence must persist this long before speech_end (ms). */
  releaseMs?: number;
  /** Threshold multiplier while Explanix TTS is playing (barge-in / echo guard). */
  bargeInMultiplier?: number;
  /** Attack duration while Explanix TTS is playing (ms). */
  bargeInAttackMs?: number;
  /** Post-TTS cooldown before normal sensitivity resumes (ms). */
  cooldownMs?: number;
}

/**
 * Noise-adaptive speech-band Voice Activity Detector.
 *
 * Designed as a lightweight, browser-compatible upgrade over fixed-threshold
 * EnergyVAD: it tracks the ambient noise floor, prefers 300-3400 Hz speech
 * energy over broadband noise, tolerates natural mid-explanation pauses, and
 * coordinates with TTS playback to prevent echo while allowing deliberate
 * learner barge-in.
 */
export class AdaptiveSpeechVAD implements VoiceActivityDetector {
  private readonly minThreshold: number;
  private readonly noiseMultiplier: number;
  private readonly minSpeechRatio: number;
  private readonly attackMs: number;
  private readonly releaseMs: number;
  private readonly bargeInMultiplier: number;
  private readonly bargeInAttackMs: number;
  private readonly cooldownMs: number;

  private noiseFloor = 0.015;
  private voicedSince: number | null = null;
  private silentSince: number | null = null;
  private _speaking = false;
  private speakingGuard = false;
  private guardEndedAt = -Infinity;

  constructor({
    minThreshold = 0.045,
    noiseMultiplier = 2.4,
    minSpeechRatio = 0.45,
    attackMs = 120,
    releaseMs = 1000,
    bargeInMultiplier = 2.5,
    bargeInAttackMs = 260,
    cooldownMs = 300,
  }: AdaptiveSpeechVADOptions = {}) {
    this.minThreshold = minThreshold;
    this.noiseMultiplier = noiseMultiplier;
    this.minSpeechRatio = minSpeechRatio;
    this.attackMs = attackMs;
    this.releaseMs = releaseMs;
    this.bargeInMultiplier = bargeInMultiplier;
    this.bargeInAttackMs = bargeInAttackMs;
    this.cooldownMs = cooldownMs;
  }

  get speaking(): boolean {
    return this._speaking;
  }

  get currentNoiseFloor(): number {
    return this.noiseFloor;
  }

  setSpeakingGuard(active: boolean, now = 0): void {
    if (this.speakingGuard && !active) {
      this.guardEndedAt = now;
    }
    this.speakingGuard = active;
    if (active) {
      this.voicedSince = null;
    }
  }

  process(level: number, now: number): VADEvent | null {
    return this.evaluate(level, level, now, false);
  }

  processBands(speechBandLevel: number, broadbandLevel: number, now: number): VADEvent | null {
    return this.evaluate(speechBandLevel, broadbandLevel, now, true);
  }

  private evaluate(speechLevel: number, broadbandLevel: number, now: number, checkRatio: boolean): VADEvent | null {
    const inCooldown = !this.speakingGuard && now - this.guardEndedAt < this.cooldownMs;
    const guarded = this.speakingGuard || inCooldown;
    const baseThreshold = Math.max(this.minThreshold, this.noiseFloor * this.noiseMultiplier);
    const activeThreshold = guarded ? baseThreshold * this.bargeInMultiplier : baseThreshold;
    const requiredAttackMs = guarded ? this.bargeInAttackMs : this.attackMs;

    const ratioOk = !checkRatio || broadbandLevel <= 0.001 || speechLevel / broadbandLevel >= this.minSpeechRatio;
    const voiced = speechLevel >= activeThreshold && ratioOk;

    if (!this._speaking) {
      if (!voiced) {
        this.voicedSince = null;
        // Slowly adapt noise floor only during quiet non-guarded periods.
        if (!guarded && broadbandLevel < activeThreshold) {
          this.noiseFloor = this.noiseFloor * 0.96 + broadbandLevel * 0.04;
        }
        return null;
      }
      this.voicedSince ??= now;
      if (now - this.voicedSince >= requiredAttackMs) {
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

  reset(): void {
    this._speaking = false;
    this.voicedSince = null;
    this.silentSince = null;
    this.speakingGuard = false;
    this.guardEndedAt = -Infinity;
  }
}
