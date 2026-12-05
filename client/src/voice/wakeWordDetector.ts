import {
  getSpeechRecognitionCtor,
  type SpeechRecognitionEvent,
  type SpeechRecognitionLike,
} from './types';

export interface WakeWordDetector {
  start(): void;
  stop(): void;
  isRunning(): boolean;
  setPhrase?(phrase: string): void;
}

const escapeRegExp = (value: string): string => value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

export function normalizeSpokenText(text: string): string {
  return (text || '')
    .toLowerCase()
    .replace(/[^a-z0-9\s]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

/** Match the wake phrase in a live transcript, tolerating "hey/hi/ok" prefixes. */
export function matchesWakePhrase(transcript: string, wakePhrase: string): boolean {
  const spoken = normalizeSpokenText(transcript);
  const target = normalizeSpokenText(wakePhrase);
  if (!spoken || !target) return false;

  const variants = new Set<string>([target]);
  const bare = target.replace(/^(hey|hi|ok|okay)\s+/, '');
  if (bare) {
    variants.add(bare);
    variants.add(`hey ${bare}`);
    variants.add(`hi ${bare}`);
    variants.add(`ok ${bare}`);
  } else {
    variants.add(`hey ${target}`);
  }

  for (const variant of variants) {
    if (!variant) continue;
    if (new RegExp(`\\b${escapeRegExp(variant)}\\b`).test(spoken)) return true;
  }
  return false;
}

interface WebSpeechDetectorOptions {
  wakePhrase: string;
  onWake: () => void;
  onError?: (message: string) => void;
  cooldownMs?: number;
  recognitionFactory?: () => SpeechRecognitionLike | null;
}

/**
 * Keyword spotting over continuous browser speech recognition.
 * This provider can be replaced by an on-device model later without changing
 * any caller: all voice code depends only on the WakeWordDetector interface.
 */
export class WebSpeechWakeWordDetector implements WakeWordDetector {
  private recognition: SpeechRecognitionLike | null = null;
  private running = false;
  private lastWakeAt = 0;
  private wakePhrase: string;

  private readonly onWake: () => void;
  private readonly onError?: (message: string) => void;
  private readonly cooldownMs: number;
  private readonly recognitionFactory: () => SpeechRecognitionLike | null;

  constructor(options: WebSpeechDetectorOptions) {
    this.wakePhrase = options.wakePhrase;
    this.onWake = options.onWake;
    this.onError = options.onError;
    this.cooldownMs = options.cooldownMs ?? 4000;
    this.recognitionFactory =
      options.recognitionFactory ??
      (() => {
        const Ctor = getSpeechRecognitionCtor();
        return Ctor ? new Ctor() : null;
      });
  }

  setPhrase(phrase: string): void {
    this.wakePhrase = phrase;
  }

  isRunning(): boolean {
    return this.running;
  }

  start(): void {
    if (this.running) return;
    const recognition = this.recognitionFactory();
    if (!recognition) {
      this.onError?.(
        'Wake word detection is not supported in this browser. Try Chrome or Edge, or use the mic button.'
      );
      return;
    }

    recognition.lang = 'en-US';
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.maxAlternatives = 1;

    recognition.onresult = (event: SpeechRecognitionEvent) => {
      const parts: string[] = [];
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const result = event.results[i];
        const alternative = result?.[0];
        if (alternative?.transcript) parts.push(alternative.transcript);
      }
      const transcript = parts.join(' ');
      const now = Date.now();
      if (
        transcript &&
        matchesWakePhrase(transcript, this.wakePhrase) &&
        now - this.lastWakeAt > this.cooldownMs
      ) {
        this.lastWakeAt = now;
        this.onWake();
      }
    };

    recognition.onerror = (event) => {
      if (event.error === 'no-speech' || event.error === 'aborted') return;
      this.onError?.(`Microphone error: ${event.error}`);
    };

    recognition.onend = () => {
      // Browsers end continuous recognition periodically; restart while active.
      if (this.running) {
        try {
          recognition.start();
        } catch {
          // A start right after stop can throw; the next frame will retry.
        }
      }
    };

    try {
      recognition.start();
      this.recognition = recognition;
      this.running = true;
    } catch (error) {
      this.onError?.(error instanceof Error ? error.message : 'Could not start microphone.');
    }
  }

  stop(): void {
    this.running = false;
    const recognition = this.recognition;
    this.recognition = null;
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
}
