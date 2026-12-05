import React, { useState } from 'react';
import CloseRoundedIcon from '@mui/icons-material/CloseRounded';
import LockOutlinedIcon from '@mui/icons-material/LockOutlined';
import PersonOutlineRoundedIcon from '@mui/icons-material/PersonOutlineRounded';
import MailOutlineRoundedIcon from '@mui/icons-material/MailOutlineRounded';
import LocationOnOutlinedIcon from '@mui/icons-material/LocationOnOutlined';
import { loginUser, registerUser } from '../api';
import type { ProfileData } from '../types/api';
import '../styles/AuthModal.css';

interface AuthModalProps {
  onClose: () => void;
  onSuccess: (user: ProfileData) => void;
  dismissible?: boolean;
}

const AuthModal: React.FC<AuthModalProps> = ({ onClose, onSuccess, dismissible = true }) => {
  const [isRegister, setIsRegister] = useState(false);
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [city, setCity] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);

    try {
      if (isRegister) {
        if (!name.trim()) throw new Error('Please enter your name.');
        if (!email.trim()) throw new Error('Please enter your email.');
        if (password.length < 6) throw new Error('Password must be at least 6 characters.');

        const result = await registerUser({
          name: name.trim(),
          email: email.trim(),
          password,
          city: city.trim() || undefined,
        });
        onSuccess(result.user);
        onClose();
      } else {
        if (!email.trim()) throw new Error('Please enter your email.');
        if (!password) throw new Error('Please enter your password.');

        const result = await loginUser({
          email: email.trim(),
          password,
        });
        onSuccess(result.user);
        onClose();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-overlay" onClick={dismissible ? onClose : undefined} role="dialog" aria-modal="true">
      <div className="auth-modal" onClick={(e) => e.stopPropagation()}>
        {dismissible && (
          <button
            className="icon-button auth-close-btn"
            type="button"
            onClick={onClose}
            aria-label="Close"
          >
            <CloseRoundedIcon fontSize="small" />
          </button>
        )}

        <div className="auth-header">
          <div className="auth-brand-badge">
            <span>N</span>
          </div>
          <h2 className="auth-title">
            {isRegister ? 'Create Nexa Account' : 'Welcome Back to Nexa'}
          </h2>
          <p className="auth-subtitle">
            {isRegister
              ? 'Join to save personal threads, memory, and custom intelligence.'
              : 'Log in to access your persistent conversations and preferences.'}
          </p>
        </div>

        <div className="auth-tabs">
          <button
            type="button"
            className={`auth-tab ${!isRegister ? 'active' : ''}`}
            onClick={() => {
              setIsRegister(false);
              setError(null);
            }}
          >
            Log In
          </button>
          <button
            type="button"
            className={`auth-tab ${isRegister ? 'active' : ''}`}
            onClick={() => {
              setIsRegister(true);
              setError(null);
            }}
          >
            Register
          </button>
        </div>

        {error && <div className="auth-error-banner">{error}</div>}

        <form onSubmit={handleSubmit} className="auth-form">
          {isRegister && (
            <div className="auth-field">
              <label htmlFor="auth-name">Full Name</label>
              <div className="auth-input-wrapper">
                <PersonOutlineRoundedIcon className="field-icon" fontSize="small" />
                <input
                  id="auth-name"
                  type="text"
                  placeholder="e.g. Yash"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  disabled={loading}
                  required
                />
              </div>
            </div>
          )}

          <div className="auth-field">
            <label htmlFor="auth-email">Email Address</label>
            <div className="auth-input-wrapper">
              <MailOutlineRoundedIcon className="field-icon" fontSize="small" />
              <input
                id="auth-email"
                type="email"
                placeholder="you@domain.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                disabled={loading}
                required
              />
            </div>
          </div>

          <div className="auth-field">
            <label htmlFor="auth-password">Password</label>
            <div className="auth-input-wrapper">
              <LockOutlinedIcon className="field-icon" fontSize="small" />
              <input
                id="auth-password"
                type="password"
                placeholder="Minimum 6 characters"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                disabled={loading}
                required
              />
            </div>
          </div>

          {isRegister && (
            <div className="auth-field">
              <label htmlFor="auth-city">City (Optional)</label>
              <div className="auth-input-wrapper">
                <LocationOnOutlinedIcon className="field-icon" fontSize="small" />
                <input
                  id="auth-city"
                  type="text"
                  placeholder="e.g. Mumbai"
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  disabled={loading}
                />
              </div>
            </div>
          )}

          <button type="submit" className="auth-submit-btn" disabled={loading}>
            {loading ? 'Please wait...' : isRegister ? 'Create Account' : 'Sign In'}
          </button>
        </form>

        <div className="auth-footer">
          <span>
            {isRegister ? 'Already have an account?' : "Don't have an account yet?"}
          </span>{' '}
          <button
            type="button"
            className="auth-switch-btn"
            onClick={() => {
              setIsRegister(!isRegister);
              setError(null);
            }}
          >
            {isRegister ? 'Log in' : 'Create one'}
          </button>
        </div>
      </div>
    </div>
  );
};

export default AuthModal;
