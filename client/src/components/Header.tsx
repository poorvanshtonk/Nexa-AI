import React from 'react';
import MenuRoundedIcon from '@mui/icons-material/MenuRounded';
import LightModeRoundedIcon from '@mui/icons-material/LightModeRounded';
import DarkModeRoundedIcon from '@mui/icons-material/DarkModeRounded';
import type { ModelInfo } from '../types/api';
import type { VoiceStatus } from '../voice/types';
import VoiceControl from './VoiceControl';
import '../styles/Header.css';

interface HeaderProps {
  isTyping: boolean;
  isSidebarOpen: boolean;
  onMenuClick: () => void;
  conversationTitle?: string | null;
  theme?: 'dark' | 'light';
  onToggleTheme?: () => void;
  models?: ModelInfo[];
  selectedModel?: string;
  locationLabel?: string;
  onModelChange?: (model: string) => void;
  voiceStatus?: VoiceStatus;
  voiceEnabled?: boolean;
  onVoiceToggle?: () => void;
  wakePhrase?: string;
}

const Header: React.FC<HeaderProps> = ({
  isTyping,
  isSidebarOpen,
  onMenuClick,
  conversationTitle,
  theme = 'dark',
  onToggleTheme,
  models = [],
  selectedModel = '',
  locationLabel = '',
  onModelChange,
  voiceStatus = 'off',
  voiceEnabled = false,
  onVoiceToggle,
  wakePhrase = '',
}) => (
  <header className="header">
    <div className="header-left">
      <button
        className={`icon-button menu-button ${isSidebarOpen ? 'hidden-desktop' : ''}`}
        type="button"
        aria-label="Open sidebar"
        onClick={onMenuClick}
      >
        <MenuRoundedIcon fontSize="small" />
      </button>
      <div className="header-titles">
        <h1 className="header-title">
          <span className={`header-presence ${isTyping ? 'is-typing' : ''}`} />
          Nexa
        </h1>
        <p className="header-subtitle">
          {conversationTitle || (locationLabel ? `Near ${locationLabel}` : 'Personal Intelligence Workspace')}
        </p>
      </div>
    </div>

    <div className="header-actions" aria-label="Session status">
      {onModelChange && (
        <label className="model-select-wrap" title="Active local model">
          <span className="model-select-label">Model</span>
          <select
            className="model-select"
            value={selectedModel}
            onChange={(event) => onModelChange(event.target.value)}
            aria-label="Active model"
          >
            {(selectedModel && !models.some((model) => model.name === selectedModel))
              ? <option value={selectedModel}>{selectedModel}</option>
              : null}
            {models.map((model) => (
              <option key={model.model_id ?? model.name} value={model.name}>
                {model.name}
              </option>
            ))}
          </select>
        </label>
      )}

      {onVoiceToggle && (
        <VoiceControl
          status={voiceStatus}
          enabled={voiceEnabled}
          onToggle={onVoiceToggle}
          wakePhrase={wakePhrase}
        />
      )}

      {onToggleTheme && (
        <button
          className="icon-button theme-toggle-btn"
          type="button"
          aria-label="Toggle theme"
          title={theme === 'dark' ? 'Switch to Light Theme' : 'Switch to Dark Theme'}
          onClick={onToggleTheme}
        >
          {theme === 'dark' ? (
            <LightModeRoundedIcon fontSize="small" style={{ color: '#facc15' }} />
          ) : (
            <DarkModeRoundedIcon fontSize="small" style={{ color: '#6366f1' }} />
          )}
        </button>
      )}
    </div>
  </header>
);

export default Header;
