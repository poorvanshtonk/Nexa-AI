import { useEffect, useState } from 'react';
import type { LocationData } from '../types/api';
import { getPreferences, updatePreferences } from '../api';
import '../styles/SettingsModal.css';

interface SettingsModalProps {
  theme: 'dark' | 'light';
  onToggleTheme: () => void;
  onClose: () => void;
  location: LocationData | null;
  isDetecting: boolean;
  locationError: string | null;
  onDetectLocation: () => void;
  voiceEnabled: boolean;
  wakePhrase: string;
  onVoiceEnabledChange: (enabled: boolean) => void;
  onWakePhraseChange: (phrase: string) => void;
}

const SettingsModal = ({
  theme,
  onToggleTheme,
  onClose,
  location,
  isDetecting,
  locationError,
  onDetectLocation,
  voiceEnabled,
  wakePhrase,
  onVoiceEnabledChange,
  onWakePhraseChange,
}: SettingsModalProps) => {
  const [language, setLanguage] = useState('en');
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    (async () => {
      try {
        const data = await getPreferences();
        if (!mounted) return;
        const lang = data.preferences?.language;
        if (lang) setLanguage(lang);
      } catch {
        // Preferences endpoint may be unavailable; keep defaults
      }
    })();
    return () => {
      mounted = false;
    };
  }, []);

  const saveLanguage = async (value: string) => {
    setLanguage(value);
    setStatus(null);
    setError(null);
    try {
      await updatePreferences({ language: value });
      setStatus('Language preference saved.');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to save language preference.');
    }
  };

  const handleThemeToggle = () => {
    setStatus(null);
    setError(null);
    onToggleTheme(); // App persists theme preference
    setStatus('Theme preference updated.');
  };

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="settings-modal" onClick={(e) => e.stopPropagation()}>
        <button className="close-btn" onClick={onClose}>✕</button>

        <h2>Settings</h2>

        <div className="settings-section">
          <h3 className="settings-section-title">Appearance</h3>
          <div className="setting-item">
            <span>Theme</span>
            <button onClick={handleThemeToggle} type="button">
              {theme === 'dark' ? 'Switch to Light' : 'Switch to Dark'}
            </button>
          </div>
        </div>

        <div className="settings-section">
          <h3 className="settings-section-title">Personalization</h3>
          <div className="setting-item">
            <span>Language</span>
            <select
              className="setting-select"
              value={language}
              onChange={(e) => void saveLanguage(e.target.value)}
            >
              <option value="en">English</option>
              <option value="es">Spanish</option>
              <option value="hi">Hindi</option>
            </select>
          </div>
        </div>

        <div className="settings-section">
          <h3 className="settings-section-title">Context</h3>
          <div className="setting-item">
            <div className="location-setting-copy">
              <span>Current location</span>
              <small>
                {location
                  ? `${location.label}${location.source === 'nominatim' ? '' : ' (approximate)'}`
                  : 'Not set — Nexa will ask when signing in'}
              </small>
            </div>
            <button onClick={onDetectLocation} disabled={isDetecting} type="button">
              {isDetecting ? 'Detecting…' : 'Use current location'}
            </button>
          </div>
          {locationError && (
            <p className="setting-hint">{locationError}</p>
          )}
          <p className="setting-hint">
            Your city is saved to your profile and used for local answers like weather.
          </p>
        </div>

        <div className="settings-section">
          <h3 className="settings-section-title">Voice</h3>
          <div className="setting-item">
            <div className="location-setting-copy">
              <span>Hands-free listening</span>
              <small>Wake Nexa with your voice, then speak a command.</small>
            </div>
            <label className="voice-switch">
              <input
                type="checkbox"
                checked={voiceEnabled}
                onChange={(event) => onVoiceEnabledChange(event.target.checked)}
                aria-label="Enable hands-free listening"
              />
              <span className="voice-switch-track" />
            </label>
          </div>
          <div className="setting-item">
            <span>Wake phrase</span>
            <select
              className="setting-select"
              value={wakePhrase}
              onChange={(event) => onWakePhraseChange(event.target.value)}
            >
              <option value="hey nexa">Hey Nexa (local engine)</option>
              <option value="nexa">Nexa (local engine)</option>
              <option value="hey alexa">Hey Alexa (local engine)</option>
              <option value="alexa">Alexa (local engine)</option>
              <option value="hey jarvis">Hey Jarvis (browser)</option>
              <option value="computer">Computer (browser)</option>
            </select>
          </div>
          <p className="setting-hint">
            “Hey Nexa” and “Hey Alexa” use the local voice engine when it is enabled
            (VOICE_WAKE_ENABLED=true). After Nexa replies, you can speak a follow-up command;
            two seconds of silence returns to wake-word standby. Turning hands-free off, logging
            out, or closing the tab releases the microphone.
          </p>
        </div>

        {status && <p className="setting-status">{status}</p>}
        {error && <p className="setting-error">{error}</p>}
      </div>
    </div>
  );
};

export default SettingsModal;
