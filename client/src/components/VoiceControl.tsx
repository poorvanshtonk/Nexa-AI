import React from 'react';
import MicRoundedIcon from '@mui/icons-material/MicRounded';
import type { VoiceStatus } from '../voice/types';

interface VoiceControlProps {
  status: VoiceStatus;
  enabled: boolean;
  onToggle: () => void;
  wakePhrase?: string;
}

const LABELS: Record<VoiceStatus, string> = {
  off: 'Click to speak (hands-free wake is off)',
  wake: 'Wake listening is active (click to speak now)',
  listening: 'Listening to your command',
  thinking: 'Nexa is thinking',
  speaking: 'Nexa is speaking',
};

const VoiceControl: React.FC<VoiceControlProps> = ({ status, enabled, onToggle, wakePhrase }) => {
  const label = status === 'wake'
    ? `Listening for “${wakePhrase || 'wake word'}” (click to speak now)`
    : status === 'off' && enabled
      ? 'Voice standby — click to speak'
      : LABELS[status];

  return (
  <button
    className={`icon-button voice-control ${status !== 'off' ? 'is-active' : ''} ${status === 'wake' ? 'is-armed' : ''}`}
    type="button"
    onClick={onToggle}
    aria-label={label}
    aria-pressed={status !== 'off'}
    title={label}
  >
    <MicRoundedIcon fontSize="small" />
    {status === 'wake' ? <span className="voice-armed-dot" aria-hidden="true" /> : null}
    {status === 'listening' || status === 'thinking' || status === 'speaking'
      ? <span className="voice-pulse" />
      : null}
  </button>
  );
};

export default VoiceControl;
