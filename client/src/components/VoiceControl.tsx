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
  off: 'Voice is off. Enable hands-free in Settings.',
  wake: 'Listening for the wake word',
  listening: 'Listening to your command',
  thinking: 'Nexa is thinking',
  speaking: 'Nexa is speaking',
};

const VoiceControl: React.FC<VoiceControlProps> = ({ status, enabled, onToggle, wakePhrase }) => {
  const label = status === 'wake'
    ? `Listening for “${wakePhrase || 'wake word'}”`
    : LABELS[status];

  return (
  <button
    className={`icon-button voice-control ${status !== 'off' ? 'is-active' : ''} ${status === 'wake' ? 'is-sleeping' : ''}`}
    type="button"
    onClick={onToggle}
    aria-label={enabled ? label : LABELS.off}
    title={enabled ? label : LABELS.off}
  >
    <MicRoundedIcon fontSize="small" />
    {status === 'listening' || status === 'thinking' || status === 'speaking'
      ? <span className="voice-pulse" />
      : null}
  </button>
  );
};

export default VoiceControl;
