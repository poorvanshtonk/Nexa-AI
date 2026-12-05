import React from 'react';
import type { VoiceStatus } from '../voice/types';
import '../styles/VoiceOverlay.css';

interface VoiceOverlayProps {
  status: VoiceStatus;
  onCancel: () => void;
  promptTap?: boolean;
}

const LABELS: Partial<Record<VoiceStatus, string>> = {
  listening: 'Listening…',
  thinking: 'Thinking…',
  speaking: 'Speaking…',
};

const VoiceOverlay: React.FC<VoiceOverlayProps> = ({ status, onCancel, promptTap = false }) => {
  if (status === 'off' || status === 'wake') return null;

  const label = promptTap ? 'Tap to speak' : (LABELS[status] ?? 'Listening…');

  return (
    <div className="voice-overlay" onClick={onCancel} role="dialog" aria-label="Nexa voice session">
      <div className={`voice-orb voice-orb-${status}`} aria-hidden="true">
        <div className="voice-orb-glow" />
        <div className="voice-orb-core">
          <span>N</span>
        </div>
      </div>
      <div className="voice-wave" aria-hidden="true">
        <span /><span /><span /><span /><span />
      </div>
      <p className="voice-overlay-label">{label}</p>
      <p className="voice-overlay-hint">{promptTap ? 'Your browser needs one tap before it can listen' : 'Tap to cancel'}</p>
    </div>
  );
};

export default VoiceOverlay;
