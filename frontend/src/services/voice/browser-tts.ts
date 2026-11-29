import type { SpeakOptions, TextToSpeechProvider } from "./types";

/** Development TTS adapter using the browser's speechSynthesis. */
export class BrowserTTS implements TextToSpeechProvider {
  readonly name = "browser-speech-synthesis";

  get isAvailable() {
    return typeof window !== "undefined" && "speechSynthesis" in window;
  }

  speak(text: string, { rate = 1, voiceName, language, onStart, onEnd }: SpeakOptions = {}) {
    if (!this.isAvailable) {
      onEnd?.();
      return;
    }
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.rate = rate;
    if (language) utterance.lang = language;
    if (voiceName) {
      const voice = window.speechSynthesis.getVoices().find((v) => v.name === voiceName);
      if (voice) utterance.voice = voice;
    }
    utterance.onstart = () => onStart?.();
    utterance.onend = () => onEnd?.();
    utterance.onerror = () => onEnd?.();
    window.speechSynthesis.speak(utterance);
  }

  cancel() {
    if (this.isAvailable) window.speechSynthesis.cancel();
  }

  voices(): SpeechSynthesisVoice[] {
    return this.isAvailable ? window.speechSynthesis.getVoices() : [];
  }
}
