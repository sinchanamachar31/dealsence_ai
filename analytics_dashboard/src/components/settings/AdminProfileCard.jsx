import { useEffect, useState } from 'react';
import {
  AVATAR_GRADIENTS,
  getAvatarGradient,
  getInitials,
} from '../../utils/settingsStorage';
import ChartCard from '../ui/ChartCard';
import './AdminProfileCard.css';

const ROLE_OPTIONS = [
  'Platform Admin',
  'Analytics Lead',
  'Marketplace Operations',
  'Growth Manager',
];

export default function AdminProfileCard({ profile, onSave }) {
  const [draft, setDraft] = useState(profile);
  const [error, setError] = useState('');
  const [savedNotice, setSavedNotice] = useState('');

  useEffect(() => {
    setDraft(profile);
  }, [profile]);

  const isDirty =
    draft.name !== profile.name ||
    draft.email !== profile.email ||
    draft.role !== profile.role ||
    draft.avatarTheme !== profile.avatarTheme;

  const handleFieldChange = (field, value) => {
    setDraft((prev) => ({ ...prev, [field]: value }));
    setError('');
    setSavedNotice('');
  };

  const handleCancel = () => {
    setDraft(profile);
    setError('');
    setSavedNotice('');
  };

  const handleSubmit = (event) => {
    event.preventDefault();
    const trimmedName = draft.name.trim();
    const trimmedEmail = draft.email.trim();

    if (!trimmedName) {
      setError('Admin name is required.');
      return;
    }

    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
      setError('Please enter a valid email address.');
      return;
    }

    onSave({
      ...draft,
      name: trimmedName,
      email: trimmedEmail,
    });
    setSavedNotice('Profile changes saved locally.');
  };

  return (
    <ChartCard
      title="Admin Profile"
      subtitle="Manage your administrator display identity and avatar appearance"
    >
      <form className="profile-form" onSubmit={handleSubmit} noValidate>
        <div className="profile-form__avatar-row">
          <span
            className="profile-form__avatar"
            style={{ background: getAvatarGradient(draft.avatarTheme) }}
            aria-hidden="true"
          >
            {getInitials(draft.name)}
          </span>

          <div className="profile-form__avatar-meta">
            <span className="profile-form__avatar-label">
              Profile Avatar Color
            </span>
            <div className="profile-form__swatches">
              {AVATAR_GRADIENTS.map((item) => {
                const isSelected = draft.avatarTheme === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    className={`profile-form__swatch ${
                      isSelected ? 'profile-form__swatch--selected' : ''
                    }`}
                    style={{ background: item.gradient }}
                    onClick={() => handleFieldChange('avatarTheme', item.id)}
                    aria-label={`Select ${item.label} avatar theme`}
                    aria-pressed={isSelected}
                  />
                );
              })}
            </div>
          </div>
        </div>

        <div className="profile-form__grid">
          <label className="profile-form__field">
            <span className="profile-form__label">Admin Name</span>
            <input
              type="text"
              className="profile-form__input"
              value={draft.name}
              onChange={(event) => handleFieldChange('name', event.target.value)}
              placeholder="Enter admin name"
            />
          </label>

          <label className="profile-form__field">
            <span className="profile-form__label">Email Address</span>
            <input
              type="email"
              className="profile-form__input"
              value={draft.email}
              onChange={(event) =>
                handleFieldChange('email', event.target.value)
              }
              placeholder="name@dealsense.example"
            />
          </label>

          <label className="profile-form__field">
            <span className="profile-form__label">Role</span>
            <select
              className="profile-form__input"
              value={draft.role}
              onChange={(event) => handleFieldChange('role', event.target.value)}
            >
              {ROLE_OPTIONS.map((role) => (
                <option key={role} value={role}>
                  {role}
                </option>
              ))}
            </select>
          </label>
        </div>

        {error && (
          <p className="profile-form__feedback profile-form__feedback--error">
            {error}
          </p>
        )}

        {savedNotice && (
          <p className="profile-form__feedback profile-form__feedback--success">
            {savedNotice}
          </p>
        )}

        <div className="profile-form__actions">
          <button
            type="button"
            className="profile-form__btn profile-form__btn--cancel"
            onClick={handleCancel}
            disabled={!isDirty}
          >
            Cancel
          </button>
          <button
            type="submit"
            className="profile-form__btn profile-form__btn--save"
            disabled={!isDirty}
          >
            Save Profile
          </button>
        </div>
      </form>
    </ChartCard>
  );
}
