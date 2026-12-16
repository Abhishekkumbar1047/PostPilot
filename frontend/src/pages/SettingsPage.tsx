import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Eye, EyeOff, KeyRound, LogOut, Sliders } from 'lucide-react';
import { Button } from '../components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../components/ui/Card';
import { Badge, Input, Select } from '../components/ui/FormControls';
import { useAuth } from '../hooks/useAuth';
import { useToast } from '../hooks/useToast';
import { userService } from '../services/userService';
import { ApiClientError } from '../types/api';
import type { ContentLength, GenerationMode, PostFormat, WritingTone } from '../types/post';
import type { PreferenceProviderChoice } from '../types/user';
import { evaluatePasswordStrength } from '../utils/validation';

const LOCAL_PREFS_STORAGE_KEY = 'postpilot_local_writing_prefs';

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

  const [prefsMode, setPrefsMode] = useState<'synced' | 'offline'>('synced');
  const [loadingPrefs, setLoadingPrefs] = useState(true);
  const [savingPrefs, setSavingPrefs] = useState(false);
  const [defaultTone, setDefaultTone] = useState<WritingTone>('professional');
  const [defaultFormat, setDefaultFormat] = useState<PostFormat>('educational');
  const [preferredLength, setPreferredLength] = useState<ContentLength>('medium');
  const [defaultAudience, setDefaultAudience] = useState('Software Developers');
  const [defaultProvider, setDefaultProvider] = useState<PreferenceProviderChoice>('auto');
  const [defaultMode, setDefaultMode] = useState<GenerationMode>('standard');
  const [defaultCta, setDefaultCta] = useState('');
  const [defaultKeywords, setDefaultKeywords] = useState('');
  const [preferEmojis, setPreferEmojis] = useState(false);
  const [preferHashtags, setPreferHashtags] = useState(true);
  const [prefNotice, setPrefNotice] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    (async () => {
      setLoadingPrefs(true);
      try {
        const prefs = await userService.getPreferences(controller.signal);
        if (controller.signal.aborted) return;
        setPrefsMode('synced');
        setDefaultTone(prefs.default_tone);
        setDefaultFormat(prefs.default_post_format);
        setPreferredLength(prefs.default_length);
        setDefaultAudience(prefs.default_audience);
        setDefaultProvider(prefs.default_provider);
        setDefaultMode(prefs.default_generation_mode);
        setDefaultCta(prefs.default_call_to_action ?? '');
        setDefaultKeywords(prefs.default_keywords.join(', '));
        setPreferEmojis(prefs.include_emojis);
        setPreferHashtags(prefs.include_hashtags);
      } catch (err) {
        if (controller.signal.aborted) return;
        if (err instanceof ApiClientError && (err.status === 0 || err.status === 404)) {
          setPrefsMode('offline');
        }
      } finally {
        if (!controller.signal.aborted) {
          setLoadingPrefs(false);
        }
      }
    })();
    return () => controller.abort();
  }, []);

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
      'Password rotation API (/api/v1/auth/change-password) is not yet implemented on the backend. Your password was not changed.';
    setPwNotice(msg);
    showToast({ title: 'Endpoint pending', description: msg, variant: 'info' });
  };

  const handlePreferencesSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (prefsMode === 'offline') {
      const localPrefs = {
        defaultTone,
        preferredLength,
        preferEmojis,
        preferHashtags,
      };
      window.localStorage.setItem(LOCAL_PREFS_STORAGE_KEY, JSON.stringify(localPrefs));
      const msg =
        'Saved in local browser storage only while the backend preferences endpoint is unreachable.';
      setPrefNotice(msg);
      showToast({ title: 'Saved in browser only', description: msg, variant: 'info' });
      return;
    }

    setSavingPrefs(true);
    setPrefNotice(null);
    try {
      const keywords = defaultKeywords
        .split(',')
        .map((k) => k.trim())
        .filter(Boolean)
        .slice(0, 10);
      const updated = await userService.updatePreferences({
        default_tone: defaultTone,
        default_post_format: defaultFormat,
        default_length: preferredLength,
        default_audience: defaultAudience.trim() || 'Software Developers',
        default_provider: defaultProvider,
        default_generation_mode: defaultMode,
        default_call_to_action: defaultCta.trim() || null,
        default_keywords: keywords,
        include_emojis: preferEmojis,
        include_hashtags: preferHashtags,
      });
      setDefaultKeywords(updated.default_keywords.join(', '));
      const msg =
        'Generation preferences persisted to your PostgreSQL account and will pre-fill the Post Generator.';
      setPrefNotice(msg);
      showToast({ title: 'Preferences saved to account', variant: 'success' });
    } catch (err) {
      const msg =
        err instanceof ApiClientError
          ? err.detail
          : 'Failed to persist generation preferences.';
      setPrefNotice(msg);
      showToast({ title: 'Could not save preferences', description: msg, variant: 'error' });
    } finally {
      setSavingPrefs(false);
    }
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
          Manage your account session, security controls, and persistent AI generation defaults.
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
        {/* Writing & Generation Preferences */}
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle className="flex items-center gap-2">
                <Sliders className="h-4 w-4 text-brand-600" />
                Generation Preferences
              </CardTitle>
              <Badge variant={prefsMode === 'synced' ? 'success' : 'default'}>
                {prefsMode === 'synced' ? 'Synced to Account' : 'Browser-Only'}
              </Badge>
            </div>
            <CardDescription>
              {prefsMode === 'synced'
                ? 'Saved securely in PostgreSQL (`/api/v1/users/me/preferences`) and applied automatically in Post Generator.'
                : 'Backend preferences endpoint unreachable; local fallback writes to browser storage only.'}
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

            <form onSubmit={(e) => void handlePreferencesSubmit(e)} className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-2">
                <Select
                  label="Default Writing Tone"
                  value={defaultTone}
                  onChange={(e) => setDefaultTone(e.target.value as WritingTone)}
                  disabled={loadingPrefs}
                  options={[
                    { value: 'professional', label: 'Professional' },
                    { value: 'conversational', label: 'Conversational' },
                    { value: 'educational', label: 'Educational' },
                    { value: 'inspirational', label: 'Inspirational' },
                    { value: 'thought_leadership', label: 'Thought Leadership' },
                    { value: 'friendly', label: 'Friendly' },
                    { value: 'storytelling', label: 'Storytelling' },
                    { value: 'persuasive', label: 'Persuasive' },
                  ]}
                />

                <Select
                  label="Default Post Format"
                  value={defaultFormat}
                  onChange={(e) => setDefaultFormat(e.target.value as PostFormat)}
                  disabled={loadingPrefs}
                  options={[
                    { value: 'standard', label: 'Standard' },
                    { value: 'educational', label: 'Educational' },
                    { value: 'storytelling', label: 'Storytelling' },
                    { value: 'list_based', label: 'List-Based' },
                    { value: 'thought_leadership', label: 'Thought Leadership' },
                    { value: 'problem_solution', label: 'Problem & Solution' },
                    { value: 'personal_experience', label: 'Personal Experience' },
                    { value: 'announcement', label: 'Announcement' },
                  ]}
                />
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <Select
                  label="Preferred Content Length"
                  value={preferredLength}
                  onChange={(e) => setPreferredLength(e.target.value as ContentLength)}
                  disabled={loadingPrefs}
                  options={[
                    { value: 'short', label: 'Short (60–110 words)' },
                    { value: 'medium', label: 'Medium (120–210 words)' },
                    { value: 'long', label: 'Long (220–340 words)' },
                  ]}
                />

                <Select
                  label="Default AI Provider"
                  value={defaultProvider}
                  onChange={(e) => setDefaultProvider(e.target.value as PreferenceProviderChoice)}
                  disabled={loadingPrefs}
                  options={[
                    { value: 'auto', label: 'Default (Groq Primary)' },
                    { value: 'groq', label: 'Groq Cloud API' },
                    { value: 'gemini', label: 'Google Gemini API' },
                  ]}
                />
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <Select
                  label="Default Generation Mode"
                  value={defaultMode}
                  onChange={(e) => setDefaultMode(e.target.value as GenerationMode)}
                  disabled={loadingPrefs}
                  options={[
                    { value: 'standard', label: 'Standard AI' },
                    { value: 'rag_few_shot', label: 'RAG + Few-Shot' },
                    { value: 'local_lora', label: 'Local LoRA Adapter' },
                  ]}
                />

                <Input
                  label="Default Target Audience"
                  value={defaultAudience}
                  onChange={(e) => setDefaultAudience(e.target.value)}
                  disabled={loadingPrefs}
                  placeholder="Software Developers"
                />
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <Input
                  label="Default Call to Action"
                  value={defaultCta}
                  onChange={(e) => setDefaultCta(e.target.value)}
                  disabled={loadingPrefs}
                  placeholder="Optional question or closing prompt"
                />

                <Input
                  label="Default Keywords (comma-separated)"
                  value={defaultKeywords}
                  onChange={(e) => setDefaultKeywords(e.target.value)}
                  disabled={loadingPrefs}
                  placeholder="FastAPI, PostgreSQL"
                />
              </div>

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

              <Button type="submit" isLoading={savingPrefs}>
                {prefsMode === 'synced' ? 'Save Account Preferences' : 'Save Browser Preferences'}
              </Button>
            </form>
          </CardContent>
        </Card>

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
              Validate password rules locally; backend change-password route requires email
              verification / rotation workflow outside Stage 11 scope.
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
      </div>
    </div>
  );
};
