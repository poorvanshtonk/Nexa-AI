import { API_BASE_URL, getStoredToken } from '../api';
import type { WakeWordDetector } from './wakeWordDetector';

interface NativeWakeStatus {
  enabled: boolean;
  available: boolean;
  starting?: boolean;
  detected: boolean;
  capturing_command?: boolean;
  command?: string | null;
  cancelled?: boolean;
  last_error: string | null;
  engine?: string;
  model?: string;
}

export interface PollingWakeDetectorOptions {
  onWake: () => void;
  /** Optional: the server's VAD + Whisper engine also transcribes the command. */
  onCommand?: (text: string) => void;
  /** Optional: wake fired but no command followed (server timed out). */
  onCancelled?: () => void;
  /** Optional: the native engine is disabled or failed to load. */
  onUnavailable?: (message: string | null) => void;
  onError?: (message: string | null) => void;
  intervalMs?: number;
}

export function stopNativeWake(keepalive = false): void {
  const token = getStoredToken();
  if (!token) return;
  try {
    void fetch(`${API_BASE_URL}/voice/wake/stop`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` },
      keepalive,
    });
  } catch {
    // Non-fatal: server watchdog also closes the mic after idle timeout.
  }
}

/**
 * Wake signals and commands come from the native listener on the backend, so
 * the browser never holds an always-open microphone. The backend mic only
 * opens while an authenticated client actively polls and is released as soon
 * as the wake + command cycle ends.
 */
export class PollingWakeDetector implements WakeWordDetector {
  private timer: number | null = null;
  private running = false;
  private inFlight = false;
  private wakeSignalled = false;
  private mode: 'wake' | 'command' = 'wake';
  private lastReportedError: string | null = null;
  private readonly url = `${API_BASE_URL}/voice/wake`;
  private readonly options: PollingWakeDetectorOptions;
  private readonly intervalMs: number;

  constructor(options: PollingWakeDetectorOptions) {
    this.options = options;
    this.intervalMs = options.intervalMs ?? 400;
  }

  isRunning(): boolean {
    return this.running;
  }

  start(): void {
    this.startInMode('wake');
  }

  startCommand(): void {
    this.startInMode('command');
  }

  private startInMode(mode: 'wake' | 'command'): void {
    if (this.running && this.mode === mode) return;
    if (this.running) this.stop();
    this.mode = mode;
    this.running = true;
    this.wakeSignalled = false;
    this.lastReportedError = null;
    void this.poll();
    this.timer = window.setInterval(() => void this.poll(), this.intervalMs);
  }

  stop(releaseServer = true): void {
    const wasRunning = this.running;
    this.running = false;
    this.wakeSignalled = false;
    if (this.timer !== null) {
      window.clearInterval(this.timer);
      this.timer = null;
    }
    if (wasRunning && releaseServer) {
      stopNativeWake();
    }
  }

  private async poll(): Promise<void> {
    if (!this.running || this.inFlight) return;
    this.inFlight = true;
    try {
      const token = getStoredToken();
      if (!token) return;
      const url = this.mode === 'command' ? `${this.url}?mode=command` : this.url;
      const response = await fetch(url, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!response.ok) return;
      const payload = (await response.json()) as { data?: NativeWakeStatus };
      const status = payload.data;
      if (!status || !this.running) return;

      // The engine is disabled, missing deps, or the microphone could not
      // open. Only treat it as unavailable once loading has settled and this
      // poll is not delivering an active wake/command/cancel event.
      const active = Boolean(
        status.detected || status.command || status.cancelled || status.capturing_command
      );
      if (!status.starting && status.enabled === false && !active) {
        this.lastReportedError = null;
        this.stop();
        this.options.onUnavailable?.(status.last_error ?? null);
        return;
      }

      // The server captured the spoken command (possibly in the same breath
      // as "Hey Nexa"), so deliver it directly instead of opening a second mic.
      if (status.command && status.command.trim()) {
        this.lastReportedError = null;
        this.stop(false);
        this.options.onCommand?.(status.command.trim());
        return;
      }

      if (status.cancelled) {
        this.wakeSignalled = false;
        if (this.mode === 'command') this.stop(false);
        this.options.onCancelled?.();
        // Keep polling so the next "Hey Nexa" re-arms the native engine.
      }

      if (status.detected && !this.wakeSignalled) {
        this.wakeSignalled = true;
        this.options.onWake();
      }

      if (status.available) {
        if (this.lastReportedError !== null) {
          this.lastReportedError = null;
          this.options.onError?.(null);
        }
      } else if (status.last_error && status.last_error !== this.lastReportedError) {
        // Surface load progress/errors while the engine is starting.
        this.lastReportedError = status.last_error;
        this.options.onError?.(status.last_error);
      }
    } catch {
      // Polling failures are non-fatal; the next tick retries.
    } finally {
      this.inFlight = false;
    }
  }
}
