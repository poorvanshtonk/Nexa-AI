const STORAGE_KEY = 'nexa-voice-message-ids';

export function getVoiceMessageIds(): Set<string> {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : [];
    return new Set(Array.isArray(parsed) ? parsed.filter((id): id is string => typeof id === 'string') : []);
  } catch {
    return new Set();
  }
}

export function rememberVoiceMessageIds(ids: string[]): Set<string> {
  const current = getVoiceMessageIds();
  ids.filter(Boolean).forEach((id) => current.add(id));
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify([...current]));
  } catch {
    // Non-fatal: voice replies still stay out of view for this session.
  }
  return current;
}
