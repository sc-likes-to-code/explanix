/**
 * Microphone capture for level metering, speech-band VAD, visualisation, and
 * optional transient PCM16 streaming to a real-time STT provider.
 *
 * Audio is processed transiently in memory and is never persisted or stored.
 */

export interface AudioCaptureOptions {
  onTrackEnded?: () => void;
}

function downsampleTo16kPcmBase64(input: Float32Array, inputSampleRate: number): string {
  const targetRate = 16000;
  const ratio = inputSampleRate / targetRate;
  const length = Math.max(1, Math.floor(input.length / ratio));
  const pcm = new Int16Array(length);
  for (let i = 0; i < length; i++) {
    const start = Math.floor(i * ratio);
    const end = Math.min(input.length, Math.floor((i + 1) * ratio));
    let sum = 0;
    let count = 0;
    for (let j = start; j < end; j++) {
      sum += input[j];
      count++;
    }
    const sample = count > 0 ? sum / count : input[start] ?? 0;
    const clamped = Math.max(-1, Math.min(1, sample));
    pcm[i] = clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff;
  }
  const bytes = new Uint8Array(pcm.buffer);
  let binary = "";
  for (let i = 0; i < bytes.length; i++) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary);
}

export class AudioCapture {
  private stream: MediaStream | null = null;
  private context: AudioContext | null = null;
  private source: MediaStreamAudioSourceNode | null = null;
  private analyser: AnalyserNode | null = null;
  private processor: ScriptProcessorNode | null = null;
  private timeData: Float32Array<ArrayBuffer> | null = null;
  private freqData: Uint8Array<ArrayBuffer> | null = null;
  private pcmListener: ((base64Pcm16: string) => void) | null = null;
  private trackEndedHandler: (() => void) | null = null;
  private startPromise: Promise<void> | null = null;

  static get isSupported(): boolean {
    return typeof navigator !== "undefined" && !!navigator.mediaDevices?.getUserMedia;
  }

  get isActive(): boolean {
    return this.stream !== null;
  }

  setPcmListener(listener: ((base64Pcm16: string) => void) | null): void {
    this.pcmListener = listener;
  }

  async start(options: AudioCaptureOptions = {}): Promise<void> {
    if (this.stream) return;
    if (this.startPromise) return this.startPromise;

    this.startPromise = (async () => {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      this.stream = stream;

      const track = stream.getAudioTracks()[0];
      if (track && options.onTrackEnded) {
        this.trackEndedHandler = options.onTrackEnded;
        track.addEventListener("ended", this.trackEndedHandler);
      }

      const context = new AudioContext();
      this.context = context;
      if (context.state === "suspended") {
        await context.resume().catch(() => undefined);
      }

      const source = context.createMediaStreamSource(stream);
      this.source = source;

      const analyser = context.createAnalyser();
      analyser.fftSize = 1024;
      analyser.smoothingTimeConstant = 0.6;
      source.connect(analyser);
      this.analyser = analyser;

      this.timeData = new Float32Array(analyser.fftSize);
      this.freqData = new Uint8Array(analyser.frequencyBinCount);

      // Transient PCM16 tap for optional streaming STT (only emits when listener is attached).
      if (typeof context.createScriptProcessor === "function") {
        const processor = context.createScriptProcessor(4096, 1, 1);
        processor.onaudioprocess = (event) => {
          if (!this.pcmListener) return;
          const channel = event.inputBuffer.getChannelData(0);
          this.pcmListener(downsampleTo16kPcmBase64(channel, context.sampleRate));
        };
        source.connect(processor);
        processor.connect(context.destination);
        this.processor = processor;
      }
    })();

    try {
      await this.startPromise;
    } finally {
      this.startPromise = null;
    }
  }

  /** Root-mean-square level, roughly 0..1. */
  level(): number {
    if (!this.analyser || !this.timeData) return 0;
    this.analyser.getFloatTimeDomainData(this.timeData);
    let sum = 0;
    for (const v of this.timeData) sum += v * v;
    return Math.min(1, Math.sqrt(sum / this.timeData.length) * 2.2);
  }

  /** Speech-band (300-3400 Hz) energy normalized to 0..1 for noise-resistant VAD. */
  speechBandLevel(): number {
    if (!this.analyser || !this.freqData || !this.context) return 0;
    this.analyser.getByteFrequencyData(this.freqData);
    const nyquist = this.context.sampleRate / 2;
    const binHz = nyquist / this.freqData.length;
    const startBin = Math.max(1, Math.floor(300 / binHz));
    const endBin = Math.min(this.freqData.length - 1, Math.ceil(3400 / binHz));
    if (endBin <= startBin) return 0;
    let sum = 0;
    for (let i = startBin; i <= endBin; i++) {
      const norm = this.freqData[i] / 255;
      sum += norm * norm;
    }
    return Math.min(1, Math.sqrt(sum / (endBin - startBin + 1)) * 1.6);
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
    this.pcmListener = null;
    if (this.processor) {
      this.processor.onaudioprocess = null;
      this.processor.disconnect();
      this.processor = null;
    }
    if (this.source) {
      this.source.disconnect();
      this.source = null;
    }
    if (this.stream) {
      for (const track of this.stream.getTracks()) {
        if (this.trackEndedHandler) {
          track.removeEventListener("ended", this.trackEndedHandler);
        }
        track.stop();
      }
      this.stream = null;
    }
    this.trackEndedHandler = null;
    this.analyser = null;
    this.timeData = null;
    this.freqData = null;
    if (this.context && this.context.state !== "closed") {
      await this.context.close().catch(() => undefined);
    }
    this.context = null;
  }
}
