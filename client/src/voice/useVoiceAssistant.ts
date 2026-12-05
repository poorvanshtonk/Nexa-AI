import { useCallback, useEffect, useRef, useState } from 'react';
import { VoiceSession } from './voiceSession';
import type { VoiceStatus } from './types';

interface UseVoiceAssistantOptions {
  enabled: boolean;
  wakePhrase: string;
  onCommand: (text: string) => void;
}

export interface VoiceAssistant {
  status: VoiceStatus;
  error: string | null;
  awaitingGesture: boolean;
  speak: (text: string) => void;
  toggleManual: () => void;
}

function requiresUserGesture(): boolean {
  if (typeof navigator === 'undefined') return false;
  const ua = navigator.userAgent;
  return /safari/i.test(ua) && !/chrome|chromium|crios|android|edg|fxios/i.test(ua);
}

export function useVoiceAssistant(options: UseVoiceAssistantOptions): VoiceAssistant {
  const [status, setStatus] = useState<VoiceStatus>('off');
  const [error, setError] = useState<string | null>(null);
  const [awaitingGesture, setAwaitingGesture] = useState(false);
  const phraseRef = useRef(options.wakePhrase);
  const commandRef = useRef(options.onCommand);
  phraseRef.current = options.wakePhrase;
  commandRef.current = options.onCommand;

  const sessionRef = useRef<VoiceSession | null>(null);
  if (!sessionRef.current) {
    sessionRef.current = new VoiceSession({
      getWakePhrase: () => phraseRef.current,
      onCommand: (text) => commandRef.current(text),
      onStatus: setStatus,
      onError: setError,
      requiresGesture: requiresUserGesture(),
      onAwaitingGesture: setAwaitingGesture,
    });
  }

  useEffect(() => {
    sessionRef.current?.setEnabled(options.enabled);
  }, [options.enabled]);

  useEffect(() => {
    sessionRef.current?.updatePhrase(options.wakePhrase);
  }, [options.wakePhrase]);

  useEffect(() => () => sessionRef.current?.dispose(), []);

  const speak = useCallback((text: string) => {
    sessionRef.current?.speak(text);
  }, []);

  const toggleManual = useCallback(() => {
    sessionRef.current?.toggleManual();
  }, []);

  return { status, error, awaitingGesture, speak, toggleManual };
}
