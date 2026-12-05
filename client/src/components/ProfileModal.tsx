import React, { useEffect, useState } from 'react';
import { getProfile, updateProfile } from '../api';
import '../styles/ProfileModal.css';

interface ProfileModalProps {
  onClose: () => void;
}

const ProfileModal: React.FC<ProfileModalProps> = ({ onClose }) => {
  const [isEditing, setIsEditing] = useState(false);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [profile, setProfile] = useState({ name: '', city: '' });

  useEffect(() => {
    let mounted = true;
    (async () => {
      try {
        const data = await getProfile();
        if (!mounted) return;
        setProfile({ name: data.name || '', city: data.city || '' });
      } catch (e) {
        if (!mounted) return;
        setError(e instanceof Error ? e.message : 'Failed to load profile.');
      } finally {
        if (mounted) setIsLoading(false);
      }
    })();
    return () => {
      mounted = false;
    };
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSaving(true);
    setError(null);
    setSuccess(null);
    try {
      const updated = await updateProfile({
        name: profile.name.trim(),
        city: profile.city.trim(),
      });
      setProfile({ name: updated.name || '', city: updated.city || '' });
      setIsEditing(false);
      setSuccess('Profile saved to database.');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to save profile.');
    } finally {
      setIsSaving(false);
    }
  };

  const initial = (profile.name || 'N').trim().charAt(0).toUpperCase() || 'N';

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="profile-modal" onClick={(e) => e.stopPropagation()}>
        <button className="close-btn" onClick={onClose} aria-label="Close modal">✕</button>
        <div className="profile-avatar">{initial}</div>

        {isLoading ? (
          <p>Loading profile...</p>
        ) : isEditing ? (
          <form className="edit-form" onSubmit={handleSave}>
            <div className="form-group">
              <label>Full Name</label>
              <input
                type="text"
                value={profile.name}
                onChange={(e) => setProfile({ ...profile, name: e.target.value })}
                required
                maxLength={200}
              />
            </div>
            <div className="form-group">
              <label>City</label>
              <input
                type="text"
                value={profile.city}
                onChange={(e) => setProfile({ ...profile, city: e.target.value })}
                maxLength={200}
              />
            </div>
            {error && <p style={{ color: 'var(--danger)', marginTop: 8 }}>{error}</p>}
            <button type="submit" className="save-btn" disabled={isSaving || !profile.name.trim()}>
              {isSaving ? 'Saving...' : 'Save Changes'}
            </button>
          </form>
        ) : (
          <div className="profile-info">
            <h2>{profile.name || 'Unnamed user'}</h2>
            <p>{profile.city || 'City not set'}</p>
            <p style={{ marginTop: 12, fontSize: 12, color: 'var(--text-muted)' }}>
              Profile data is stored in PostgreSQL via backend APIs.
            </p>
            {error && <p style={{ color: 'var(--danger)', marginTop: 8 }}>{error}</p>}
            {success && <p style={{ color: '#34d399', marginTop: 8 }}>{success}</p>}
            <button
              className="edit-btn"
              onClick={() => {
                setIsEditing(true);
                setSuccess(null);
                setError(null);
              }}
            >
              Edit Profile
            </button>
          </div>
        )}
      </div>
    </div>
  );
};

export default ProfileModal;
