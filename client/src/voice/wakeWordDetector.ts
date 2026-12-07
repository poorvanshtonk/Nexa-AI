import {
  getSpeechRecognitionCtor,
  type SpeechRecognitionEvent,
  type SpeechRecognitionLike,
} from './types';

export interface WakeWordDetector {
  start(): void;
  startCommand?(): void;
  stop(): void;
  isRunning(): boolean;
  setPhrase?(phrase: string): void;
  armFromGesture?(): void;
}

const escapeRegExp = (value: string): string => value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

export function normalizeSpokenText(text: string): string {
  return (text || '')
    .toLowerCase()
    .replace(/[^a-z0-9\s]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function buildWakeVariants(wakePhrase: string): string[] {
  const target = normalizeSpokenText(wakePhrase);
  if (!target) return [];

  const bare = target.replace(/^(hey|hi|ok|okay|a)\s+/, '');
  const roots = new Set<string>([bare || target]);

  // Common speech-to-text transcriptions of the brand name "Nexa".
  if ((bare || target) === 'nexa') {
    roots.add('neksa');
    roots.add('nexia');
    roots.add('nexaa');
    roots.add('nixa');
    roots.add('nexus');
    roots.add('nexer');
    roots.add('next a');
    roots.add('heenexa');
  }

  const variants = new Set<string>([target]);
  for (const root of roots) {
    variants.add(root);
    variants.add(`hey ${root}`);
    variants.add(`hi ${root}`);
    variants.add(`ok ${root}`);
    variants.add(`okay ${root}`);
    variants.add(`a ${root}`);
  }

  // Match longest phrases first (e.g. "hey nexa" before "nexa").
  return [...variants].filter(Boolean).sort((a, b) => b.length - a.length);
}

/** Match the wake phrase in a live transcript, tolerating prefixes and close variants. */
export function matchesWakePhrase(transcript: string, wakePhrase: string): boolean {
  const spoken = normalizeSpokenText(transcript);
  if (!spoken) return false;

  for (const variant of buildWakeVariants(wakePhrase)) {
    if (new RegExp(`\\b${escapeRegExp(variant)}\\b`).test(spoken)) return true;
  }
  return false;
}

/** Extract any command spoken in the same breath right after the wake phrase. */
export function extractCommandAfterWake(transcript: string, wakePhrase: string): string {
  const spoken = normalizeSpokenText(transcript);
  if (!spoken) return '';

  let bestEnd = -1;
  for (const variant of buildWakeVariants(wakePhrase)) {
    const match = new RegExp(`\\b${escapeRegExp(variant)}\\b`).exec(spoken);
    if (match) {
      const end = match.index + match[0].length;
      if (bestEnd === -1 || match.index < bestEnd) {
        bestEnd = end;
      }
    }
  }
  if (bestEnd === -1) return '';
  return spoken.slice(bestEnd).trim();
}

interface WebSpeechDetectorOptions {
  wakePhrase: string;
  onWake: () => void;
  onCommand?: (text: string) => void;
  onWakeCancelled?: () => void;
  onError?: (message: string | null) => void;
  onNeedsGesture?: (needs: boolean) => void;
  cooldownMs?: number;
  recognitionFactory?: () => SpeechRecognitionLike | null;
}

/**
 * Continuous browser speech recognition that spots any wake phrase ("Hey Nexa",
 * "Nexa", "Computer", etc.) and captures the spoken command inside the SAME
 * recognition session so Safari never blocks a post-wake mic handoff.
 */
export class WebSpeechWakeWordDetector implements WakeWordDetector {
  private recognition: SpeechRecognitionLike | null = null;
  private running = false;
  private needsGesture = false;
  private wakeMatched = false;
  private commandOnly = false;
  private scanStartIndex = 0;
  private capturedCommand = '';
  private lastWakeAt = 0;
  private restartTimer: number | null = null;
  private commandWaitTimer: number | null = null;
  private silenceTimer: number | null = null;
  private wakePhrase: string;

  private readonly onWake: () => void;
  private readonly onCommand?: (text: string) => void;
  private readonly onWakeCancelled?: () => void;
  private readonly onError?: (message: string | null) => void;
  private readonly onNeedsGesture?: (needs: boolean) => void;
  private readonly cooldownMs: number;
  private readonly recognitionFactory: () => SpeechRecognitionLike | null;

  constructor(options: WebSpeechDetectorOptions) {
    this.wakePhrase = options.wakePhrase;
    this.onWake = options.onWake;
    this.onCommand = options.onCommand;
    this.onWakeCancelled = options.onWakeCancelled;
    this.onError = options.onError;
    this.onNeedsGesture = options.onNeedsGesture;
    this.cooldownMs = options.cooldownMs ?? 2500;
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

  armFromGesture(): void {
    if (this.running) return;
    this.start();
  }

  start(): void {
    if (this.running) return;
    this.clearTimers();

    const recognition = this.recognitionFactory();
    if (!recognition) {
      this.onError?.(
        'Wake word detection is not supported in this browser. Try Chrome, Edge, or Safari, or click the mic button.'
      );
      return;
    }

    this.wakeMatched = this.commandOnly;
    this.scanStartIndex = 0;
    this.capturedCommand = '';

    recognition.lang = 'en-US';
    recognition.continuous = true;
    recognition.interimResults = true;
    recognition.maxAlternatives = 1;

    recognition.onresult = (event: SpeechRecognitionEvent) => {
      if (!this.running) return;

      if (!this.wakeMatched) {
        const parts: string[] = [];
        for (let i = this.scanStartIndex; i < event.results.length; i += 1) {
          const transcript = event.results[i]?.[0]?.transcript;
          if (transcript) parts.push(transcript);
        }
        const chunk = parts.join(' ').trim();
        const now = Date.now();
        if (chunk && matchesWakePhrase(chunk, this.wakePhrase) && now - this.lastWakeAt > this.cooldownMs) {
          this.lastWakeAt = now;
          this.wakeMatched = true;
          this.onWake();

          // If this detector owns command capture directly, capture trailing/subsequent words
          // inside the exact same SpeechRecognition session (critical for Safari).
          if (this.onCommand) {
            this.capturedCommand = extractCommandAfterWake(chunk, this.wakePhrase);
            const lastResult = event.results[event.results.length - 1];
            if (this.capturedCommand && lastResult?.isFinal) {
              this.scheduleSilenceSubmit(450);
            } else if (this.capturedCommand) {
              this.scheduleSilenceSubmit(1600);
            } else {
              this.scheduleCommandWaitTimeout();
            }
          }
          return;
        }

        // Advance scanStartIndex past finalized non-wake utterances so old speech
        // doesn't linger in the match window.
        let newStart = this.scanStartIndex;
        while (newStart < event.results.length && event.results[newStart]?.isFinal) {
          newStart += 1;
        }
        this.scanStartIndex = newStart;
        return;
      }

      // Already woken up inside this session: collect everything after the wake phrase.
      if (!this.onCommand) return;
      const parts: string[] = [];
      for (let i = this.scanStartIndex; i < event.results.length; i += 1) {
        const transcript = event.results[i]?.[0]?.transcript;
        if (transcript) parts.push(transcript);
      }
      const chunk = parts.join(' ').trim();
      const command = this.commandOnly
        ? chunk.trim()
        : extractCommandAfterWake(chunk, this.wakePhrase);
      if (command) {
        this.capturedCommand = command;
        this.clearCommandWaitTimer();
        const lastResult = event.results[event.results.length - 1];
        if (lastResult?.isFinal) {
          this.scheduleSilenceSubmit(this.commandOnly ? 2000 : 450);
        } else {
          this.scheduleSilenceSubmit(this.commandOnly ? 2000 : 1600);
        }
      }
    };

    recognition.onerror = (event) => {
      if (!this.running) return;
      if (event.error === 'no-speech' || event.error === 'aborted') return;
      if (event.error === 'not-allowed' || event.error === 'service-not-allowed') {
        this.setNeedsGesture(true);
        this.teardownRecognition(recognition);
        this.running = false;
        return;
      }
      this.onError?.(`Microphone error: ${event.error}`);
    };

    recognition.onend = () => {
      if (!this.running) return;
      if (this.wakeMatched && this.onCommand) {
        this.finalizeCommand();
        return;
      }
      // Browsers end continuous recognition periodically; restart cleanly after a short pause.
      this.restartTimer = window.setTimeout(() => {
        this.restartTimer = null;
        if (!this.running || this.recognition !== recognition) return;
        this.scanStartIndex = 0;
        try {
          recognition.start();
        } catch {
          this.running = false;
          this.teardownRecognition(recognition);
          this.setNeedsGesture(true);
        }
      }, 220);
    };

    try {
      recognition.start();
      this.recognition = recognition;
      this.running = true;
      this.setNeedsGesture(false);
      this.onError?.(null);
      if (this.commandOnly && this.onCommand) this.scheduleCommandWaitTimeout();
    } catch {
      this.teardownRecognition(recognition);
      this.running = false;
      this.setNeedsGesture(true);
    }
  }

  startCommand(): void {
    if (this.running) this.stop();
    this.commandOnly = true;
    this.start();
  }

  stop(): void {
    this.running = false;
    this.wakeMatched = false;
    this.commandOnly = false;
    this.capturedCommand = '';
    this.clearTimers();
    this.setNeedsGesture(false);
    const recognition = this.recognition;
    this.recognition = null;
    if (!recognition) return;
    this.teardownRecognition(recognition);
  }

  private setNeedsGesture(value: boolean): void {
    if (this.needsGesture === value) return;
    this.needsGesture = value;
    this.onNeedsGesture?.(value);
  }

  private clearCommandWaitTimer(): void {
    if (this.commandWaitTimer !== null) {
      window.clearTimeout(this.commandWaitTimer);
      this.commandWaitTimer = null;
    }
  }

  private clearTimers(): void {
    if (this.restartTimer !== null) {
      window.clearTimeout(this.restartTimer);
      this.restartTimer = null;
    }
    this.clearCommandWaitTimer();
    if (this.silenceTimer !== null) {
      window.clearTimeout(this.silenceTimer);
      this.silenceTimer = null;
    }
  }

  private scheduleCommandWaitTimeout(): void {
    this.clearCommandWaitTimer();
    this.commandWaitTimer = window.setTimeout(() => {
      this.commandWaitTimer = null;
      if (!this.running || !this.wakeMatched) return;
      this.finalizeCommand();
    }, 2000);
  }

  private scheduleSilenceSubmit(delayMs: number): void {
    if (this.silenceTimer !== null) {
      window.clearTimeout(this.silenceTimer);
    }
    this.silenceTimer = window.setTimeout(() => {
      this.silenceTimer = null;
      if (!this.running || !this.wakeMatched) return;
      this.finalizeCommand();
    }, delayMs);
  }

  private finalizeCommand(): void {
    const text = this.capturedCommand.trim();
    this.stop();
    if (text && this.onCommand) {
      this.onCommand(text);
    } else {
      this.onWakeCancelled?.();
    }
  }

  private teardownRecognition(recognition: SpeechRecognitionLike): void {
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
