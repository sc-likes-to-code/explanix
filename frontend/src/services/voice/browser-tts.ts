import type { SpeakOptions, TextToSpeechProvider } from "./types";

/** Fallback TTS adapter using the browser's speechSynthesis. */
export class BrowserTTS implements TextToSpeechProvider {
  readonly name = "browser-speech-synthesis";

  get isAvailable() {
    return typeof window !== "undefined" && "speechSynthesis" in window;
  }

  speak(text: string, { rate = 1, voiceName, language, onStart, onEnd, onError }: SpeakOptions = {}) {
    if (!this.isAvailable) {
      onEnd?.();
      return;
    }
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.rate = rate;
    if (language) utterance.lang = language;
    if (voiceName) {
      const voice = window.speechSynthesis.getVoices().find((v) => v.name === voiceName);
      if (voice) utterance.voice = voice;
    }
    let finished = false;
    const finish = () => {
      if (finished) return;
      finished = true;
      onEnd?.();
    };
    utterance.onstart = () => onStart?.();
    utterance.onend = finish;
    utterance.onerror = (event) => {
      if (event.error !== "interrupted" && event.error !== "canceled") {
        onError?.(`Browser speech error: ${event.error}`);
      }
      finish();
    };
    window.speechSynthesis.speak(utterance);
  }

  cancel() {
    if (this.isAvailable) window.speechSynthesis.cancel();
  }

  voices(): SpeechSynthesisVoice[] {
    return this.isAvailable ? window.speechSynthesis.getVoices() : [];
  }
}
