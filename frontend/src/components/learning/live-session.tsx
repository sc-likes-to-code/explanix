"use client";

/**
 * Active learning interface.
 *
 * Data flow:
 *  - initial snapshot via REST, then live events over the WebSocket
 *  - learner speech: VAD start/stop → WS; final transcripts → REST /speech
 *    (the REST response also carries the resulting events; the store
 *    deduplicates them against the WebSocket copies)
 *  - Explanix replies are spoken with TTS while the microphone is suspended;
 *    TTS start/end is reported to the server (ASSISTANT_SPEECH_*), which holds
 *    the learner's thinking time while Explanix is talking
 *
 * The server owns the CAIE state machine and all timers. The client only
 * interpolates countdowns between snapshots for display, and stops
 * interpolating while the timer is held (anyone speaking).
 */

import { AlertTriangle, ArrowLeft, Flag, Keyboard, Mic, MicOff, Pause, Play, Send, Volume2, VolumeX, Wifi, WifiOff } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";

import { ConsentCard } from "@/components/intervention/consent-card";
import { ConceptProgressList } from "@/components/learning/concept-progress";
import { StateHeadline, StatePill } from "@/components/learning/state-indicator";
import { Transcript } from "@/components/learning/transcript";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { ErrorState, LoadingState } from "@/components/ui/feedback";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { VoiceOrb, Waveform } from "@/components/voice/voice-orb";
import { useMediaQuery } from "@/hooks/use-media-query";
import { useVoiceInput } from "@/hooks/use-voice-input";
import { maxWaitSeconds, TIMEOUT_BEHAVIORS } from "@/constants/learning";
import { formatClock, formatSeconds } from "@/lib/format";
import { cn } from "@/lib/utils";
import { api, errorMessage, isNotFound } from "@/services/api-client";
import { LearningSocket, type SocketStatus } from "@/services/learning-socket";
import { ManagedAudioPlayback } from "@/services/voice/audio-playback-manager";
import { BrowserTTS } from "@/services/voice/browser-tts";
import { ElevenLabsTTS } from "@/services/voice/elevenlabs-tts";
import { liveElapsedSeconds } from "@/stores/session-reducer";
import { useSessionStore } from "@/stores/session-store";
import type { ConsentSubmission, PresentationState, UserPreferences, VoiceCapabilitiesResponse } from "@/types/api";

const RECALL_STATES = new Set(["THINKING", "REQUESTING_CONSENT", "WAITING_AGAIN"]);

function useNow(active: boolean, intervalMs = 500) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const t = setInterval(() => setNow(Date.now()), intervalMs);
    return () => clearInterval(t);
  }, [active, intervalMs]);
  return now;
}

export function LiveSession() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();

  const store = useSessionStore();
  const { session, state, messages, consent, misconceptions, aiSpeaking, lastError } = store;
  const { reset, setSnapshot, receive, setAiSpeaking, clearError } = store;

  const [loadError, setLoadError] = useState<unknown>(null);
  const [prefs, setPrefs] = useState<UserPreferences | null>(null);
  const [voiceCaps, setVoiceCaps] = useState<VoiceCapabilitiesResponse | null>(null);
  const [socketStatus, setSocketStatus] = useState<SocketStatus>("idle");
  const [partial, setPartial] = useState("");
  const [typing, setTyping] = useState(false);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [ttsOn, setTtsOn] = useState(true);
  const [ttsProviderName, setTtsProviderName] = useState<string | null>(null);
  const [loadedAt, setLoadedAt] = useState<number | null>(null);

  const socket = useRef<LearningSocket | null>(null);
  const playback = useRef<ManagedAudioPlayback | null>(null);
  const aiSpeakingRef = useRef(false);
  // Set when a snapshot has just been loaded, so the re-sync effect below
  // doesn't fetch that same snapshot again on its first run.
  const justLoadedRef = useRef(false);

  // Explanix's voice output holds the learner's thinking time on the server.
  // Only real changes are reported, so overlapping onstart/onend/cancel
  // callbacks never produce duplicate hold events.
  const markAiSpeaking = useCallback(
    (speaking: boolean, interrupted = false) => {
      setAiSpeaking(speaking);
      if (aiSpeakingRef.current === speaking) return;
      aiSpeakingRef.current = speaking;
      socket.current?.send(
        speaking ? { type: "ASSISTANT_SPEECH_STARTED" } : { type: "ASSISTANT_SPEECH_ENDED", interrupted },
      );
    },
    [setAiSpeaking],
  );

  // ---- initial load --------------------------------------------------------------
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let cancelled = false;
    const manager = new ManagedAudioPlayback(new ElevenLabsTTS(), new BrowserTTS(), false);
    playback.current = manager;
    Promise.all([api.getSession(id), api.getPreferences(), api.voiceCapabilities().catch(() => null)])
      .then(([snapshot, preferences, capabilities]) => {
        if (cancelled) return;
        // Messages already on screen at load time are never read aloud.
        snapshot.messages.forEach((m) => manager.markSpoken(m.id));
        if (capabilities) {
          setVoiceCaps(capabilities);
          manager.setPreferPrimary(capabilities.tts_streaming_supported);
        }
        setSnapshot(snapshot);
        setPrefs(preferences);
        setTtsOn(preferences.voice.tts_enabled);
        justLoadedRef.current = true;
        setLoadedAt(Date.now());
      })
      .catch((err: unknown) => !cancelled && setLoadError(err));
    return () => {
      cancelled = true;
      manager.dispose();
      playback.current = null;
      reset();
    };
  }, [id, attempt, setSnapshot, reset]);

  // ---- realtime channel ----------------------------------------------------------
  useEffect(() => {
    if (!loadedAt) return;
    const s = new LearningSocket(id, { onEvent: (e) => receive([e]), onStatus: setSocketStatus });
    socket.current = s;
    s.connect();
    return () => {
      s.close();
      socket.current = null;
    };
  }, [id, loadedAt, receive]);

  // Re-sync the authoritative snapshot when the state changes, when thinking time
  // is held or released during a recall episode, and periodically while in one.
  const inRecall = state ? RECALL_STATES.has(state) : false;
  const timerHeld = aiSpeaking || Boolean(store.session?.recall?.timer_held);
  const heldInRecall = inRecall && timerHeld;
  useEffect(() => {
    if (!loadedAt || !state || state === "COMPLETED") return;
    let cancelled = false;
    const sync = () =>
      api
        .getSession(id)
        .then((snap) => !cancelled && setSnapshot(snap))
        .catch(() => undefined);
    // A short delay lets a just-sent hold message reach the server first.
    // Right after the initial load the snapshot is already current, so skip it.
    const skipFirst = justLoadedRef.current;
    justLoadedRef.current = false;
    const first = skipFirst ? null : setTimeout(sync, 250);
    const t = inRecall ? setInterval(sync, 4000) : null;
    return () => {
      cancelled = true;
      if (first) clearTimeout(first);
      if (t) clearInterval(t);
    };
  }, [id, loadedAt, state, inRecall, heldInRecall, setSnapshot]);

  // ---- voice ---------------------------------------------------------------------
  const language = prefs?.preferred_language ?? "en-US";
  const suspendRef = useRef<(value: boolean) => void>(() => undefined);

  const interruptAssistant = useCallback(() => {
    if (!aiSpeakingRef.current && !playback.current?.isPlaying) return;
    playback.current?.cancel();
    markAiSpeaking(false, true);
    suspendRef.current(false);
  }, [markAiSpeaking]);

  const submitText = useCallback(
    async (text: string, confidence: number | null = null) => {
      const trimmed = text.trim();
      if (!trimmed) return;
      interruptAssistant();
      setPartial("");
      try {
        const result = await api.submitSpeech(id, { text: trimmed, is_final: true, confidence, language });
        receive(result.events);
        setSnapshot(result.session);
      } catch (err) {
        toast.error("That didn't reach Explanix", { description: errorMessage(err) });
      }
    },
    [id, language, receive, setSnapshot, interruptAssistant],
  );

  const voice = useVoiceInput(
    language,
    {
      onSpeechStart: () => socket.current?.send({ type: "SPEECH_STARTED" }),
      onSpeechEnd: () => socket.current?.send({ type: "SPEECH_ENDED" }),
      onPartial: setPartial,
      onFinal: (text, confidence) => void submitText(text, confidence),
      onInterrupt: interruptAssistant,
    },
    { preferServerStt: Boolean(voiceCaps?.stt_realtime_supported) },
  );
  const { suspend, stop: stopMic } = voice;
  useEffect(() => {
    suspendRef.current = suspend;
  }, [suspend]);

  // Prime the backend silence window as soon as the microphone is turned on so
  // staying silent from the start still counts toward thinking time.
  const silencePrimedRef = useRef(false);
  useEffect(() => {
    if (!voice.active) {
      silencePrimedRef.current = false;
      return;
    }
    if (socketStatus === "open" && !silencePrimedRef.current) {
      silencePrimedRef.current = true;
      if (!voice.speaking) {
        socket.current?.send({ type: "SPEECH_ENDED" });
      }
    }
  }, [voice.active, voice.speaking, socketStatus]);

  // Speak new assistant messages; keep STT suspended while speaking so TTS isn't self-transcribed.
  useEffect(() => {
    const manager = playback.current;
    if (!manager) return;
    const fresh = messages.filter((m) => m.role === "assistant" && !manager.hasSpoken(m.id));
    if (!fresh.length) return;
    fresh.forEach((m) => manager.markSpoken(m.id));
    if (!ttsOn) return;
    const langCaps = voiceCaps?.supported_languages.find((l) => l.code === language);
    const useServerTts = Boolean(voiceCaps?.tts_streaming_supported && (langCaps ? langCaps.tts_supported : true));
    manager.setPreferPrimary(useServerTts);
    const text = fresh.map((m) => m.text).join(" ");
    void manager.play(text, {
      rate: prefs?.voice.speech_rate ?? 1,
      voiceName: prefs?.voice.voice_name ?? undefined,
      language,
      onStart: () => {
        setTtsProviderName(manager.activeProviderName);
        markAiSpeaking(true);
        suspend(true);
      },
      onEnd: () => {
        setTtsProviderName(manager.activeProviderName);
        markAiSpeaking(false);
        suspend(false);
      },
    });
  }, [messages, ttsOn, prefs, language, voiceCaps, markAiSpeaking, suspend]);

  useEffect(() => {
    if (state === "PAUSED" || state === "COMPLETED") {
      playback.current?.cancel();
      markAiSpeaking(false);
      void stopMic();
    }
  }, [state, stopMic, markAiSpeaking]);

  useEffect(() => {
    if (lastError) {
      toast.error(lastError);
      clearError();
    }
  }, [lastError, clearError]);

  // ---- actions -------------------------------------------------------------------
  async function run<T extends { session: Parameters<typeof setSnapshot>[0]; events: Parameters<typeof receive>[0] }>(fn: () => Promise<T>) {
    setBusy(true);
    try {
      const result = await fn();
      receive(result.events);
      setSnapshot(result.session);
      return result;
    } catch (err) {
      toast.error(errorMessage(err));
      return null;
    } finally {
      setBusy(false);
    }
  }

  const sendConsent = (decision: ConsentSubmission["decision"]) => run(() => api.consent(id, { decision, source: "button" }));
  const pause = () => run(() => api.pause(id));
  const resume = () => run(() => api.resume(id));
  async function finish() {
    playback.current?.cancel();
    await stopMic();
    const result = await run(() => api.complete(id));
    if (result) router.push(`/reports/${id}`);
  }

  function toggleTts() {
    if (ttsOn) {
      playback.current?.cancel();
      markAiSpeaking(false);
      suspend(false);
    }
    setTtsOn(!ttsOn);
  }

  // ---- derived display values -------------------------------------------------------
  const wide = useMediaQuery("(min-width: 1024px)", true);
  const latestFromExplanix = useMemo(() => [...messages].reverse().find((m) => m.role === "assistant") ?? null, [messages]);
  const now = useNow(Boolean(session && state !== "COMPLETED" && state !== "PAUSED"));
  const syncedAt = store.recallSyncedAt;
  const presentation: PresentationState | null = state ? (aiSpeaking ? "AI_SPEAKING" : state) : null;

  const sessionElapsed = liveElapsedSeconds(store, now);

  // Thinking time does not run while the learner or Explanix is speaking; the
  // server holds it, so the display must not interpolate through a hold either.
  const heldNow = timerHeld || voice.speaking;
  const waitingForSilence = Boolean(
    voice.active && !heldNow && !inRecall && (state === "LISTENING" || state === "TEACH_BACK"),
  );
  const [silentSince, setSilentSince] = useState<number | null>(null);
  useEffect(() => {
    const id = setTimeout(() => setSilentSince(waitingForSilence ? Date.now() : null), 0);
    return () => clearTimeout(id);
  }, [waitingForSilence]);

  const recallElapsed = useMemo(() => {
    const recall = session?.recall;
    if (recall && syncedAt) {
      return recall.elapsed_seconds + (inRecall && !heldNow ? Math.max(0, (now - syncedAt) / 1000) : 0);
    }
    if (consent) return consent.elapsedAtRequest + (heldNow ? 0 : Math.max(0, (now - consent.receivedAt) / 1000));
    if (waitingForSilence && silentSince !== null) {
      return Math.max(0, (now - silentSince) / 1000);
    }
    return null;
  }, [consent, session?.recall, syncedAt, now, inRecall, heldNow, waitingForSilence, silentSince]);

  if (loadError) {
    return (
      <div className="mx-auto max-w-lg px-6 py-24">
        <ErrorState
          title={isNotFound(loadError) ? "Session not found" : "Couldn't open this session"}
          message={isNotFound(loadError) ? "This session doesn't exist or isn't yours. Start a new one from your dashboard." : errorMessage(loadError)}
          onRetry={
            isNotFound(loadError)
              ? undefined
              : () => {
                  setLoadError(null);
                  setAttempt((a) => a + 1);
                }
          }
        />
        <div className="mt-6 text-center">
          <Button variant="ghost" asChild>
            <Link href="/dashboard">Back to dashboard</Link>
          </Button>
        </div>
      </div>
    );
  }
  if (!session || !presentation || !state) return <LoadingState label="Opening your session…" className="min-h-[70vh]" />;

  const settings = session.settings;
  const maxWait = settings.max_wait_seconds ?? maxWaitSeconds(settings.thinking_interval_seconds, settings.permission_request_limit);
  const current = session.concepts.find((c) => c.is_current);
  const paused = state === "PAUSED";
  const completed = state === "COMPLETED";
  const micBlocked = paused || completed;

  return (
    <div className="flex min-h-dvh flex-col overflow-x-clip bg-paper">
      {/* header */}
      <header className="sticky top-0 z-20 border-b border-line bg-paper/90 backdrop-blur">
        <div className="mx-auto flex max-w-[1400px] items-center gap-3 px-4 py-3 sm:px-6">
          <Button variant="ghost" size="icon-sm" asChild>
            <Link href="/dashboard" aria-label="Leave session (it stays saved)">
              <ArrowLeft />
            </Link>
          </Button>
          <div className="min-w-0 flex-1">
            <p className="truncate text-label">{session.topic_name}</p>
            <p className="truncate text-caption text-ink-faint">
              {session.subject} · {formatSeconds(settings.thinking_interval_seconds)} thinking · asks up to {settings.permission_request_limit}×
            </p>
          </div>
          <ConnectionBadge status={socketStatus} />
          <span className="tabular hidden rounded-full bg-paper-deep px-3 py-1 text-label sm:inline" aria-label="Session time">
            {formatClock(sessionElapsed)}
          </span>
          {!completed &&
            (paused ? (
              <Button size="sm" onClick={resume} loading={busy} aria-label="Resume session">
                <Play /> Resume
              </Button>
            ) : (
              <Button size="sm" variant="secondary" onClick={pause} disabled={busy} aria-label="Pause session">
                <Pause /> <span className="hidden sm:inline">Pause</span>
              </Button>
            ))}
          {/* Ending can't be undone, so it is confirmed; Pause is offered as the alternative. */}
          <Dialog>
            <DialogTrigger asChild>
              <Button size="sm" variant="outline" disabled={busy || completed} aria-label="End session and see report">
                <Flag /> <span className="hidden sm:inline">End &amp; report</span>
              </Button>
            </DialogTrigger>
            <DialogContent>
              <DialogHeader>
                <DialogTitle>End this session?</DialogTitle>
                <DialogDescription>
                  You&apos;ll go to your report. An ended session can&apos;t be resumed — to take a break instead, use Pause.
                </DialogDescription>
              </DialogHeader>
              <DialogFooter>
                <DialogClose asChild>
                  <Button variant="outline">Keep explaining</Button>
                </DialogClose>
                <DialogClose asChild>
                  <Button onClick={() => void finish()}>
                    <Flag /> End &amp; see report
                  </Button>
                </DialogClose>
              </DialogFooter>
            </DialogContent>
          </Dialog>
        </div>
      </header>

      <main className="mx-auto grid w-full max-w-[1400px] flex-1 grid-cols-[minmax(0,1fr)] gap-6 px-4 py-6 sm:px-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)_300px]">
        {/* voice column */}
        {/* Children must not shrink: on short desktop viewports the column scrolls
            instead of squashing the consent card (which clips its own buttons). */}
        <section aria-label="Voice" className="flex min-w-0 flex-col items-center *:shrink-0 lg:sticky lg:top-24 lg:max-h-[calc(100dvh-6.5rem)] lg:self-start lg:overflow-y-auto lg:pr-1">
          {current && (
            <div className="mb-3 w-full rounded-2xl border border-line bg-surface px-5 py-3 text-center lg:mb-4 lg:py-4">
              <p className="text-eyebrow text-chalk">Now explaining</p>
              <p className="mt-1 font-display text-[1.3rem] leading-tight lg:text-[1.45rem]">{current.name}</p>
            </div>
          )}
          <StatePill state={presentation} micOff={!voice.active} className="mb-2" />
          <VoiceOrb
            state={presentation}
            bars={voice.bars}
            micActive={voice.active && !voice.suspended}
            speaking={voice.speaking}
            disabled={micBlocked}
            onToggle={() => (voice.active ? void voice.stop() : void voice.start())}
            size={wide ? 250 : 184}
          />
          <StateHeadline state={presentation} micOff={!voice.active} />

          {/* Mobile: what Explanix last said, right under the controls, so the
              learner never has to scroll to the conversation to follow along. */}
          {latestFromExplanix && !completed && !(consent && state === "REQUESTING_CONSENT") && (
            <a
              href="#conversation"
              className="mt-1 mb-1 block w-full rounded-2xl border-l-2 border-sky/60 bg-surface px-4 py-3 text-left lg:hidden"
              aria-label="Latest from Explanix. Open the full conversation."
            >
              <span className="text-eyebrow text-sky">Explanix said</span>
              <span className="mt-0.5 line-clamp-3 block text-body text-ink-soft">{latestFromExplanix.text}</span>
            </a>
          )}

          {state && state !== "PAUSED" && state !== "COMPLETED" && !consent && (
            <RecallMeter
              elapsed={recallElapsed ?? 0}
              interval={settings.thinking_interval_seconds}
              maxWait={maxWait}
              limit={settings.permission_request_limit}
              held={heldNow}
            />
          )}

          <AnimatePresence>
            {consent && state === "REQUESTING_CONSENT" && (
              <ConsentCard
                key={consent.episodeId + consent.attempt}
                className="mt-4 w-full"
                prompt={consent.prompt}
                attempt={consent.attempt}
                attemptLimit={consent.attemptLimit}
                elapsedSeconds={recallElapsed ?? consent.elapsedAtRequest}
                remainingSeconds={Math.max(0, consent.maxWaitSeconds - (recallElapsed ?? consent.elapsedAtRequest))}
                maxWaitSeconds={consent.maxWaitSeconds}
                spokenConsent={(prefs?.voice.spoken_consent_enabled ?? true) && voice.active}
                busy={busy}
                onYes={() => void sendConsent("yes")}
                onNo={() => void sendConsent("no")}
              />
            )}
          </AnimatePresence>

          {paused && (
            <div className="mt-4 w-full rounded-2xl bg-paper-deep p-5 text-center">
              <p className="text-body text-ink-soft">Session paused. Timers are stopped and nothing is being listened to.</p>
              <Button className="mt-3" onClick={resume} loading={busy}>
                <Play /> Resume session
              </Button>
            </div>
          )}

          <div className="mt-5 flex w-full flex-col items-center gap-3">
            {!micBlocked && (
              <div className="flex flex-wrap items-center justify-center gap-2">
                <Button variant={voice.active ? "secondary" : "primary"} onClick={() => (voice.active ? void voice.stop() : void voice.start())}>
                  {voice.active ? <MicOff /> : <Mic />} {voice.active ? "Stop microphone" : "Start speaking"}
                </Button>
                <Button variant="ghost" onClick={() => setTyping((v) => !v)} aria-pressed={typing}>
                  <Keyboard /> Type instead
                </Button>
                <Tooltip>
                  <TooltipTrigger asChild>
                    <Button variant="ghost" size="icon" onClick={toggleTts} aria-label={ttsOn ? "Mute Explanix's voice" : "Unmute Explanix's voice"}>
                      {ttsOn ? <Volume2 /> : <VolumeX />}
                    </Button>
                  </TooltipTrigger>
                  <TooltipContent>{ttsOn ? "Explanix speaks replies" : "Replies are text only"}</TooltipContent>
                </Tooltip>
                {aiSpeaking && (
                  <Button variant="outline" size="sm" onClick={interruptAssistant}>
                    Interrupt &amp; speak
                  </Button>
                )}
              </div>
            )}
            {voice.active && <Waveform bars={voice.bars} tone={presentation === "AI_SPEAKING" ? "sky" : "chalk"} className="h-8 w-56" />}
            {voice.error && (
              <p role="alert" className="flex items-center gap-1.5 text-caption text-coral">
                <AlertTriangle className="size-3.5" aria-hidden /> {voice.error}
              </p>
            )}
            {voice.active && !voice.sttAvailable && (
              <p className="max-w-sm text-center text-caption text-ink-faint">
                This browser can detect your voice but can&apos;t transcribe it. Thinking-time detection still works — type your explanation below.
              </p>
            )}
            {voice.active && voice.sttAvailable && voice.sttProcessesRemotely && (
              <p className="max-w-sm text-center text-caption text-ink-faint">
                {voice.sttProviderName === "elevenlabs-scribe"
                  ? "Live transcription uses ElevenLabs Scribe; audio is streamed for recognition and never stored by Explanix."
                  : "Transcription uses your browser's speech service as fallback, which may process audio on its servers. Explanix never stores audio."}
                {ttsOn &&
                  (ttsProviderName === "elevenlabs" ||
                  (!ttsProviderName && voiceCaps?.tts_streaming_supported)
                    ? " Replies use ElevenLabs voice."
                    : " Replies use your browser's voice.")}
              </p>
            )}
            <AnimatePresence>
              {(typing || (voice.active && !voice.sttAvailable)) && !micBlocked && (
                <motion.form
                  initial={{ opacity: 0, height: 0 }}
                  animate={{ opacity: 1, height: "auto" }}
                  exit={{ opacity: 0, height: 0 }}
                  className="w-full overflow-hidden"
                  onSubmit={(e) => {
                    e.preventDefault();
                    const text = draft;
                    setDraft("");
                    void submitText(text);
                  }}
                >
                  <label htmlFor="typed-explanation" className="sr-only">
                    Type your explanation
                  </label>
                  <div className="flex items-end gap-2 rounded-2xl border border-line bg-surface p-2 focus-within:border-chalk">
                    <textarea
                      id="typed-explanation"
                      value={draft}
                      onChange={(e) => setDraft(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" && !e.shiftKey) {
                          e.preventDefault();
                          e.currentTarget.form?.requestSubmit();
                        }
                      }}
                      maxLength={4000}
                      rows={2}
                      placeholder="Explain it in your own words… (Enter to send)"
                      className="min-h-12 flex-1 resize-none bg-transparent px-2 py-1.5 text-body outline-none placeholder:text-ink-faint"
                    />
                    <Button type="submit" size="icon" disabled={!draft.trim()} aria-label="Send">
                      <Send />
                    </Button>
                  </div>
                </motion.form>
              )}
            </AnimatePresence>
          </div>
        </section>

        {/* transcript column: fixed heading, independently scrolling message list */}
        <section
          id="conversation"
          aria-label="Transcript"
          className="flex h-[min(62dvh,560px)] min-h-0 scroll-mt-20 flex-col overflow-hidden rounded-3xl border border-line bg-surface lg:sticky lg:top-24 lg:h-[calc(100dvh-7.5rem)] lg:self-start"
        >
          <div className="flex shrink-0 items-center justify-between border-b border-line px-5 py-4 sm:px-6">
            <h2 className="text-h3">Conversation</h2>
            <span className="text-caption text-ink-faint">{messages.filter((m) => m.role === "student").length} of your turns</span>
          </div>
          <Transcript className="flex-1" messages={messages} partial={partial || store.partialTranscript} />
        </section>

        {/* progress column */}
        <aside aria-label="Progress" className="space-y-5 lg:sticky lg:top-24 lg:self-start">
          <div className="rounded-3xl border border-line bg-surface p-5">
            <h2 className="mb-4 text-h3">Concepts</h2>
            <ConceptProgressList concepts={session.concepts} />
          </div>
          {misconceptions.length > 0 && (
            <div className="rounded-3xl border border-coral/30 bg-coral-soft/40 p-5">
              <h2 className="text-h3">Worth a second look</h2>
              <ul className="mt-3 space-y-3">
                {misconceptions.map((m) => (
                  <li key={m.id} className="text-body">
                    <p className="text-ink-soft line-through decoration-coral/60">{m.statement}</p>
                    <p className="mt-1 text-ink">{m.correction}</p>
                  </li>
                ))}
              </ul>
            </div>
          )}
          <div className="rounded-3xl bg-paper-deep/70 p-5 text-caption text-ink-soft">
            <p className="text-label text-ink">How help works here</p>
            <p className="mt-1.5">
              Explanix asks before it helps. After {formatSeconds(settings.thinking_interval_seconds)} of quiet it asks first — at most {settings.permission_request_limit}× per pause (T
              <sub>max</sub> {formatSeconds(maxWait)}). Silence counts as “not yet”; at T<sub>max</sub> it will{" "}
              {TIMEOUT_BEHAVIORS[settings.timeout_behavior].label.toLowerCase()}. Say “help me” any time.
            </p>
          </div>
          {completed && (
            <Button className="w-full" size="lg" asChild>
              <Link href={`/reports/${id}`}>View your report</Link>
            </Button>
          )}
        </aside>
      </main>
    </div>
  );
}

function ConnectionBadge({ status }: { status: SocketStatus }) {
  const live = status === "open";
  const label =
    status === "open" ? "Live" : status === "reconnecting" ? "Reconnecting…" : status === "rejected" ? "Not authorized" : status === "connecting" ? "Connecting…" : "Offline";
  return (
    <span
      className={cn(
        "hidden items-center gap-1.5 rounded-full px-2.5 py-1 text-caption md:inline-flex",
        live ? "bg-chalk-soft/60 text-chalk-deep" : "bg-coral-soft/60 text-coral",
      )}
      role="status"
    >
      {live ? <Wifi className="size-3.5" aria-hidden /> : <WifiOff className="size-3.5" aria-hidden />} {label}
    </span>
  );
}

/** Thinking-time meter: shows where the learner is between checkpoints. */
function RecallMeter({ elapsed, interval, maxWait, limit, held }: { elapsed: number; interval: number; maxWait: number; limit: number; held?: boolean }) {
  const progress = Math.min(1, elapsed / maxWait);
  const nextAsk = elapsed <= 0 ? interval : Math.ceil(elapsed / interval) * interval;
  const untilNext = nextAsk <= limit * interval ? Math.max(0, nextAsk - elapsed) : null;
  return (
    <div className="mt-2 w-full max-w-sm" aria-label="Thinking time">
      <div className="relative h-1.5 rounded-full bg-line">
        <div className="absolute inset-y-0 left-0 rounded-full bg-marker transition-[width] duration-500 ease-linear" style={{ width: `${progress * 100}%` }} />
        {Array.from({ length: limit }, (_, i) => (
          <span key={i} className="absolute top-1/2 size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-paper bg-ink-faint" style={{ left: `${(((i + 1) * interval) / maxWait) * 100}%` }} />
        ))}
      </div>
      <p className="mt-2 text-center text-caption text-ink-faint tabular">
        {formatSeconds(elapsed)} thinking
        {held ? " · Held while speaking" : untilNext !== null && untilNext > 0 ? ` · Explanix will ask in ${formatSeconds(untilNext)}` : ""}
      </p>
    </div>
  );
}
