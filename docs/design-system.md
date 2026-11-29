# Design system

**Concept: "a teacher's desk".** Warm paper, ink, a chalkboard green, and a highlighter yellow. It is calm, literate and tactile. It deliberately avoids the generic SaaS look of gradient purple, glass cards and neon. The product is about *thinking*, so the interface stays quiet and gives silence room.

The tokens live in `frontend/src/app/globals.css` (Tailwind v4 `@theme inline`). shadcn variables are mapped onto the same tokens, so shadcn components inherit the palette.

## Colour

| Token | Hex | Use |
|---|---|---|
| `paper` / `paper-deep` | `#f6f3ec` / darker | Page and sunken backgrounds |
| `surface` | white-warm | Cards |
| `ink` / `ink-soft` / `ink-faint` | `#15191e` → muted | Text hierarchy |
| `line` / `line-strong` | — | Hairlines and borders |
| `chalk` (+`-soft`, `-deep`) | `#1f5c4a` | Primary: actions, listening, completed |
| `marker` (+`-soft`) | `#f3b63f` | Accent: thinking time, consent, highlights |
| `coral` (+`-soft`) | `#d0553a` | Errors, misconceptions, needs revision |
| `sky` (+`-soft`) | `#2f6fb0` | Explanix speaking or assisting |
| `slate` | — | Paused |
| `subject-leaf / ember / ink` | — | Subject accents: Biology, Physics, CS |

**State colours always mean the same thing:**

- chalk = your turn;
- marker = thinking or being asked;
- sky = Explanix is talking;
- slate = paused.

These are defined once, in `constants/learning.ts` (`STATE_META`, `TONE_CLASSES`).

## Typography

| Role | Font | Utility |
|---|---|---|
| Display and headings | **Fraunces** (variable: opsz, SOFT) | `text-display`, `text-h1`, `text-h2`, `text-h3` |
| UI and body | **Instrument Sans** | `text-body-lg`, `text-body`, `text-label`, `text-caption`, `text-eyebrow` |
| Numbers and timers | **JetBrains Mono** | `tabular` |

There are also custom utilities for paper textures:

- `marker` draws a highlighter stroke behind text.
- `ruled` gives notebook lines.
- `paper-grain` adds a subtle grain.

## Spacing, radius and elevation

- Spacing uses the Tailwind 4 px scale. Pages sit in `PageContainer` (`max-w-6xl`, `px-5 sm:px-8`, `py-8 lg:py-12`).
- Radius: cards are `rounded-2xl` or `rounded-3xl`, and controls are `rounded-full` or `rounded-xl`.
- Shadows are soft and warm (`--shadow-sm/md/lg`). There are no hard drop shadows.

## Components (`components/ui`)

- `Button`
  - Variants: primary, secondary, outline, ghost, highlight, danger, link.
  - Sizes: sm, md, lg, xl, icon, icon-sm, icon-lg.
  - Also supports `loading` and `asChild`.
- `Card`: tones default, sunken, ruled, inverse.
- `Segmented`: an accessible radio group with arrow keys and an animated thumb.
- `Input`, `Label`, `Select`, `Switch`, `Slider` (the accessible name is on the thumb), `Tabs`, `Tooltip`, `Dialog`, `Badge`, `Progress`, `Separator`, `Sonner` toasts.
- `feedback.tsx`: `Spinner`, `Skeleton`, `LoadingState`, `EmptyState`, `ErrorState`.
- `Reveal` (a scroll fade-in), `Logo`, `LogoMark`, `Eyebrow`.

Domain components:

- `VoiceOrb` and `Waveform`.
- `StatePill` and `StateHeadline`.
- `ConsentCard`. Both choices carry equal visual weight: "No, I'll try" is never styled as a dismiss action.
- `Transcript` and `ConceptProgressList`.
- `TimingSettings` and `TimingSummary`, shared by Setup and Settings.
- The dashboard parts and the report view.

## Motion

- The library is `motion/react`, wrapped in `<MotionConfig reducedMotion="user">`. A global CSS rule also neutralises transitions under `prefers-reduced-motion`.
- The default easing is `[0.22, 1, 0.36, 1]`. Durations run from 0.2 to 0.35 s for UI and 0.6 s for reveals.
- Motion is functional. The orb breathes while waiting, ripples when Explanix speaks, and the bars follow your voice. Nothing animates just to decorate.

## Accessibility

- Focus is always visible: a `focus-visible` ring on the chalk colour.
- State changes are announced in an `aria-live` region (`StateHeadline`, transcript, save bar).
- Every icon-only button has an `aria-label`.
- Radio groups, sliders and switches use Radix or ARIA semantics.
- The live screen works without a microphone through the typed fallback.
- Colour is never the only signal: states also carry text labels.

## Responsiveness

- The app shell has a sidebar at `lg` and above, and a bottom tab bar below that.
- The live session uses a three-column grid at `lg` (voice, conversation, progress) and stacks below it.
- The setup screen places its summary panel beside the form only at `xl`.
