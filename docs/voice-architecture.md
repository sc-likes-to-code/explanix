# Voice architecture

Explanix uses a **provider-independent, hybrid voice architecture** with ElevenLabs as the primary voice provider (when configured on the backend) and browser-native speech APIs as automatic fallbacks.

```
microphone ─► AudioCapture (Web Audio AnalyserNode + transient PCM16 tap)
                 ├─► speechBandLevel() + level() ─► AdaptiveSpeechVAD ─► SPEECH_STARTED / SPEECH_ENDED
                 ├─► bars() ────────────────────► VoiceOrb / Waveform visuals
                 └─► PCM16 16 kHz (transient) ──► FallbackSTTProvider
                                                     ├─► ElevenLabsRealtimeSTT (Scribe v2, single-use token)
                                                     └─► WebSpeechSTT (browser fallback)
                                                           └─► partial (UI) / final ─► POST /speech

ASSISTANT_MESSAGE ─► ManagedAudioPlayback
                        ├─► ElevenLabsTTS (POST /api/v1/voice/tts stream)
                        └─► BrowserTTS (speechSynthesis fallback)
                        └─► ASSISTANT_SPEECH_STARTED / _ENDED (CAIE hold + VAD speaking guard)
```

## Provider interfaces

### Frontend (`frontend/src/services/voice/types.ts`)

| Interface | Primary implementation | Fallback / Dev | Notes |
|---|---|---|---|
| `VoiceActivityDetector` | `AdaptiveSpeechVAD` | `EnergyVAD` | Adaptive noise floor + 300–3400 Hz speech-band gating, 120 ms attack, 1000 ms release, speaking guard + 300 ms post-TTS cooldown |
| `SpeechRecognitionProvider` (`SpeechToTextProvider`) | `ElevenLabsRealtimeSTT` | `WebSpeechSTT` (via `FallbackSTTProvider`) | Single-use token from backend `POST /api/v1/voice/stt/token`; automatic fallback on unconfigured/tier/network error |
| `TextToSpeechProvider` | `ElevenLabsTTS` | `BrowserTTS` | Backend-streamed `POST /api/v1/voice/tts` (`audio/mpeg`); automatic fallback on 503/502/playback error |
| `AudioPlaybackManager` | `ManagedAudioPlayback` | — | Coordinates primary/fallback TTS, `isPlaying` state, duplicate-message suppression, and balanced `onStart`/`onEnd` on cancellation |

### Backend (`backend/app/engines/listening/`)

- `listening_engine.py`: `VoiceActivityDetector`, `SpeechToTextProvider` (`SpeechRecognitionProvider`), `TextToSpeechProvider` protocols and `TranscriptBuffer` / `ListeningEngine`.
- `voice_providers.py`: `ElevenLabsTTSProvider`, `ElevenLabsSTTProvider`, `BrowserFallbackTTSProvider`, `BrowserFallbackSTTProvider`, `MockTTSProvider`, `MockSTTProvider`.
- `speaking_clock.py`: `SpeakingClock` (`MAX_SEGMENT_SECONDS = 120`).

## VAD evaluation and design

We evaluated Silero VAD (`@ricky0123/vad-web` + `onnxruntime-web`) against an adaptive speech-band Web Audio VAD (`AdaptiveSpeechVAD`). To avoid shipping ~15 MB of ONNX/WASM runtime assets in the Next.js Turbopack bundle and to maintain zero-dependency deterministic unit testing across all browsers, Task 5 implements `AdaptiveSpeechVAD` behind `VoiceActivityDetector`. The interface remains compatible with dropping in a Silero ONNX adapter later if needed.

`AdaptiveSpeechVAD` enforces:
- **Noise resistance:** tracks ambient noise floor during silence and requires 300–3400 Hz speech-band dominance over broadband energy.
- **Short-pause tolerance:** 1000 ms release hangover prevents mid-explanation pauses from prematurely firing `speech_end`.
- **Duplicate-event guard:** `speech_start` only fires from non-speaking state; `speech_end` only fires from speaking state.
- **No CAIE authority:** VAD never authorizes interventions or changes consent state.

## Audio lifecycle, echo prevention, and interruption

1. **Microphone lifecycle:** `AudioCapture` guards against duplicate streams, attaches `MediaStreamTrack` `ended` listeners, monitors `navigator.permissions` (`microphone`) for revocation, and stops all tracks + disconnects audio nodes + closes `AudioContext` on `stop()` or unmount.
2. **Echo prevention:** While `ManagedAudioPlayback` is active, STT is suspended (preventing self-transcription) and `AdaptiveSpeechVAD.setSpeakingGuard(true)` raises the speech threshold (`2.5×`) and attack window (`260 ms`), followed by a `300 ms` post-TTS cooldown.
3. **Learner interruption (barge-in):** If the learner speaks strongly over Explanix, taps **Interrupt & speak**, or submits typed text while Explanix is speaking:
   - `ManagedAudioPlayback.cancel()` aborts any in-flight `/voice/tts` request and stops audio playback.
   - The interrupted `messageId` remains in `spokenMessageIds` so it is never replayed.
   - `ASSISTANT_SPEECH_ENDED` (`interrupted: true`) is sent over WebSocket to release the CAIE `ASSISTANT_SPEAKING` hold.
   - Microphone STT resumes immediately.

## Multilingual support (English, Hindi, Bengali)

| Language | Codes | STT (`ElevenLabs Scribe` / `WebSpeech`) | TTS (`ElevenLabs` / `BrowserTTS`) |
|---|---|---|---|
| English | `en-US`, `en-GB`, `en-IN` | Supported (`scribe_v2_realtime` `en` / `WebSpeech`) | Supported (`eleven_flash_v2_5` / `BrowserTTS`) |
| Hindi | `hi-IN` | Supported (`scribe_v2_realtime` `hi` / `WebSpeech`) | Supported (`eleven_multilingual_v2` / `BrowserTTS`) |
| Bengali | `bn-IN`, `bn-BD` | Supported (`scribe_v2_realtime` `bn` / `WebSpeech`) | Requires `eleven_v3`/`eleven_v4` for ElevenLabs; falls back to `BrowserTTS` when `eleven_flash_v2_5` or `eleven_multilingual_v2` is configured |

`GET /api/v1/voice/capabilities` reports the live capability matrix to the frontend so unsupported language/model combinations fall back cleanly.

## Environment variables (backend only)

All voice secrets live in `backend/.env` (never `NEXT_PUBLIC_*`):
- `VOICE_TTS_PROVIDER=auto` (`auto` | `elevenlabs` | `browser` | `mock`)
- `VOICE_STT_PROVIDER=auto` (`auto` | `elevenlabs` | `browser` | `mock`)
- `ELEVENLABS_API_KEY=` (never committed)
- `ELEVENLABS_BASE_URL=https://api.elevenlabs.io`
- `ELEVENLABS_TTS_MODEL=eleven_flash_v2_5`
- `ELEVENLABS_TTS_MULTILINGUAL_MODEL=eleven_multilingual_v2`
- `ELEVENLABS_STT_MODEL=scribe_v2_realtime`
- `ELEVENLABS_VOICE_ID=JBFqnCBsd6RMkjVDRZzb`
- `ELEVENLABS_VOICE_ID_HI=` / `ELEVENLABS_VOICE_ID_BN=`
- `ELEVENLABS_TIMEOUT_SECONDS=15`, `ELEVENLABS_MAX_RETRIES=1`
- `RATE_LIMIT_VOICE_PER_MINUTE=60`

## Privacy & Verification status

- **Privacy:** Audio is processed transiently in memory; Explanix never stores audio in any database table or bucket.
- **Offline verification:** Verified with `MockTTSProvider`, `MockSTTProvider`, `httpx.MockTransport`, and Vitest browser/DOM doubles.
- **External API verification:** **Not yet run against the live ElevenLabs API** (no `ELEVENLABS_API_KEY` was supplied during Task 5). Live pronunciation, Scribe WebSocket latency, and subscription-tier permissions must be verified once credentials are added to `backend/.env`.
