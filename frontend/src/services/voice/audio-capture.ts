/**
 * Microphone capture for level metering and visualisation.
 *
 * Audio is processed transiently in memory (Web Audio AnalyserNode) and is
 * never recorded, stored or uploaded by this module.
 */

export class AudioCapture {
  private stream: MediaStream | null = null;
  private context: AudioContext | null = null;
  private analyser: AnalyserNode | null = null;
  private timeData: Float32Array<ArrayBuffer> | null = null;
  private freqData: Uint8Array<ArrayBuffer> | null = null;

  static get isSupported(): boolean {
    return typeof navigator !== "undefined" && !!navigator.mediaDevices?.getUserMedia;
  }

  async start(): Promise<void> {
    if (this.stream) return;
    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
    this.context = new AudioContext();
    const source = this.context.createMediaStreamSource(this.stream);
    this.analyser = this.context.createAnalyser();
    this.analyser.fftSize = 1024;
    this.analyser.smoothingTimeConstant = 0.6;
    source.connect(this.analyser);
    this.timeData = new Float32Array(this.analyser.fftSize);
    this.freqData = new Uint8Array(this.analyser.frequencyBinCount);
  }

  /** Root-mean-square level, roughly 0..1. */
  level(): number {
    if (!this.analyser || !this.timeData) return 0;
    this.analyser.getFloatTimeDomainData(this.timeData);
    let sum = 0;
    for (const v of this.timeData) sum += v * v;
    return Math.min(1, Math.sqrt(sum / this.timeData.length) * 2.2);
  }

  /** `count` frequency bars in 0..1, for the visualiser. */
  bars(count: number): number[] {
    if (!this.analyser || !this.freqData) return Array(count).fill(0);
    this.analyser.getByteFrequencyData(this.freqData);
    const usable = Math.floor(this.freqData.length * 0.45); // speech lives in the lower bins
    const step = Math.max(1, Math.floor(usable / count));
    return Array.from({ length: count }, (_, i) => {
      let max = 0;
      for (let j = i * step; j < (i + 1) * step && j < usable; j++) max = Math.max(max, this.freqData![j]);
      return max / 255;
    });
  }

  async stop(): Promise<void> {
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = null;
    this.analyser = null;
    if (this.context && this.context.state !== "closed") await this.context.close();
    this.context = null;
  }
}
