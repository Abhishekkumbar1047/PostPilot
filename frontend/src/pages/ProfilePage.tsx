import React, { useEffect, useState } from 'react';
import { CheckCircle2, ShieldCheck, UserCircle } from 'lucide-react';
import { Button } from '../components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../components/ui/Card';
import { Badge, Input } from '../components/ui/FormControls';
import { useAuth } from '../hooks/useAuth';
import { useToast } from '../hooks/useToast';
import { userService } from '../services/userService';
import { ApiClientError } from '../types/api';
import { formatDateTime, getInitials } from '../utils/validation';

export const ProfilePage: React.FC = () => {
  const { user, refreshUser } = useAuth();
  const { showToast } = useToast();

  const [fullName, setFullName] = useState(user?.full_name ?? '');
  const [nameError, setNameError] = useState<string | undefined>();
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (user?.full_name) {
      setFullName(user.full_name);
    }
  }, [user?.full_name]);

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    const cleaned = fullName.trim();
    if (cleaned.length < 2) {
      setNameError('Full name must be at least 2 non-whitespace characters.');
      return;
    }
    setNameError(undefined);
    setSaving(true);
    try {
      const updated = await userService.updateProfile({ full_name: cleaned });
      setFullName(updated.full_name);
      await refreshUser();
      setStatusMessage('Display name saved cleanly to your account.');
      showToast({ title: 'Profile updated', variant: 'success' });
    } catch (err) {
      const msg =
        err instanceof ApiClientError
          ? err.detail
          : 'Unable to update profile right now.';
      setStatusMessage(msg);
      showToast({ title: 'Profile update failed', description: msg, variant: 'error' });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">User Profile</h1>
        <p className="mt-1 text-sm text-slate-600">
          Inspect your authenticated account details and update your display name.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Account Overview */}
        <Card className="lg:col-span-4">
          <CardContent className="flex flex-col items-center p-6 text-center">
            <div className="flex h-20 w-20 items-center justify-center rounded-full bg-brand-600 text-2xl font-bold text-white shadow-sm">
              {getInitials(user?.full_name ?? 'User')}
            </div>
            <h2 className="mt-4 text-lg font-semibold text-slate-900">
              {user?.full_name ?? 'Authenticated User'}
            </h2>
            <p className="mt-0.5 text-sm text-slate-500">{user?.email}</p>

            <div className="mt-4 flex flex-wrap justify-center gap-2">
              <Badge variant="brand">Role: {user?.role ?? 'user'}</Badge>
              <Badge variant={user?.is_active ? 'success' : 'danger'}>
                {user?.is_active ? 'Active' : 'Inactive'}
              </Badge>
              <Badge variant={user?.is_verified ? 'success' : 'default'}>
                {user?.is_verified ? 'Verified' : 'Unverified'}
              </Badge>
            </div>

            <dl className="mt-6 w-full space-y-2 border-t border-slate-100 pt-4 text-left text-xs text-slate-600">
              <div className="flex justify-between gap-2">
                <dt className="font-medium text-slate-500">Account ID</dt>
                <dd className="truncate font-mono text-slate-800">{user?.id ?? '—'}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="font-medium text-slate-500">Created</dt>
                <dd>{formatDateTime(user?.created_at)}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="font-medium text-slate-500">Updated</dt>
                <dd>{formatDateTime(user?.updated_at)}</dd>
              </div>
            </dl>
          </CardContent>
        </Card>

        {/* Edit Profile Form */}
        <Card className="lg:col-span-8">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <UserCircle className="h-5 w-5 text-brand-600" />
              Account Profile Details
            </CardTitle>
            <CardDescription>
              Updates persist via `/api/v1/users/me`. Email address changes remain locked without an
              email-verification flow.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {statusMessage && (
              <div
                role="status"
                className="mb-4 flex items-start gap-2.5 rounded-xl border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-900"
              >
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-sky-600" />
                <span>{statusMessage}</span>
              </div>
            )}

            <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <Input
                  label="Full Name"
                  name="fullName"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  error={nameError}
                />
                <Input
                  label="Email Address"
                  name="email"
                  value={user?.email ?? ''}
                  disabled
                  helperText="Email cannot be edited without an email verification flow."
                />
              </div>

              <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs text-slate-600">
                <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-600" />
                <span>
                  Sensitive authentication fields (`hashed_password`, refresh token digests) are never
                  exposed or editable here.
                </span>
              </div>

              <Button type="submit" isLoading={saving}>
                Save Display Name
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  );
};
