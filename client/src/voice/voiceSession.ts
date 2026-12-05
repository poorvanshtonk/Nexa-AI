import { PollingWakeDetector } from './pollingWakeDetector';
import type { WakeWordDetector } from './wakeWordDetector';
import {
  getSpeechRecognitionCtor,
  type SpeechRecognitionEvent,
  type SpeechRecognitionLike,
  type VoiceStatus,
} from './types';

export interface VoiceSessionOptions {
  getWakePhrase: () => string;
  onCommand: (text: string) => void;
  onStatus: (status: VoiceStatus) => void;
  onError?: (message: string) => void;
  detectorFactory?: (wakePhrase: string) => WakeWordDetector;
  recognitionFactory?: () => SpeechRecognitionLike | null;
  speak?: (text: string, onDone: () => void) => void;
  requiresGesture?: boolean;
  onAwaitingGesture?: (awaiting: boolean) => void;
}

export function stripMarkdownForSpeech(text: string): string {
  return (text || '')
    .replace(/```[\s\S]*?```/g, ' code omitted. ')
    .replace(/[*_`#>~|]/g, '')
    .replace(/\s+/g, ' ')
    .trim();
}

/** Owns the wake → listen → think → speak lifecycle. */
export class VoiceSession {
  private enabled = false;
  private status: VoiceStatus = 'off';
  private detector: WakeWordDetector | null = null;
  private commandRecognition: SpeechRecognitionLike | null = null;
  private commandTranscript = '';
  private speechActive = false;
  private generation = 0;
  private wakeTimer: number | null = null;
  private commandWatchdog: number | null = null;
  private awaitingGesture = false;
  private readonly options: VoiceSessionOptions;

  constructor(options: VoiceSessionOptions) {
    this.options = options;
  }

  getStatus(): VoiceStatus {
    return this.status;
  }

  setEnabled(enabled: boolean): void {
    if (this.enabled === enabled) return;
    this.enabled = enabled;
    if (enabled) this.enterWake();
    else this.stopAll();
  }

  updatePhrase(phrase: string): void {
    if (this.detector?.setPhrase) this.detector.setPhrase(phrase);
  }

  /** Mic button / overlay tap: Safari needs this gesture to open the mic. */
  toggleManual(): void {
    if (!this.enabled) {
      this.options.onError?.('Enable hands-free listening in Settings first.');
      return;
    }
    if (this.awaitingGesture) {
      this.setAwaitingGesture(false);
      this.detector?.stop();
      this.startCommand();
      return;
    }
    if (this.status === 'listening') {
      this.stopCommand();
      this.enterWake();
      return;
    }
    if (this.status === 'speaking') {
      this.cancelSpeech();
      this.enterWake();
      return;
    }
    this.detector?.stop();
    this.startCommand();
  }

  speak(text: string): void {
    if (!this.enabled) return;
    if (!text.trim()) {
      this.enterWake();
      return;
    }
    this.cancelSpeech();
    this.setStatus('speaking');
    const clean = stripMarkdownForSpeech(text);
    const generation = this.generation;
    const onDone = () => {
      if (generation !== this.generation || !this.enabled) return;
      this.speechActive = false;
      // Give the reply 2 seconds to finish before re-arming the wake listener.
      if (this.wakeTimer !== null) window.clearTimeout(this.wakeTimer);
      this.wakeTimer = window.setTimeout(() => {
        this.wakeTimer = null;
        if (this.enabled) this.enterWake();
      }, 2000);
    };

    if (this.options.speak) {
      this.speechActive = true;
      this.options.speak(clean, onDone);
      return;
    }
    if (typeof window === 'undefined' || !('speechSynthesis' in window)) {
      onDone();
      return;
    }
    try {
      window.speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(clean);
      utterance.rate = 1.03;
      utterance.onend = onDone;
      utterance.onerror = onDone;
      this.speechActive = true;
      window.speechSynthesis.speak(utterance);
    } catch {
      onDone();
    }
  }

  dispose(): void {
    this.stopAll();
  }

  private setStatus(status: VoiceStatus): void {
    this.status = status;
    this.options.onStatus(status);
  }

  private setAwaitingGesture(value: boolean): void {
    this.awaitingGesture = value;
    this.options.onAwaitingGesture?.(value);
  }

  private createDetector(): WakeWordDetector {
    if (this.options.detectorFactory) {
      return this.options.detectorFactory(this.options.getWakePhrase());
    }
    return new PollingWakeDetector(
      () => this.handleWake(),
      (message: string) => this.options.onError?.(message),
    );
  }

  private enterWake(): void {
    if (!this.enabled) return;
    this.stopCommand();
    this.setStatus('wake');
    if (!this.detector) this.detector = this.createDetector();
    this.detector.start();
  }

  private handleWake(): void {
    if (!this.enabled) return;
    this.cancelSpeech();
    this.detector?.stop();
    // Safari requires a user gesture before SpeechRecognition can start.
    if (this.options.requiresGesture) {
      this.setAwaitingGesture(true);
      this.setStatus('listening');
      return;
    }
    this.startCommand();
  }

  private startCommand(): void {
    this.setAwaitingGesture(false);
    if (this.wakeTimer !== null) {
      window.clearTimeout(this.wakeTimer);
      this.wakeTimer = null;
    }
    this.stopCommand();
    const Ctor = this.options.recognitionFactory
      ? undefined
      : getSpeechRecognitionCtor();
    const recognition = this.options.recognitionFactory
      ? this.options.recognitionFactory()
      : Ctor
        ? new Ctor()
        : null;

    if (!recognition) {
      this.options.onError?.('Speech recognition is not available in this browser.');
      this.enterWake();
      return;
    }

    const generation = this.generation;
    this.commandTranscript = '';
    recognition.lang = 'en-US';
    recognition.continuous = false;
    recognition.interimResults = true;
    recognition.maxAlternatives = 1;

    recognition.onresult = (event: SpeechRecognitionEvent) => {
      const parts: string[] = [];
      let finalReached = false;
      for (let i = 0; i < event.results.length; i += 1) {
        const result = event.results[i];
        const transcript = result?.[0]?.transcript;
        if (transcript) parts.push(transcript);
        if (result?.isFinal) finalReached = true;
      }
      this.commandTranscript = parts.join(' ').trim();
      // Release the microphone as soon as Chrome reports a final transcript.
      if (finalReached) {
        try {
          recognition.stop();
        } catch {
          // onend will still clean up.
        }
      }
    };

    recognition.onerror = (event) => {
      if (event.error === 'no-speech' || event.error === 'aborted') return;
      this.options.onError?.(`Microphone error: ${event.error}`);
      if (generation === this.generation) this.enterWake();
    };

    recognition.onend = () => {
      if (generation !== this.generation) return;
      if (this.commandWatchdog !== null) {
        window.clearTimeout(this.commandWatchdog);
        this.commandWatchdog = null;
      }
      const text = this.commandTranscript.trim();
      this.commandRecognition = null;
      recognition.onresult = null;
      recognition.onerror = null;
      recognition.onend = null;
      if (text) {
        this.setStatus('thinking');
        this.options.onCommand(text);
      } else {
        this.enterWake();
      }
    };

    try {
      recognition.start();
      this.commandRecognition = recognition;
      this.setStatus('listening');
      this.commandWatchdog = window.setTimeout(() => {
        if (generation !== this.generation || this.commandRecognition !== recognition) return;
        try {
          recognition.abort();
        } catch {
          // Already stopped.
        }
        this.commandRecognition = null;
        this.options.onError?.('Listening timed out. The mic has been closed.');
        this.enterWake();
      }, 15000);
    } catch {
      this.enterWake();
    }
  }

  private stopCommand(): void {
    if (this.commandWatchdog !== null) {
      window.clearTimeout(this.commandWatchdog);
      this.commandWatchdog = null;
    }
    const recognition = this.commandRecognition;
    this.commandRecognition = null;
    if (!recognition) return;
    recognition.onresult = null;
    recognition.onerror = null;
    recognition.onend = null;
    try {
      recognition.abort();
    } catch {
      // Already stopped.
    }
  }

  private cancelSpeech(): void {
    if (!this.speechActive) return;
    this.speechActive = false;
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      try {
        window.speechSynthesis.cancel();
      } catch {
        // Ignore unsupported cancel.
      }
    }
  }

  private stopAll(): void {
    this.generation += 1;
    this.setAwaitingGesture(false);
    if (this.wakeTimer !== null) {
      window.clearTimeout(this.wakeTimer);
      this.wakeTimer = null;
    }
    this.detector?.stop();
    this.detector = null;
    this.stopCommand();
    this.cancelSpeech();
    this.setStatus('off');
  }
}
