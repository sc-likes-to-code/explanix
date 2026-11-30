"use client";

/**
 * Microphone + Adaptive VAD + Provider-independent STT in one hook.
 *
 * Emits speech start/end (from AdaptiveSpeechVAD) and transcripts (from
 * ElevenLabs Scribe Realtime with WebSpeechSTT fallback). Coordinates with TTS
 * playback for echo prevention and learner barge-in interruption.
 */

import { useCallback, useEffect, useRef, useState } from "react";

import { AdaptiveSpeechVAD } from "@/services/voice/adaptive-vad";
import { AudioCapture } from "@/services/voice/audio-capture";
import { ElevenLabsRealtimeSTT, FallbackSTTProvider } from "@/services/voice/elevenlabs-stt";
import type { SpeechToTextProvider } from "@/services/voice/types";
import { WebSpeechSTT } from "@/services/voice/web-speech-stt";

export interface VoiceInputCallbacks {
  onSpeechStart?: () => void;
  onSpeechEnd?: () => void;
  onPartial?: (text: string) => void;
  onFinal?: (text: string, confidence: number | null) => void;
  /** Fired when strong learner speech is detected while Explanix is speaking. */
  onInterrupt?: () => void;
}

export interface VoiceInputOptions {
  /** Prefer server-backed ElevenLabs Scribe Realtime STT when configured. */
  preferServerStt?: boolean;
}

const BAR_COUNT = 28;

export function useVoiceInput(
  language: string,
  callbacks: VoiceInputCallbacks,
  options: VoiceInputOptions = {},
) {
  const { preferServerStt = false } = options;
  const [active, setActive] = useState(false);
  const [suspended, setSuspended] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [bars, setBars] = useState<number[]>(() => Array(BAR_COUNT).fill(0));
  const [error, setError] = useState<string | null>(null);
  const [sttAvailable] = useState(() => {
    const webSpeech = new WebSpeechSTT();
    const hasWs = typeof window !== "undefined" && typeof WebSocket !== "undefined";
    return webSpeech.isAvailable || (preferServerStt && hasWs);
  });
  const [sttProcessesRemotely] = useState(true);
  const [sttProviderName, setSttProviderName] = useState<string>(preferServerStt ? "elevenlabs-scribe" : "web-speech");

  const capture = useRef<AudioCapture | null>(null);
  const vad = useRef(new AdaptiveSpeechVAD());
  const stt = useRef<FallbackSTTProvider | null>(null);
  const frame = useRef<number | null>(null);
  const cb = useRef(callbacks);
  const suspendedRef = useRef(false);
  const activeRef = useRef(false);
  const speakingRef = useRef(false);
  const loopRef = useRef<() => void>(() => undefined);
  const languageRef = useRef(language);

  useEffect(() => {
    cb.current = callbacks;
  });

  useEffect(() => {
    const primary = new ElevenLabsRealtimeSTT({
      attachAudioTap: (listener) => capture.current?.setPcmListener(listener),
    });
    const fallback = new WebSpeechSTT();
    const next = new FallbackSTTProvider(primary, fallback, preferServerStt);
    stt.current = next;
    const syncId = setTimeout(() => setSttProviderName(next.name), 0);
    return () => {
      clearTimeout(syncId);
      next.stop();
      stt.current = null;
    };
  }, [preferServerStt]);

  const emitSpeechStart = useCallback(() => {
    if (speakingRef.current) return;
    speakingRef.current = true;
    setSpeaking(true);
    cb.current.onSpeechStart?.();
  }, []);

  const emitSpeechEnd = useCallback(() => {
    if (!speakingRef.current) return;
    speakingRef.current = false;
    setSpeaking(false);
    cb.current.onSpeechEnd?.();
  }, []);

  const loop = useCallback(() => {
    const c = capture.current;
    if (!c) return;
    const now = performance.now();
    const broadband = c.level();
    const speechBand = c.speechBandLevel();
    const transition = vad.current.processBands
      ? vad.current.processBands(speechBand, broadband, now)
      : vad.current.process(broadband, now);

    if (transition === "speech_start") {
      if (suspendedRef.current) {
        // Barge-in: learner spoke strongly over Explanix's TTS.
        cb.current.onInterrupt?.();
      }
      emitSpeechStart();
    } else if (transition === "speech_end") {
      emitSpeechEnd();
    }

    setBars(suspendedRef.current ? Array(BAR_COUNT).fill(0) : c.bars(BAR_COUNT));
    frame.current = requestAnimationFrame(loopRef.current);
  }, [emitSpeechEnd, emitSpeechStart]);

  useEffect(() => {
    loopRef.current = loop;
  }, [loop]);

  const startStt = useCallback(
    (lang: string) => {
      const p: SpeechToTextProvider | null = stt.current;
      if (!p?.isAvailable) return;
      setSttProviderName(p.name);
      void p.start(lang, {
        onPartial: (t) => !suspendedRef.current && cb.current.onPartial?.(t),
        onFinal: (t, conf) => !suspendedRef.current && t && cb.current.onFinal?.(t, conf),
        onStatusChange: () => {
          if (stt.current) setSttProviderName(stt.current.name);
        },
        onError: (msg) => setError(msg),
      });
    },
    [],
  );

  const stop = useCallback(async () => {
    if (frame.current) cancelAnimationFrame(frame.current);
    frame.current = null;
    stt.current?.stop();
    await capture.current?.stop();
    capture.current = null;
    emitSpeechEnd();
    vad.current.reset();
    activeRef.current = false;
    setActive(false);
    setBars(Array(BAR_COUNT).fill(0));
  }, [emitSpeechEnd]);

  const start = useCallback(async () => {
    if (activeRef.current) return;
    setError(null);
    if (!AudioCapture.isSupported) {
      setError("This browser can't access a microphone. You can type your explanation instead.");
      return;
    }
    try {
      const nextCapture = new AudioCapture();
      capture.current = nextCapture;
      await nextCapture.start({
        onTrackEnded: () => {
          setError("Microphone was disconnected or permission was revoked.");
          void stop();
        },
      });
    } catch (err) {
      capture.current = null;
      const isDenied = err instanceof DOMException && (err.name === "NotAllowedError" || err.name === "PermissionDeniedError");
      setError(
        isDenied
          ? "Microphone access was blocked. Allow it in your browser, or type instead."
          : "No working microphone was found. You can type your explanation instead.",
      );
      return;
    }
    vad.current.reset();
    vad.current.setSpeakingGuard?.(suspendedRef.current, performance.now());
    activeRef.current = true;
    setActive(true);
    if (stt.current?.isAvailable && !suspendedRef.current) {
      startStt(languageRef.current);
    }
    frame.current = requestAnimationFrame(loop);
  }, [loop, startStt, stop]);

  const suspend = useCallback(
    (value: boolean) => {
      if (suspendedRef.current === value) return;
      suspendedRef.current = value;
      setSuspended(value);
      vad.current.setSpeakingGuard?.(value, performance.now());
      if (!activeRef.current || !stt.current?.isAvailable) return;
      if (value) {
        stt.current.stop();
      } else {
        startStt(languageRef.current);
      }
    },
    [startStt],
  );

  // Switch STT language seamlessly when learner updates preferred_language.
  useEffect(() => {
    const prev = languageRef.current;
    languageRef.current = language;
    if (prev !== language && activeRef.current && !suspendedRef.current && stt.current?.isAvailable) {
      stt.current.stop();
      startStt(language);
    }
  }, [language, startStt]);

  // Monitor microphone permission revocation via Permissions API where available.
  useEffect(() => {
    if (typeof navigator === "undefined" || !navigator.permissions?.query) return;
    let status: PermissionStatus | null = null;
    let cancelled = false;
    navigator.permissions
      .query({ name: "microphone" as PermissionName })
      .then((perm) => {
        if (cancelled) return;
        status = perm;
        perm.onchange = () => {
          if (perm.state === "denied" && activeRef.current) {
            setError("Microphone permission was revoked.");
            void stop();
          }
        };
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
      if (status) status.onchange = null;
    };
  }, [stop]);

  // Handle network offline/online gracefully without corrupting session state.
  useEffect(() => {
    if (typeof window === "undefined") return;
    const onOffline = () => {
      if (activeRef.current) {
        setError("Network connection lost. Voice transcription paused; you can still type.");
      }
    };
    const onOnline = () => {
      setError((prev) => (prev?.includes("Network connection lost") ? null : prev));
    };
    window.addEventListener("offline", onOffline);
    window.addEventListener("online", onOnline);
    return () => {
      window.removeEventListener("offline", onOffline);
      window.removeEventListener("online", onOnline);
    };
  }, []);

  // Release the microphone when the component unmounts (or its route is hidden).
  useEffect(() => () => void stop(), [stop]);

  return {
    active,
    suspended,
    speaking,
    bars,
    error,
    sttAvailable,
    sttProcessesRemotely,
    sttProviderName,
    start,
    stop,
    suspend,
  };
}
