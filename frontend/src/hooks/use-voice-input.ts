"use client";

/**
 * Microphone + VAD + STT in one hook.
 *
 * Emits speech start/end (from the VAD) and transcripts (from the STT
 * adapter). Listening can be suspended while Explanix is speaking so the
 * learner's microphone does not transcribe the TTS output.
 */

import { useCallback, useEffect, useRef, useState } from "react";

import { AudioCapture } from "@/services/voice/audio-capture";
import { EnergyVAD } from "@/services/voice/energy-vad";
import type { SpeechToTextProvider } from "@/services/voice/types";
import { WebSpeechSTT } from "@/services/voice/web-speech-stt";

export interface VoiceInputCallbacks {
  onSpeechStart?: () => void;
  onSpeechEnd?: () => void;
  onPartial?: (text: string) => void;
  onFinal?: (text: string, confidence: number | null) => void;
}

const BAR_COUNT = 28;

export function useVoiceInput(language: string, callbacks: VoiceInputCallbacks) {
  const [active, setActive] = useState(false);
  const [suspended, setSuspended] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [bars, setBars] = useState<number[]>(() => Array(BAR_COUNT).fill(0));
  const [error, setError] = useState<string | null>(null);

  const capture = useRef<AudioCapture | null>(null);
  const vad = useRef(new EnergyVAD());
  const stt = useRef<SpeechToTextProvider | null>(null);
  const frame = useRef<number | null>(null);
  const cb = useRef(callbacks);
  const suspendedRef = useRef(false);
  const activeRef = useRef(false);
  const loopRef = useRef<() => void>(() => undefined);
  useEffect(() => {
    cb.current = callbacks;
  });

  // Created lazily on the client. This hook only runs inside client-only,
  // auth-gated screens, so the availability check never differs from SSR output.
  const [provider] = useState<SpeechToTextProvider>(() => new WebSpeechSTT());
  const sttAvailable = provider.isAvailable;
  const sttProcessesRemotely = provider.processesRemotely;
  useEffect(() => {
    stt.current = provider;
  }, [provider]);

  const loop = useCallback(() => {
    const c = capture.current;
    if (!c) return;
    const level = suspendedRef.current ? 0 : c.level();
    const transition = vad.current.process(level, performance.now());
    if (transition === "speech_start") {
      setSpeaking(true);
      cb.current.onSpeechStart?.();
    } else if (transition === "speech_end") {
      setSpeaking(false);
      cb.current.onSpeechEnd?.();
    }
    setBars(suspendedRef.current ? Array(BAR_COUNT).fill(0) : c.bars(BAR_COUNT));
    frame.current = requestAnimationFrame(loopRef.current);
  }, []);
  useEffect(() => {
    loopRef.current = loop;
  }, [loop]);

  const startStt = useCallback(() => {
    stt.current?.start(language, {
      onPartial: (t) => !suspendedRef.current && cb.current.onPartial?.(t),
      onFinal: (t, conf) => !suspendedRef.current && t && cb.current.onFinal?.(t, conf),
      onError: setError,
    });
  }, [language]);

  const start = useCallback(async () => {
    setError(null);
    if (!AudioCapture.isSupported) {
      setError("This browser can't access a microphone. You can type your explanation instead.");
      return;
    }
    try {
      capture.current = new AudioCapture();
      await capture.current.start();
    } catch {
      capture.current = null;
      setError("Microphone access was blocked. Allow it in your browser, or type instead.");
      return;
    }
    vad.current.reset();
    if (stt.current?.isAvailable) startStt();
    activeRef.current = true;
    setActive(true);
    frame.current = requestAnimationFrame(loop);
  }, [loop, startStt]);

  const stop = useCallback(async () => {
    if (frame.current) cancelAnimationFrame(frame.current);
    frame.current = null;
    stt.current?.stop();
    await capture.current?.stop();
    capture.current = null;
    if (vad.current.speaking) cb.current.onSpeechEnd?.();
    vad.current.reset();
    setSpeaking(false);
    activeRef.current = false;
    setActive(false);
    setBars(Array(BAR_COUNT).fill(0));
  }, []);

  const suspend = useCallback(
    (value: boolean) => {
      suspendedRef.current = value;
      setSuspended(value);
      if (!activeRef.current || !stt.current?.isAvailable) return;
      if (value) stt.current.stop();
      else startStt();
    },
    [startStt],
  );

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
    start,
    stop,
    suspend,
  };
}
