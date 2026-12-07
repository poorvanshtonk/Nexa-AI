import React from 'react';
import CloseRoundedIcon from '@mui/icons-material/CloseRounded';
import MicRoundedIcon from '@mui/icons-material/MicRounded';
import type { VoiceStatus } from '../voice/types';
import '../styles/VoiceOverlay.css';

interface VoiceOverlayProps {
  status: VoiceStatus;
  onCancel: () => void;
  promptTap?: boolean;
  wakePhrase?: string;
}

const STATUS_COPY: Partial<Record<VoiceStatus, { title: string; detail: string }>> = {
  listening: {
    title: 'I’m listening',
    detail: 'Speak naturally. Two seconds of quiet returns to wake-word standby.',
  },
  thinking: {
    title: 'One moment',
    detail: 'Putting the pieces together for you.',
  },
  speaking: {
    title: 'Here’s what I found',
    detail: 'When I’m done, you can ask a follow-up without repeating the wake phrase.',
  },
};

const VoiceOverlay: React.FC<VoiceOverlayProps> = ({
  status,
  onCancel,
  promptTap = false,
  wakePhrase,
}) => {
  if (status === 'off' || status === 'wake') return null;

  const copy = STATUS_COPY[status] ?? {
    title: 'Listening',
    detail: 'Speak naturally. Two seconds of quiet returns to wake-word standby.',
  };
  const phraseLabel = wakePhrase?.trim() || 'Hey Nexa';

  return (
    <div className="voice-overlay">
      <section
        className={`voice-session-card voice-session-${status}`}
        aria-label="Nexa voice session"
        aria-live="polite"
      >
        <header className="voice-session-header">
          <div className="voice-session-brand">
            <span className="voice-brand-mark"><MicRoundedIcon fontSize="small" /></span>
            <span className="voice-brand-copy">
              <strong>Nexa</strong>
              <small>VOICE ASSISTANT</small>
            </span>
          </div>
          <span className="voice-status-pill">
            <span className="voice-status-dot" />
            {status === 'listening' ? 'LIVE' : status}
          </span>
        </header>

        <div className="voice-session-visual" aria-hidden="true">
          <div className="voice-orb">
            <div className="voice-orb-glow" />
            <div className="voice-orb-core">N</div>
          </div>
          <div className="voice-wave">
            <span /><span /><span /><span /><span /><span /><span />
          </div>
        </div>

        <div className="voice-session-message">
          <h2>{promptTap ? 'Ready when you are' : copy.title}</h2>
          <p>
            {promptTap
              ? 'Tap the microphone once to allow voice access.'
              : copy.detail}
          </p>
        </div>

        <footer className="voice-session-footer">
          <span className="voice-wake-hint">Wake phrase · {phraseLabel}</span>
          <button className="voice-session-close" type="button" onClick={onCancel}>
            <CloseRoundedIcon fontSize="small" />
            <span>Close session</span>
          </button>
        </footer>
      </section>
    </div>
  );
};

export default VoiceOverlay;
