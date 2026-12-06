"use client";

import { Check, Languages, Volume2 } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";

import { PageContainer, PageHeader } from "@/components/layout/app-shell";
import { TimingSettings, TimingSummary, type TimingValue } from "@/components/learning/timing-settings";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { ErrorState, Skeleton } from "@/components/ui/feedback";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Slider } from "@/components/ui/slider";
import { Switch } from "@/components/ui/switch";
import { useApi } from "@/hooks/use-api";
import { useLeaveGuard } from "@/hooks/use-leave-guard";
import { preferencesEqual } from "@/lib/preferences";
import { ApiError, api, errorMessage } from "@/services/api-client";
import { BrowserTTS } from "@/services/voice/browser-tts";
import type { UserPreferences } from "@/types/api";

const LANGUAGES = [
  { value: "en-US", label: "English (US)" },
  { value: "en-GB", label: "English (UK)" },
  { value: "en-IN", label: "English (India)" },
  { value: "hi-IN", label: "Hindi" },
  { value: "bn-IN", label: "Bengali (India)" },
  { value: "bn-BD", label: "Bengali (Bangladesh)" },
  { value: "es-ES", label: "Spanish" },
  { value: "fr-FR", label: "French" },
  { value: "de-DE", label: "German" },
];
const SYSTEM_VOICE = "__system__";

export function SettingsView() {
  const { data, error, loading, reload } = useApi((signal) => api.getPreferences(signal));
  return (
    <PageContainer className="max-w-4xl">
      <PageHeader eyebrow="Settings" title="Learning preferences" description="Defaults for new sessions. You can still adjust timing before each session." />
      {loading && !data && <Skeleton className="h-[480px]" />}
      {error && <ErrorState title="Couldn't load your preferences" message={errorMessage(error)} onRetry={reload} />}
      {data && <PreferencesForm initial={data} />}
    </PageContainer>
  );
}

function PreferencesForm({ initial }: { initial: UserPreferences }) {
  const [saved, setSaved] = useState(initial);
  const [prefs, setPrefs] = useState(initial);
  const [saving, setSaving] = useState(false);
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [saveFailed, setSaveFailed] = useState(false);
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);

  useEffect(() => {
    const tts = new BrowserTTS();
    if (!tts.isAvailable) return;
    const update = () => setVoices(tts.voices());
    update();
    window.speechSynthesis.addEventListener("voiceschanged", update);
    return () => window.speechSynthesis.removeEventListener("voiceschanged", update);
  }, []);

  // Compared against the last *persisted* values, field by field (see lib/preferences).
  // `initial` comes from the loaded API response, so loading never marks the form dirty.
  const dirty = !preferencesEqual(prefs, saved);
  // A failed save leaves the form dirty, so the bar stays up (with an error
  // message) until a retry succeeds, the change is discarded, or the learner
  // edits the values back to what is saved.
  const showBar = dirty;
  const guard = useLeaveGuard(dirty);

  // While the floating save bar is up, keep keyboard-focused controls from
  // scrolling in underneath it.
  useEffect(() => {
    if (!showBar) return;
    const root = document.documentElement;
    root.style.scrollPaddingBottom = "10rem";
    return () => {
      root.style.scrollPaddingBottom = "";
    };
  }, [showBar]);
  const timing: TimingValue = {
    learning_pace: prefs.learning_pace,
    thinking_interval_seconds: prefs.thinking_interval_seconds,
    permission_request_limit: prefs.permission_request_limit,
    timeout_behavior: prefs.timeout_behavior,
  };
  const languageVoices = useMemo(() => {
    const lang = prefs.preferred_language.split("-")[0];
    return voices.filter((v) => v.lang.toLowerCase().startsWith(lang));
  }, [voices, prefs.preferred_language]);

  async function save() {
    setSaving(true);
    setFieldError(null);
    try {
      const next = await api.putPreferences(prefs);
      setSaved(next);
      setPrefs(next);
      setSaveFailed(false);
      toast.success("Preferences saved");
    } catch (err) {
      setSaveFailed(true);
      if (err instanceof ApiError && err.status === 422) setFieldError(err.message);
      toast.error("Couldn't save preferences", { description: errorMessage(err) });
    } finally {
      setSaving(false);
    }
  }

  const setVoice = (patch: Partial<UserPreferences["voice"]>) => setPrefs({ ...prefs, voice: { ...prefs.voice, ...patch } });

  return (
    <form
      className="space-y-6 pb-28"
      onSubmit={(e) => {
        e.preventDefault();
        void save();
      }}
    >
      <Card className="p-6">
        <h2 className="mb-6 text-h2">Thinking time</h2>
        <TimingSettings value={timing} onChange={(t) => setPrefs({ ...prefs, ...t })} />
        <div className="mt-8 border-t border-line pt-6">
          <TimingSummary value={timing} />
        </div>
      </Card>

      <Card className="p-6">
        <h2 className="mb-6 flex items-center gap-2 text-h2">
          <Languages className="size-5 text-chalk" aria-hidden /> Language
        </h2>
        <div className="max-w-xs space-y-2">
          <Label htmlFor="language">Speaking language</Label>
          <Select value={prefs.preferred_language} onValueChange={(v) => setPrefs({ ...prefs, preferred_language: v, voice: { ...prefs.voice, voice_name: null } })}>
            <SelectTrigger id="language" className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {LANGUAGES.map((l) => (
                <SelectItem key={l.value} value={l.value}>
                  {l.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <p className="text-caption text-ink-faint">Used for transcription and for Explanix&apos;s voice.</p>
        </div>
      </Card>

      <Card className="p-6">
        <h2 className="mb-6 flex items-center gap-2 text-h2">
          <Volume2 className="size-5 text-chalk" aria-hidden /> Voice
        </h2>
        <div className="space-y-6">
          <ToggleRow
            id="tts"
            label="Explanix speaks its replies"
            description="Uses natural voice synthesis when configured, with browser speech fallback. Turn off to read replies instead."
            checked={prefs.voice.tts_enabled}
            onChange={(v) => setVoice({ tts_enabled: v })}
          />
          <ToggleRow
            id="spoken-consent"
            label="Answer permission requests by voice"
            description="Say “yes”, “no” or “wait” instead of tapping. Silence is always treated as no."
            checked={prefs.voice.spoken_consent_enabled}
            onChange={(v) => setVoice({ spoken_consent_enabled: v })}
          />
          <div className="grid gap-6 sm:grid-cols-2">
            <div className="space-y-2">
              <Label htmlFor="voice">Voice</Label>
              <Select value={prefs.voice.voice_name ?? SYSTEM_VOICE} onValueChange={(v) => setVoice({ voice_name: v === SYSTEM_VOICE ? null : v })} disabled={!prefs.voice.tts_enabled}>
                <SelectTrigger id="voice" className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value={SYSTEM_VOICE}>System default</SelectItem>
                  {languageVoices.map((v) => (
                    <SelectItem key={v.name} value={v.name}>
                      {v.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              {voices.length === 0 && <p className="text-caption text-ink-faint">No browser voices available here.</p>}
            </div>
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <Label htmlFor="rate">Speaking rate</Label>
                <span className="tabular text-label text-chalk">{prefs.voice.speech_rate.toFixed(2)}×</span>
              </div>
              <Slider
                id="rate"
                className="pt-3"
                min={0.5}
                max={2}
                step={0.05}
                value={[prefs.voice.speech_rate]}
                onValueChange={([v]) => setVoice({ speech_rate: v })}
                disabled={!prefs.voice.tts_enabled}
                aria-label="Speaking rate"
              />
            </div>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={!prefs.voice.tts_enabled}
            onClick={() =>
              new BrowserTTS().speak("Take your time. I'll only help if you ask.", {
                rate: prefs.voice.speech_rate,
                voiceName: prefs.voice.voice_name ?? undefined,
                language: prefs.preferred_language,
              })
            }
          >
            <Volume2 /> Preview voice
          </Button>
        </div>
      </Card>

      <Card tone="sunken" className="p-6">
        <h2 className="text-h3">Privacy</h2>
        <p className="mt-2 text-body text-ink-soft">
          Microphone audio is analysed in your browser to detect when you are speaking and is never uploaded or stored by Explanix. Only text transcripts are sent
          to the server. Browser transcription may be processed by your browser vendor&apos;s speech service.
        </p>
      </Card>

      {fieldError && (
        <p role="alert" className="text-body text-coral">
          {fieldError}
        </p>
      )}

      <p className="sr-only" aria-live="polite">
        {dirty ? "You have unsaved changes." : ""}
      </p>
      <AnimatePresence>
        {showBar && (
          <motion.div
            key="save-bar"
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 16 }}
            transition={{ duration: 0.18 }}
            className="pointer-events-none fixed inset-x-0 bottom-20 z-30 flex justify-center px-4 lg:bottom-6 lg:pl-[248px]"
          >
            <div className="pointer-events-auto flex items-center gap-3 rounded-full border border-line bg-surface/95 py-2 pr-2 pl-5 shadow-lg backdrop-blur">
              <span className={saveFailed && !saving ? "text-caption text-coral" : "text-caption text-ink-soft"}>
                {saveFailed && !saving ? "Not saved — try again" : "Unsaved changes"}
              </span>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                disabled={saving}
                onClick={() => {
                  setPrefs(saved);
                  setSaveFailed(false);
                  setFieldError(null);
                }}
              >
                Discard
              </Button>
              <Button type="submit" size="sm" loading={saving} disabled={!dirty}>
                <Check /> Save
              </Button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      <Dialog open={guard.pendingHref !== null} onOpenChange={(open) => !open && guard.stay()}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Leave without saving?</DialogTitle>
            <DialogDescription>Your changes to these preferences haven&apos;t been saved. If you leave now, they&apos;ll be lost.</DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={guard.leave}>
              Leave without saving
            </Button>
            <Button type="button" onClick={guard.stay}>
              Stay on this page
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </form>
  );
}

function ToggleRow({ id, label, description, checked, onChange }: { id: string; label: string; description: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <div className="flex items-start justify-between gap-6">
      <div>
        <Label htmlFor={id}>{label}</Label>
        <p className="mt-1 text-caption text-ink-faint">{description}</p>
      </div>
      <Switch id={id} checked={checked} onCheckedChange={onChange} />
    </div>
  );
}
