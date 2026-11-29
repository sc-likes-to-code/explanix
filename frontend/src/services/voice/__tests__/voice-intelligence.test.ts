import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AdaptiveSpeechVAD } from "@/services/voice/adaptive-vad";
import { AudioCapture } from "@/services/voice/audio-capture";
import { ManagedAudioPlayback } from "@/services/voice/audio-playback-manager";
import { ElevenLabsRealtimeSTT, FallbackSTTProvider } from "@/services/voice/elevenlabs-stt";
import { ElevenLabsTTS } from "@/services/voice/elevenlabs-tts";
import type { SpeakOptions, SpeechToTextProvider, SttHandlers, TextToSpeechProvider } from "@/services/voice/types";
import { WebSpeechSTT } from "@/services/voice/web-speech-stt";

describe("AdaptiveSpeechVAD", () => {
  const createVad = () =>
    new AdaptiveSpeechVAD({
      minThreshold: 0.05,
      noiseMultiplier: 2.0,
      minSpeechRatio: 0.5,
      attackMs: 100,
      releaseMs: 600,
      bargeInMultiplier: 2.5,
      bargeInAttackMs: 250,
      cooldownMs: 300,
    });

  it("detects speech onset and completion while tolerating short mid-explanation pauses", () => {
    const vad = createVad();
    expect(vad.processBands(0.2, 0.22, 0)).toBeNull();
    expect(vad.processBands(0.2, 0.22, 110)).toBe("speech_start");
    expect(vad.speaking).toBe(true);

    // Duplicate start never fires while speaking
    expect(vad.processBands(0.3, 0.32, 200)).toBeNull();

    // Short pause (400 ms < 600 ms releaseMs) does not end speech
    expect(vad.processBands(0.01, 0.01, 250)).toBeNull();
    expect(vad.processBands(0.01, 0.01, 550)).toBeNull();
    expect(vad.processBands(0.22, 0.24, 650)).toBeNull();
    expect(vad.speaking).toBe(true);

    // Sustained silence triggers speech_end once
    expect(vad.processBands(0.01, 0.01, 700)).toBeNull();
    expect(vad.processBands(0.01, 0.01, 1310)).toBe("speech_end");
    expect(vad.speaking).toBe(false);
    expect(vad.processBands(0.01, 0.01, 2000)).toBeNull();
  });

  it("rejects broadband background noise with low speech-band ratio", () => {
    const vad = createVad();
    // High broadband level (e.g., fan/desk tap) but weak 300-3400 Hz speech band
    expect(vad.processBands(0.08, 0.4, 0)).toBeNull();
    expect(vad.processBands(0.08, 0.4, 300)).toBeNull();
    expect(vad.speaking).toBe(false);
  });

  it("suppresses TTS echo via speaking guard and cooldown, while allowing strong barge-in", () => {
    const vad = createVad();
    vad.setSpeakingGuard(true, 0);

    // Normal speech energy (0.09) is suppressed while Explanix is speaking
    expect(vad.processBands(0.09, 0.1, 100)).toBeNull();
    expect(vad.processBands(0.09, 0.1, 400)).toBeNull();
    expect(vad.speaking).toBe(false);

    // Strong deliberate learner interruption (>= 2.5x threshold, >= 250ms) triggers speech_start
    expect(vad.processBands(0.35, 0.36, 500)).toBeNull();
    expect(vad.processBands(0.35, 0.36, 760)).toBe("speech_start");
    expect(vad.speaking).toBe(true);

    vad.reset();
    vad.setSpeakingGuard(true, 1000);
    vad.setSpeakingGuard(false, 1200);
    // Within 300ms cooldown, moderate echo is ignored
    expect(vad.processBands(0.09, 0.1, 1300)).toBeNull();
    expect(vad.processBands(0.09, 0.1, 1450)).toBeNull();
  });
});

describe("STT providers and fallback", () => {
  it("switches cleanly from primary ElevenLabs STT to browser fallback on startup failure without duplicates", async () => {
    const events: string[] = [];

    const failingPrimary: SpeechToTextProvider = {
      name: "elevenlabs-scribe",
      isAvailable: true,
      processesRemotely: true,
      start(_lang, handlers) {
        handlers.onError("Server STT unconfigured");
      },
      stop: vi.fn(),
    };

    const workingFallback: SpeechToTextProvider = {
      name: "web-speech",
      isAvailable: true,
      processesRemotely: true,
      start(_lang, handlers) {
        handlers.onStatusChange?.("listening");
        handlers.onFinal("Photosynthesis uses sunlight", 0.92);
      },
      stop: vi.fn(),
    };

    const stt = new FallbackSTTProvider(failingPrimary, workingFallback, true);
    await stt.start("en-US", {
      onPartial: (t) => events.push(`partial:${t}`),
      onFinal: (t) => events.push(`final:${t}`),
      onError: (e) => events.push(`error:${e}`),
      onStatusChange: (s) => events.push(`status:${s}`),
    });

    expect(stt.name).toBe("web-speech");
    expect(events).toEqual(["status:fallback", "status:listening", "final:Photosynthesis uses sunlight"]);
  });

  it("ElevenLabsRealtimeSTT streams partial and committed transcripts and deduplicates repeats", async () => {
    const partials: string[] = [];
    const finals: string[] = [];
    let mockSocket: {
      readyState: number;
      sent: string[];
      onopen: (() => void) | null;
      onmessage: ((e: { data: string }) => void) | null;
      onerror: (() => void) | null;
      onclose: (() => void) | null;
      send: (d: string) => void;
      close: () => void;
    } | null = null;

    let tapListener: ((b64: string) => void) | null = null;

    const stt = new ElevenLabsRealtimeSTT({
      createToken: async () => ({
        provider: "elevenlabs-scribe",
        token: "tok-1",
        ws_url: "wss://api.elevenlabs.io/v1/speech-to-text/realtime",
        model_id: "scribe_v2_realtime",
        language_code: "hi",
        expires_in_seconds: 900,
      }),
      attachAudioTap: (fn) => {
        tapListener = fn;
      },
      createWebSocket: () => {
        mockSocket = {
          readyState: WebSocket.OPEN,
          sent: [],
          onopen: null,
          onmessage: null,
          onerror: null,
          onclose: null,
          send(d) {
            this.sent.push(d);
          },
          close() {
            this.readyState = WebSocket.CLOSED;
          },
        };
        return mockSocket as unknown as WebSocket;
      },
    });

    await stt.start("hi-IN", {
      onPartial: (t) => partials.push(t),
      onFinal: (t) => finals.push(t),
      onError: () => undefined,
    });

    mockSocket!.onopen?.();
    (tapListener as ((b64: string) => void) | null)?.("AQID");
    expect(mockSocket!.sent).toHaveLength(1);
    expect(JSON.parse(mockSocket!.sent[0])).toMatchObject({ message_type: "input_audio_chunk", audio_base_64: "AQID" });

    mockSocket!.onmessage?.({ data: JSON.stringify({ message_type: "partial_transcript", text: "नमस्ते" }) });
    mockSocket!.onmessage?.({ data: JSON.stringify({ message_type: "committed_transcript", text: "नमस्ते दुनिया" }) });
    // Duplicate committed segment within 1.5s is suppressed
    mockSocket!.onmessage?.({ data: JSON.stringify({ message_type: "committed_transcript", text: "नमस्ते दुनिया" }) });

    expect(partials).toEqual(["नमस्ते"]);
    expect(finals).toEqual(["नमस्ते दुनिया"]);

    stt.stop();
    expect(tapListener).toBeNull();
  });

  it("WebSpeechSTT handles permission denial and mic unavailability cleanly", () => {
    const errors: string[] = [];
    let instance: {
      lang: string;
      continuous: boolean;
      interimResults: boolean;
      onresult: ((e: unknown) => void) | null;
      onerror: ((e: { error: string }) => void) | null;
      onend: (() => void) | null;
      start: () => void;
      stop: () => void;
      abort: () => void;
    } | null = null;

    class FakeSpeechRecognition {
      lang = "";
      continuous = false;
      interimResults = false;
      onresult = null;
      onerror = null;
      onend = null;
      start = vi.fn();
      stop = vi.fn();
      abort = vi.fn();
      constructor() {
        // eslint-disable-next-line @typescript-eslint/no-this-alias
        instance = this;
      }
    }

    (window as unknown as { SpeechRecognition?: unknown }).SpeechRecognition = FakeSpeechRecognition;
    const stt = new WebSpeechSTT();
    expect(stt.isAvailable).toBe(true);

    const handlers: SttHandlers = {
      onPartial: vi.fn(),
      onFinal: vi.fn(),
      onError: (msg) => errors.push(msg),
    };
    stt.start("bn-IN", handlers);
    expect(instance!.lang).toBe("bn-IN");

    instance!.onerror?.({ error: "not-allowed" });
    instance!.onerror?.({ error: "audio-capture" });
    expect(errors).toEqual([
      "Microphone permission was denied.",
      "No microphone was found or it is in use by another app.",
    ]);

    delete (window as unknown as { SpeechRecognition?: unknown }).SpeechRecognition;
  });
});

describe("ManagedAudioPlayback and ElevenLabsTTS", () => {
  it("falls back to BrowserTTS when primary fails and prevents replaying interrupted messages", async () => {
    const lifecycle: string[] = [];
    const primary: TextToSpeechProvider = {
      name: "elevenlabs",
      isAvailable: true,
      speak(_text, opts) {
        opts?.onError?.("503 unavailable");
        opts?.onEnd?.();
      },
      cancel: vi.fn(),
    };
    const fallback: TextToSpeechProvider = {
      name: "browser-speech-synthesis",
      isAvailable: true,
      speak(_text, opts) {
        opts?.onStart?.();
        opts?.onEnd?.();
      },
      cancel: vi.fn(),
    };

    const manager = new ManagedAudioPlayback(primary, fallback, true);
    await manager.play("Hint message", {
      messageId: "msg-1",
      onStart: () => lifecycle.push("start"),
      onEnd: () => lifecycle.push("end"),
    });
    expect(lifecycle).toEqual(["start", "end"]);
    expect(manager.activeProviderName).toBe("browser-speech-synthesis");

    // Replaying the same messageId is a no-op
    await manager.play("Hint message", {
      messageId: "msg-1",
      onStart: () => lifecycle.push("replay-start"),
      onEnd: () => lifecycle.push("replay-end"),
    });
    expect(lifecycle).toEqual(["start", "end"]);
  });

  it("cancels active playback cleanly on learner interruption and balances onEnd once", async () => {
    let savedOpts: SpeakOptions | undefined;
    const lifecycle: string[] = [];

    const primary: TextToSpeechProvider = {
      name: "elevenlabs",
      isAvailable: true,
      speak(_text, opts) {
        savedOpts = opts;
        opts?.onStart?.();
      },
      cancel: vi.fn(),
    };
    const fallback: TextToSpeechProvider = {
      name: "browser-speech-synthesis",
      isAvailable: false,
      speak: vi.fn(),
      cancel: vi.fn(),
    };

    const manager = new ManagedAudioPlayback(primary, fallback, true);
    await manager.play("Long explanation", {
      messageId: "msg-2",
      onStart: () => lifecycle.push("start"),
      onEnd: () => lifecycle.push("end"),
    });
    expect(manager.isPlaying).toBe(true);

    manager.cancel();
    expect(manager.isPlaying).toBe(false);
    expect(primary.cancel).toHaveBeenCalled();
    // Late onEnd from underlying audio after cancel does not double-fire
    savedOpts?.onEnd?.();
    expect(lifecycle).toEqual(["start", "end"]);
  });

  it("ElevenLabsTTS revokes object URLs on cancel", async () => {
    const revokeSpy = vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => undefined);
    const createSpy = vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:mock-audio");

    const fakeAudio = {
      onplay: null as (() => void) | null,
      onended: null as (() => void) | null,
      onerror: null as (() => void) | null,
      src: "",
      play: vi.fn(async () => {
        fakeAudio.onplay?.();
      }),
      pause: vi.fn(),
    };

    const tts = new ElevenLabsTTS({
      synthesize: async () => new Blob(["audio"], { type: "audio/mpeg" }),
      createAudio: () => fakeAudio as unknown as HTMLAudioElement,
    });

    const events: string[] = [];
    await tts.speak("Hello", { onStart: () => events.push("start"), onEnd: () => events.push("end") });
    expect(events).toEqual(["start"]);

    tts.cancel();
    expect(fakeAudio.pause).toHaveBeenCalled();
    expect(revokeSpy).toHaveBeenCalledWith("blob:mock-audio");

    createSpy.mockRestore();
    revokeSpy.mockRestore();
  });
});

describe("AudioCapture lifecycle and cleanup", () => {
  const originalMediaDevices = navigator.mediaDevices;
  const originalAudioContext = window.AudioContext;

  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    Object.defineProperty(navigator, "mediaDevices", { value: originalMediaDevices, configurable: true });
    window.AudioContext = originalAudioContext;
  });

  it("stops media tracks and closes AudioContext on stop(), avoiding duplicate mic instances", async () => {
    const trackStop = vi.fn();
    const removeListener = vi.fn();
    const fakeStream = {
      getAudioTracks: () => [{ addEventListener: vi.fn(), removeEventListener: removeListener, stop: trackStop }],
      getTracks: () => [{ addEventListener: vi.fn(), removeEventListener: removeListener, stop: trackStop }],
    };
    const getUserMedia = vi.fn(async () => fakeStream);
    Object.defineProperty(navigator, "mediaDevices", { value: { getUserMedia }, configurable: true });

    const closeCtx = vi.fn(async () => undefined);
    class FakeAudioContext {
      state = "running";
      sampleRate = 48000;
      destination = {};
      createMediaStreamSource = () => ({ connect: vi.fn(), disconnect: vi.fn() });
      createAnalyser = () => ({
        fftSize: 1024,
        frequencyBinCount: 512,
        smoothingTimeConstant: 0.6,
        getFloatTimeDomainData: vi.fn(),
        getByteFrequencyData: vi.fn(),
      });
      close = closeCtx;
    }
    window.AudioContext = FakeAudioContext as unknown as typeof AudioContext;

    const capture = new AudioCapture();
    await capture.start();
    // Second start while active does not open a duplicate mic stream
    await capture.start();
    expect(getUserMedia).toHaveBeenCalledTimes(1);
    expect(capture.isActive).toBe(true);

    await capture.stop();
    expect(trackStop).toHaveBeenCalledTimes(1);
    expect(closeCtx).toHaveBeenCalledTimes(1);
    expect(capture.isActive).toBe(false);
  });
});
