import { API_BASE_URL, getStoredToken } from '../api';
import type { WakeWordDetector } from './wakeWordDetector';

interface NativeWakeStatus {
  enabled: boolean;
  available: boolean;
  detected: boolean;
  last_error: string | null;
}

/**
 * Wake signals come from the native listener on the backend, so the browser
 * never holds an always-open microphone. This detector only polls HTTP.
 */
export class PollingWakeDetector implements WakeWordDetector {
  private timer: number | null = null;
  private running = false;
  private readonly url = `${API_BASE_URL}/voice/wake`;
  private readonly onWake: () => void;
  private readonly onError?: (message: string) => void;
  private readonly intervalMs: number;

  constructor(
    onWake: () => void,
    onError?: (message: string) => void,
    intervalMs = 400,
  ) {
    this.onWake = onWake;
    this.onError = onError;
    this.intervalMs = intervalMs;
  }

  isRunning(): boolean {
    return this.running;
  }

  start(): void {
    if (this.running) return;
    this.running = true;
    this.poll();
    this.timer = window.setInterval(() => void this.poll(), this.intervalMs);
  }

  stop(): void {
    this.running = false;
    if (this.timer !== null) {
      window.clearInterval(this.timer);
      this.timer = null;
    }
  }

  private async poll(): Promise<void> {
    if (!this.running) return;
    const token = getStoredToken();
    try {
      const response = await fetch(this.url, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!response.ok) return;
      const payload = (await response.json()) as { data?: NativeWakeStatus };
      const status = payload.data;
      if (!status) return;
      if (status.detected && this.running) {
        this.onWake();
        return;
      }
      if (!status.available && status.last_error) {
        this.onError?.(status.last_error);
      }
    } catch {
      // Polling failures are non-fatal; the next tick retries.
    }
  }
}
