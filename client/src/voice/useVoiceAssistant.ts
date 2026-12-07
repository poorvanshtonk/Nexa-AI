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
  wakeNeedsGesture: boolean;
  speak: (text: string) => void;
  toggleManual: () => void;
  armFromGesture: () => void;
  cancelToIdle: () => void;
  clearError: () => void;
}

export function useVoiceAssistant(options: UseVoiceAssistantOptions): VoiceAssistant {
  const [status, setStatus] = useState<VoiceStatus>('off');
  const [error, setError] = useState<string | null>(null);
  const [awaitingGesture, setAwaitingGesture] = useState(false);
  const [wakeNeedsGesture, setWakeNeedsGesture] = useState(false);

  const phraseRef = useRef(options.wakePhrase);
  const commandRef = useRef(options.onCommand);
  const enabledRef = useRef(options.enabled);
  const sessionRef = useRef<VoiceSession | null>(null);

  useEffect(() => {
    phraseRef.current = options.wakePhrase;
    sessionRef.current?.updatePhrase(options.wakePhrase);
  }, [options.wakePhrase]);

  useEffect(() => {
    commandRef.current = options.onCommand;
  }, [options.onCommand]);

  useEffect(() => {
    enabledRef.current = options.enabled;
    sessionRef.current?.setEnabled(options.enabled);
  }, [options.enabled]);

  useEffect(() => {
    const session = new VoiceSession({
      getWakePhrase: () => phraseRef.current,
      onCommand: (text) => commandRef.current(text),
      onStatus: setStatus,
      onError: setError,
      onAwaitingGesture: setAwaitingGesture,
      onWakeNeedsGesture: setWakeNeedsGesture,
    });
    sessionRef.current = session;
    session.setEnabled(enabledRef.current);
    session.updatePhrase(phraseRef.current);

    return () => {
      session.dispose();
      sessionRef.current = null;
    };
  }, []);

  // Safari blocks auto-starting SpeechRecognition without a user gesture;
  // arm wake listening on the user's first tap or keypress anywhere in the app.
  useEffect(() => {
    if (!wakeNeedsGesture || !options.enabled) return;
    const handleGesture = () => {
      sessionRef.current?.armFromGesture();
    };
    window.addEventListener('pointerdown', handleGesture, { capture: true, once: true });
    window.addEventListener('keydown', handleGesture, { capture: true, once: true });
    return () => {
      window.removeEventListener('pointerdown', handleGesture, { capture: true });
      window.removeEventListener('keydown', handleGesture, { capture: true });
    };
  }, [wakeNeedsGesture, options.enabled]);

  const speak = useCallback((text: string) => {
    sessionRef.current?.speak(text);
  }, []);

  const toggleManual = useCallback(() => {
    sessionRef.current?.toggleManual();
  }, []);

  const armFromGesture = useCallback(() => {
    sessionRef.current?.armFromGesture();
  }, []);

  const cancelToIdle = useCallback(() => {
    sessionRef.current?.cancelToIdle();
  }, []);

  const clearError = useCallback(() => {
    setError(null);
  }, []);

  return {
    status,
    error,
    awaitingGesture,
    wakeNeedsGesture,
    speak,
    toggleManual,
    armFromGesture,
    cancelToIdle,
    clearError,
  };
}
