"use client";

import { Clock, Hand, Timer } from "lucide-react";

import { Segmented } from "@/components/ui/segmented";
import { Slider } from "@/components/ui/slider";
import {
  PACE_PRESETS,
  PERMISSION_LIMITS,
  THINKING_INTERVAL_MAX,
  THINKING_INTERVAL_MIN,
  TIMEOUT_BEHAVIORS,
  intervalForPace,
  maxWaitSeconds,
} from "@/constants/learning";
import { formatSeconds } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { LearningPace, LearningTimingSettings, TimeoutBehavior } from "@/types/api";

export type TimingValue = Omit<LearningTimingSettings, "max_wait_seconds">;

const PACES: LearningPace[] = ["quick", "balanced", "patient", "custom"];

/** Reusable controls for pace, thinking interval, permission limit and timeout behaviour. */
export function TimingSettings({ value, onChange }: { value: TimingValue; onChange: (v: TimingValue) => void }) {
  const setPace = (pace: LearningPace) =>
    onChange({ ...value, learning_pace: pace, thinking_interval_seconds: intervalForPace(pace, value.thinking_interval_seconds) });

  return (
    <div className="space-y-8">
      <fieldset>
        <legend className="flex items-center gap-2 text-h3">
          <Clock className="size-4 text-chalk" aria-hidden /> Learning pace
        </legend>
        <p className="mt-1 text-body text-ink-soft">How long Explanix stays quiet before offering anything.</p>
        <Segmented
          className="mt-4"
          size="lg"
          label="Learning pace"
          value={value.learning_pace}
          onChange={setPace}
          options={PACES.map((p) => ({
            value: p,
            label: p === "custom" ? "Custom" : PACE_PRESETS[p].label,
            hint: p === "custom" ? "5–300s" : `${PACE_PRESETS[p].seconds}s`,
          }))}
        />
        <p className="mt-3 text-caption text-ink-faint">
          {value.learning_pace === "custom" ? "Choose any interval between 5 seconds and 5 minutes." : PACE_PRESETS[value.learning_pace].blurb}
        </p>
        {value.learning_pace === "custom" && (
          <div className="mt-5 rounded-2xl bg-paper-deep/70 p-4">
            <div className="flex items-center justify-between">
              <label htmlFor="interval-slider" className="text-label">
                Thinking interval
              </label>
              <span className="tabular text-label text-chalk">{formatSeconds(value.thinking_interval_seconds)}</span>
            </div>
            <Slider
              id="interval-slider"
              className="mt-4"
              min={THINKING_INTERVAL_MIN}
              max={THINKING_INTERVAL_MAX}
              step={5}
              value={[value.thinking_interval_seconds]}
              onValueChange={([v]) => onChange({ ...value, thinking_interval_seconds: v })}
              aria-label="Thinking interval"
              thumbValueText={(v) => `${v} seconds`}
            />
          </div>
        )}
      </fieldset>

      <fieldset>
        <legend className="flex items-center gap-2 text-h3">
          <Hand className="size-4 text-chalk" aria-hidden /> Permission requests
        </legend>
        <p className="mt-1 text-body text-ink-soft">The most times Explanix will ask “would a hint help?” during one pause.</p>
        <Segmented
          className="mt-4 max-w-sm"
          label="Permission request limit"
          value={value.permission_request_limit}
          onChange={(n) => onChange({ ...value, permission_request_limit: n })}
          options={PERMISSION_LIMITS.map((n) => ({ value: n, label: n === 1 ? "Once" : n === 2 ? "Twice" : "3 times" }))}
        />
      </fieldset>

      <fieldset>
        <legend className="flex items-center gap-2 text-h3">
          <Timer className="size-4 text-chalk" aria-hidden /> When the time is up
        </legend>
        <p className="mt-1 text-body text-ink-soft">If you haven&apos;t asked for help by the end, Explanix will…</p>
        <div role="radiogroup" aria-label="Timeout behavior" className="mt-4 grid gap-2.5 sm:grid-cols-3">
          {(Object.keys(TIMEOUT_BEHAVIORS) as TimeoutBehavior[]).map((key) => {
            const selected = value.timeout_behavior === key;
            return (
              <button
                key={key}
                type="button"
                role="radio"
                aria-checked={selected}
                onClick={() => onChange({ ...value, timeout_behavior: key })}
                className={cn(
                  "rounded-2xl border p-4 text-left transition-[border-color,box-shadow]",
                  selected ? "border-chalk bg-chalk-soft/40 ring-4 ring-chalk/10" : "border-line bg-surface hover:border-line-strong",
                )}
              >
                <p className="text-label">{TIMEOUT_BEHAVIORS[key].label}</p>
                <p className="mt-1 text-caption text-ink-soft">{TIMEOUT_BEHAVIORS[key].description}</p>
              </button>
            );
          })}
        </div>
      </fieldset>
    </div>
  );
}

/** Plain-language summary of what the chosen settings mean. */
export function TimingSummary({ value }: { value: TimingValue }) {
  const total = maxWaitSeconds(value.thinking_interval_seconds, value.permission_request_limit);
  const asks = Array.from({ length: value.permission_request_limit }, (_, i) => value.thinking_interval_seconds * (i + 1));
  return (
    <div className="space-y-4">
      <p className="text-body text-ink-soft">
        When you pause, you get <strong className="text-ink">{formatSeconds(value.thinking_interval_seconds)}</strong> of quiet. Then Explanix asks —
        at most <strong className="text-ink">{value.permission_request_limit}×</strong> — whether a hint would help. Stay silent or say no, and it keeps listening until T<sub>max</sub>.
      </p>
      <div className="rounded-2xl bg-paper-deep/70 p-4">
        <div className="relative h-2 rounded-full bg-line">
          <div className="absolute inset-0 rounded-full bg-gradient-to-r from-chalk/70 to-marker" />
          {asks.map((t) => (
            <span key={t} className="absolute top-1/2 size-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-surface bg-marker" style={{ left: `${(t / total) * 100}%` }} />
          ))}
        </div>
        <div className="mt-3 flex justify-between text-caption text-ink-faint">
          <span>pause</span>
          <span className="tabular">
            T<sub>max</sub> = {value.thinking_interval_seconds}s × ({value.permission_request_limit} + 1) = <span className="text-ink">{formatSeconds(total)}</span>
          </span>
        </div>
      </div>
      <p className="text-caption text-ink-faint">
        Then: {TIMEOUT_BEHAVIORS[value.timeout_behavior].label.toLowerCase()}. Saying “help me” works at any moment.
      </p>
    </div>
  );
}
