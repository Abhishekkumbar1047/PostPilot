import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Eye, EyeOff, KeyRound, LogOut, Sliders } from 'lucide-react';
import { Button } from '../components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../components/ui/Card';
import { Badge, Input, Select } from '../components/ui/FormControls';
import { useAuth } from '../hooks/useAuth';
import { useToast } from '../hooks/useToast';
import { evaluatePasswordStrength } from '../utils/validation';

const LOCAL_PREFS_STORAGE_KEY = 'postpilot_local_writing_prefs';

interface LocalWritingPreferences {
  defaultTone: string;
  preferredLength: string;
  preferEmojis: boolean;
  preferHashtags: boolean;
}

function readLocalPreferences(): LocalWritingPreferences {
  try {
    const raw = window.localStorage.getItem(LOCAL_PREFS_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as Partial<LocalWritingPreferences>;
      return {
        defaultTone: parsed.defaultTone ?? 'professional',
        preferredLength: parsed.preferredLength ?? 'medium',
        preferEmojis: Boolean(parsed.preferEmojis),
        preferHashtags: parsed.preferHashtags ?? true,
      };
    }
  } catch {
    // Fall back to safe defaults if local storage is unavailable or malformed
  }
  return {
    defaultTone: 'professional',
    preferredLength: 'medium',
    preferEmojis: false,
    preferHashtags: true,
  };
}

export const SettingsPage: React.FC = () => {
  const { user, logout } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmNewPassword, setConfirmNewPassword] = useState('');
  const [showPasswords, setShowPasswords] = useState(false);
  const [pwError, setPwError] = useState<string | null>(null);
  const [pwNotice, setPwNotice] = useState<string | null>(null);

  const initialPrefs = readLocalPreferences();
  const [defaultTone, setDefaultTone] = useState(initialPrefs.defaultTone);
  const [preferredLength, setPreferredLength] = useState(initialPrefs.preferredLength);
  const [preferEmojis, setPreferEmojis] = useState(initialPrefs.preferEmojis);
  const [preferHashtags, setPreferHashtags] = useState(initialPrefs.preferHashtags);
  const [prefNotice, setPrefNotice] = useState<string | null>(null);

  const handlePasswordSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    setPwNotice(null);

    if (!currentPassword || !newPassword || !confirmNewPassword) {
      setPwError('All password fields are required.');
      return;
    }
    const strength = evaluatePasswordStrength(newPassword);
    if (!strength.hasMinLength || !strength.hasLetter || !strength.hasDigit) {
      setPwError('New password must be at least 8 characters and include letters and numbers.');
      return;
    }
    if (newPassword !== confirmNewPassword) {
      setPwError('New password and confirmation do not match.');
      return;
    }

    setPwError(null);
    const msg =
      'Password rotation API (/api/v1/auth/change-password) is not yet implemented on the Stage 3 backend. Your password was not changed.';
    setPwNotice(msg);
    showToast({ title: 'Endpoint pending', description: msg, variant: 'info' });
  };

  const handlePreferencesSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    const prefs: LocalWritingPreferences = {
      defaultTone,
      preferredLength,
      preferEmojis,
      preferHashtags,
    };
    window.localStorage.setItem(LOCAL_PREFS_STORAGE_KEY, JSON.stringify(prefs));
    const msg =
      'Saved in local browser storage only. Server-synced account preferences require a backend user-settings endpoint (not yet implemented).';
    setPrefNotice(msg);
    showToast({ title: 'Saved in browser only', description: msg, variant: 'info' });
  };

  const handleLogout = async () => {
    await logout();
    showToast({ title: 'Signed out', variant: 'info' });
    navigate('/login');
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">Settings</h1>
        <p className="mt-1 text-sm text-slate-600">
          Manage your account session, security controls, and writing defaults.
        </p>
      </div>

      {/* Account Session */}
      <Card>
        <CardHeader className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
          <div>
            <CardTitle>Account &amp; Session</CardTitle>
            <CardDescription>
              Signed in as <strong>{user?.email}</strong> with persistent refresh-token session
              tracking.
            </CardDescription>
          </div>
          <Button
            variant="danger"
            onClick={() => void handleLogout()}
            leftIcon={<LogOut className="h-4 w-4" />}
          >
            Sign Out
          </Button>
        </CardHeader>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Password Management */}
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle className="flex items-center gap-2">
                <KeyRound className="h-4 w-4 text-brand-600" />
                Password Management
              </CardTitle>
              <Badge variant="warning">API Pending</Badge>
            </div>
            <CardDescription>
              Validate password rules locally; backend change-password route is planned for a
              later update.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {pwError && (
              <div
                role="alert"
                className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
              >
                {pwError}
              </div>
            )}
            {pwNotice && (
              <div
                role="status"
                className="mb-4 rounded-xl border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-900"
              >
                {pwNotice}
              </div>
            )}

            <form onSubmit={handlePasswordSubmit} className="space-y-4">
              <Input
                label="Current Password"
                type={showPasswords ? 'text' : 'password'}
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                rightElement={
                  <button
                    type="button"
                    aria-label={showPasswords ? 'Hide passwords' : 'Show passwords'}
                    onClick={() => setShowPasswords((p) => !p)}
                    className="rounded-lg p-1.5 text-slate-500 hover:text-slate-800"
                  >
                    {showPasswords ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                }
              />
              <Input
                label="New Password"
                type={showPasswords ? 'text' : 'password'}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
              />
              <Input
                label="Confirm New Password"
                type={showPasswords ? 'text' : 'password'}
                value={confirmNewPassword}
                onChange={(e) => setConfirmNewPassword(e.target.value)}
              />
              <Button type="submit" variant="outline">
                Update Password
              </Button>
            </form>
          </CardContent>
        </Card>

        {/* Writing & Notification Preferences */}
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle className="flex items-center gap-2">
                <Sliders className="h-4 w-4 text-brand-600" />
                Writing Preferences
              </CardTitle>
              <Badge variant="default">Browser-Only</Badge>
            </div>
            <CardDescription>
              Stored only in this browser&apos;s `localStorage`; backend account sync is not yet
              implemented.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {prefNotice && (
              <div
                role="status"
                className="mb-4 rounded-xl border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-900"
              >
                {prefNotice}
              </div>
            )}

            <form onSubmit={handlePreferencesSubmit} className="space-y-4">
              <Select
                label="Default Writing Tone"
                value={defaultTone}
                onChange={(e) => setDefaultTone(e.target.value)}
                options={[
                  { value: 'professional', label: 'Professional' },
                  { value: 'friendly', label: 'Friendly' },
                  { value: 'inspirational', label: 'Inspirational' },
                  { value: 'conversational', label: 'Conversational' },
                  { value: 'persuasive', label: 'Persuasive' },
                ]}
              />

              <Select
                label="Preferred Content Length"
                value={preferredLength}
                onChange={(e) => setPreferredLength(e.target.value)}
                options={[
                  { value: 'short', label: 'Short (50–110 words)' },
                  { value: 'medium', label: 'Medium (110–220 words)' },
                  { value: 'long', label: 'Long (220–350 words)' },
                ]}
              />

              <div className="space-y-2 rounded-xl border border-slate-200 bg-surface-50 p-3.5">
                <label className="flex items-center gap-2 text-sm text-slate-700">
                  <input
                    type="checkbox"
                    checked={preferEmojis}
                    onChange={(e) => setPreferEmojis(e.target.checked)}
                    className="h-4 w-4 rounded border-slate-300 text-brand-600"
                  />
                  <span>Enable emojis by default</span>
                </label>
                <label className="flex items-center gap-2 text-sm text-slate-700">
                  <input
                    type="checkbox"
                    checked={preferHashtags}
                    onChange={(e) => setPreferHashtags(e.target.checked)}
                    className="h-4 w-4 rounded border-slate-300 text-brand-600"
                  />
                  <span>Include hashtags by default</span>
                </label>
              </div>

              <p className="text-xs text-slate-500">
                Notification preferences are omitted until server-side notification delivery is
                implemented.
              </p>

              <Button type="submit" variant="outline">
                Save Browser Preferences
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  );
};
