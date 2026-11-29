# Voice architecture

The voice layer is **development-grade but real**. It runs entirely on standard browser APIs, behind interfaces, so production providers can replace each part without touching the UI.

```
microphone ─► AudioCapture (Web Audio AnalyserNode, transient)
                 ├─► level() ─► EnergyVAD ─► speech_start / speech_end ─► WS SPEECH_STARTED / SPEECH_ENDED
                 └─► bars()  ─► VoiceOrb / Waveform visuals
Web Speech API (WebSpeechSTT) ─► partial transcript (UI only) / final transcript ─► POST /speech
ASSISTANT_MESSAGE ─► BrowserTTS (speechSynthesis) ─► mic suspended while speaking (no self-transcription)
```

| Interface (`frontend/src/services/voice/types.ts`) | Current implementation | Notes |
|---|---|---|
| `VoiceActivityDetector` | `EnergyVAD`: an RMS threshold, with 120 ms attack and 900 ms release hysteresis | Unit tested. Sensitive to background noise; replace it with a model VAD such as Silero. |
| `SpeechToTextProvider` | `WebSpeechSTT` (`SpeechRecognition` / `webkitSpeechRecognition`) | `processesRemotely = true`: Chrome sends audio to Google's speech service. The UI tells the learner this. It isn't available in Firefox, where the UI falls back to typing. |
| `TextToSpeechProvider` | `BrowserTTS` (`speechSynthesis`) | The voice and rate come from Settings. |

The backend has matching protocols in `engines/listening/listening_engine.py`, ready for server-side streaming STT and TTS (`STT_API_KEY` and `TTS_API_KEY` are reserved for this).

## Privacy

- Audio is processed **transiently** in the browser. `AudioCapture` reads analyser frames for level and visuals only, and nothing is recorded or buffered.
- Explanix never uploads audio. Only text transcripts are sent to the API. No audio is stored in any table or bucket.
- Browser STT may send audio to the browser vendor, and this is disclosed on the session screen and in Settings.
- The microphone is released when the learner stops it, pauses, completes the session, or leaves the page.

## Turn-taking

1. **Learner speaks.** The VAD sends `SPEECH_STARTED`, which keeps the CAIE in `LISTENING`.
2. **Learner stops.** The VAD sends `SPEECH_ENDED`, and the server starts measuring silence. Four seconds of silence opens a recall episode (`THINKING`).
3. **Explanix speaks** a prompt or scaffold. The client shows the `AI_SPEAKING` presentation state and suspends STT and VAD until TTS finishes. Around the utterance it sends `ASSISTANT_SPEECH_STARTED` / `ASSISTANT_SPEECH_ENDED` (`markAiSpeaking` in `live-session.tsx`, sent only on change). The server freezes the CAIE thinking-time clock in between.
4. **Spoken consent.** While `REQUESTING_CONSENT`, a final transcript such as "yes", "no", "wait" or "help me" is interpreted on the server as the consent answer.

**Time accounting.**

- **Explanix speaking is not thinking time.** Holds freeze the episode clock and preserve the remaining time exactly. A stale hold expires after 120 s, and pausing, turning TTS off, completing or disconnecting releases it. This was verified in Chrome: the recall timer stayed at 20.3 s through about 6 s of TTS.
- **The learner speaking is not silent recall** and is held the same way.
- **Speaking time.** Learner speaking time (`SpeakingClock`, `backend/app/engines/listening/speaking_clock.py`) feeds the dashboard's "Minutes explaining". Typed turns add no speaking time.
