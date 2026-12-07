import { PollingWakeDetector } from './pollingWakeDetector';
import { WebSpeechWakeWordDetector, type WakeWordDetector } from './wakeWordDetector';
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
  onError?: (message: string | null) => void;
  detectorFactory?: (wakePhrase: string) => WakeWordDetector;
  recognitionFactory?: () => SpeechRecognitionLike | null;
  speak?: (text: string, onDone: () => void) => void;
  requiresGesture?: boolean;
  onAwaitingGesture?: (awaiting: boolean) => void;
  onWakeNeedsGesture?: (needs: boolean) => void;
}

export function stripMarkdownForSpeech(text: string): string {
  return (text || '')
    .replace(/```[\s\S]*?```/g, ' code omitted. ')
    .replace(/[*_`#>~|]/g, '')
    .replace(/\s+/g, ' ')
    .trim();
}

function isNativeWakePhrase(phrase: string): boolean {
  const normalized = (phrase || '').trim().toLowerCase();
  return ['hey nexa', 'nexa', 'hey alexa', 'alexa'].includes(normalized);
}

/** Placeholder for phrases no available engine can listen for. */
class UnsupportedWakeDetector implements WakeWordDetector {
  start(): void {
    // Nothing can hear this phrase in the current browser; an error is shown instead.
  }

  stop(): void {
    // No resources to release.
  }

  isRunning(): boolean {
    return false;
  }
}

/** Owns the wake → listen → think → speak lifecycle. */
export class VoiceSession {
  private enabled = false;
  private status: VoiceStatus = 'off';
  private detector: WakeWordDetector | null = null;
  private detectorMode: 'native' | 'speech' | 'custom' | 'unsupported' | null = null;
  private nativeUnavailable = false;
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
    this.options.onError?.(null);
    if (enabled) {
      // Retry the local engine each time hands-free is switched on again.
      this.nativeUnavailable = false;
      if (this.status === 'off') {
        this.enterWake();
      }
      return;
    }

    // Turning hands-free off releases the mic and any in-flight command/TTS.
    this.stopAll();
  }

  armFromGesture(): void {
    if (!this.enabled || this.status !== 'wake') return;
    this.detector?.armFromGesture?.();
  }

  updatePhrase(phrase: string): void {
    const nativeCapable = isNativeWakePhrase(phrase);
    const speechAvailable = !!getSpeechRecognitionCtor();
    let nextMode: 'native' | 'speech' | 'custom' | 'unsupported';
    if (this.options.detectorFactory) {
      nextMode = 'custom';
    } else if (nativeCapable && !this.nativeUnavailable) {
      nextMode = 'native';
    } else if (speechAvailable) {
      nextMode = 'speech';
    } else if (nativeCapable) {
      nextMode = 'native';
    } else {
      nextMode = 'unsupported';
    }

    if (this.detector && this.detectorMode && nextMode !== this.detectorMode) {
      this.detector.stop();
      this.detector = null;
      this.detectorMode = null;
      if (this.enabled && (this.status === 'wake' || this.status === 'off')) {
        this.enterWake();
      }
      return;
    }
    if (this.detector?.setPhrase) this.detector.setPhrase(phrase);
  }

  /** Mic button / overlay tap: works in both hands-free and click-to-talk modes. */
  toggleManual(): void {
    this.options.onError?.(null);
    this.options.onWakeNeedsGesture?.(false);

    if (this.awaitingGesture) {
      this.setAwaitingGesture(false);
      this.detector?.stop();
      this.startCommand(false);
      return;
    }
    if (this.status === 'listening') {
      // Stop either separate command recognition or in-session speech wake capture.
      this.detector?.stop();
      this.stopCommand();
      this.returnToIdle();
      return;
    }
    if (this.status === 'thinking') {
      this.cancelToIdle();
      return;
    }
    if (this.status === 'speaking') {
      this.cancelSpeech();
      this.returnToIdle();
      return;
    }
    this.detector?.stop();
    this.startCommand(false);
  }

  cancelToIdle(): void {
    this.generation += 1;
    this.setAwaitingGesture(false);
    this.detector?.stop();
    this.stopCommand();
    this.cancelSpeech();
    this.returnToIdle();
  }

  speak(text: string): void {
    if (!text.trim()) {
      this.returnToIdle();
      return;
    }
    this.cancelSpeech();
    this.setStatus('speaking');
    const clean = stripMarkdownForSpeech(text);
    const generation = this.generation;
    const onDone = () => {
      if (generation !== this.generation) return;
      this.speechActive = false;
      if (!this.enabled) {
        this.setStatus('off');
        return;
      }
      // Pause briefly before re-arming the wake listener so TTS audio dissipates.
      if (this.wakeTimer !== null) window.clearTimeout(this.wakeTimer);
      this.wakeTimer = window.setTimeout(() => {
        this.wakeTimer = null;
        if (this.enabled) this.beginFollowUp();
      }, 700);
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

  private returnToIdle(): void {
    if (this.enabled) {
      this.enterWake();
    } else {
      this.setStatus('off');
    }
  }

  private beginFollowUp(): void {
    if (!this.enabled) {
      this.setStatus('off');
      return;
    }
    this.setAwaitingGesture(false);
    if (this.detector?.startCommand) {
      this.setStatus('listening');
      this.detector.startCommand();
      return;
    }
    this.enterWake();
  }

  private createDetector(): WakeWordDetector {
    if (this.options.detectorFactory) {
      this.detectorMode = 'custom';
      return this.options.detectorFactory(this.options.getWakePhrase());
    }
    const phrase = this.options.getWakePhrase();
    const nativeCapable = isNativeWakePhrase(phrase);
    if (!nativeCapable && !getSpeechRecognitionCtor()) {
      this.detectorMode = 'unsupported';
      this.options.onError?.(
        `“${phrase}” needs browser speech recognition. Choose “Hey Nexa” to use the local engine.`
      );
      this.setStatus('off');
      return new UnsupportedWakeDetector();
    }
    if (getSpeechRecognitionCtor() && (!nativeCapable || this.nativeUnavailable)) {
      this.detectorMode = 'speech';
      return new WebSpeechWakeWordDetector({
        wakePhrase: phrase,
        onWake: () => {
          if (!this.enabled) return;
          this.cancelSpeech();
          this.setAwaitingGesture(false);
          this.setStatus('listening');
        },
        onCommand: (text) => {
          if (!this.enabled) return;
          this.setStatus('thinking');
          this.options.onCommand(text);
        },
        onWakeCancelled: () => {
          this.returnToIdle();
        },
        onError: (message) => this.options.onError?.(message),
        onNeedsGesture: (needs) => this.options.onWakeNeedsGesture?.(needs),
      });
    }

    // The server-side Silero VAD + faster-whisper engine detects "Hey Nexa"
    // and transcribes the command, so no browser microphone is needed.
    this.detectorMode = 'native';
    return new PollingWakeDetector({
      onWake: () => {
        if (!this.enabled) return;
        this.cancelSpeech();
        this.setAwaitingGesture(false);
        this.setStatus('listening');
      },
      onCommand: (text) => {
        if (!this.enabled) return;
        this.setStatus('thinking');
        this.options.onCommand(text);
      },
      onCancelled: () => {
        if (!this.enabled) return;
        this.returnToIdle();
      },
      onUnavailable: (message) => this.handleNativeUnavailable(message),
      onError: (message) => this.options.onError?.(message),
    });
  }

  private handleNativeUnavailable(message: string | null): void {
    if (this.detectorMode !== 'native') return;
    this.nativeUnavailable = true;
    this.detector = null;
    this.detectorMode = null;

    if (getSpeechRecognitionCtor()) {
      // Browser speech recognition is a working fallback for every phrase,
      // so keep hands-free listening alive instead of alarming the user.
      this.options.onError?.(null);
      if (this.enabled && this.status === 'wake') this.enterWake();
      return;
    }

    this.options.onError?.(
      message || 'Hands-free wake needs the server engine or browser speech recognition.'
    );
    this.setStatus('off');
  }

  private enterWake(): void {
    if (!this.enabled) {
      this.setStatus('off');
      return;
    }
    this.stopCommand();
    this.setAwaitingGesture(false);
    this.setStatus('wake');
    if (!this.detector) this.detector = this.createDetector();
    this.detector.start();
  }

  private startCommand(fromWake: boolean): void {
    this.options.onError?.(null);
    this.setAwaitingGesture(false);
    if (this.wakeTimer !== null) {
      window.clearTimeout(this.wakeTimer);
      this.wakeTimer = null;
    }
    this.cancelSpeech();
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
      this.returnToIdle();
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
      if (finalReached) {
        try {
          recognition.stop();
        } catch {
          // onend will still clean up.
        }
      }
    };

    recognition.onerror = (event) => {
      if (generation !== this.generation) return;
      if (event.error === 'aborted') return;
      if (event.error === 'no-speech') {
        if (!fromWake) {
          this.options.onError?.('No speech heard. Tap the mic and speak clearly.');
        }
        return;
      }
      if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
        this.cleanupRecognition(recognition);
        if (fromWake) {
          this.setAwaitingGesture(true);
          this.setStatus('listening');
          return;
        }
        this.options.onError?.('Microphone permission denied. Allow mic access in your browser settings.');
        this.returnToIdle();
        return;
      }
      this.options.onError?.(`Microphone error: ${event.error}`);
      this.cleanupRecognition(recognition);
      this.returnToIdle();
    };

    recognition.onend = () => {
      if (generation !== this.generation) return;
      if (this.awaitingGesture) return;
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
        this.returnToIdle();
      }
    };

    try {
      recognition.start();
      this.commandRecognition = recognition;
      this.setStatus('listening');
      this.commandWatchdog = window.setTimeout(() => {
        if (generation !== this.generation || this.commandRecognition !== recognition) return;
        this.cleanupRecognition(recognition);
        try {
          recognition.abort();
        } catch {
          // Already stopped.
        }
        this.options.onError?.('Listening timed out. The mic has been closed.');
        this.returnToIdle();
      }, 15000);
    } catch {
      this.cleanupRecognition(recognition);
      if (fromWake || this.options.requiresGesture) {
        this.setAwaitingGesture(true);
        this.setStatus('listening');
        return;
      }
      this.options.onError?.('Could not open the microphone. Check browser mic permissions.');
      this.returnToIdle();
    }
  }

  private cleanupRecognition(recognition: SpeechRecognitionLike): void {
    if (this.commandWatchdog !== null) {
      window.clearTimeout(this.commandWatchdog);
      this.commandWatchdog = null;
    }
    if (this.commandRecognition === recognition) {
      this.commandRecognition = null;
    }
    recognition.onresult = null;
    recognition.onerror = null;
    recognition.onend = null;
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
    this.enabled = false;
    this.generation += 1;
    this.setAwaitingGesture(false);
    this.options.onWakeNeedsGesture?.(false);
    if (this.wakeTimer !== null) {
      window.clearTimeout(this.wakeTimer);
      this.wakeTimer = null;
    }
    this.detector?.stop();
    this.detector = null;
    this.detectorMode = null;
    this.stopCommand();
    this.cancelSpeech();
    this.setStatus('off');
  }
}
