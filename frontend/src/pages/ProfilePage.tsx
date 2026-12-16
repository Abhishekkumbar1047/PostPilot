import React, { useEffect, useState } from 'react';
import { ShieldCheck, UserCircle } from 'lucide-react';
import { Button } from '../components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../components/ui/Card';
import { Badge, Input, Textarea } from '../components/ui/FormControls';
import { useAuth } from '../hooks/useAuth';
import { useToast } from '../hooks/useToast';
import { formatDateTime, getInitials } from '../utils/validation';

export const ProfilePage: React.FC = () => {
  const { user } = useAuth();
  const { showToast } = useToast();

  const [fullName, setFullName] = useState(user?.full_name ?? '');
  const [headline, setHeadline] = useState('');
  const [industry, setIndustry] = useState('');
  const [bio, setBio] = useState('');
  const [nameError, setNameError] = useState<string | undefined>();
  const [pendingNotice, setPendingNotice] = useState<string | null>(null);

  useEffect(() => {
    if (user?.full_name) {
      setFullName(user.full_name);
    }
  }, [user?.full_name]);

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    const cleaned = fullName.trim();
    if (cleaned.length < 2) {
      setNameError('Full name must be at least 2 characters.');
      return;
    }
    setNameError(undefined);
    const notice =
      'Profile read (GET /api/v1/auth/me) is live. Server-side profile updates (PATCH /api/v1/auth/me) are not yet implemented in the Stage 3 backend, so changes are not saved remotely.';
    setPendingNotice(notice);
    showToast({
      title: 'Profile update not yet supported',
      description: 'Backend PATCH /api/v1/auth/me is pending.',
      variant: 'info',
    });
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900">User Profile</h1>
        <p className="mt-1 text-sm text-slate-600">
          Inspect your authenticated account details and professional profile settings.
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
              Edit Profile Details
            </CardTitle>
            <CardDescription>
              Uses live `/api/v1/auth/me` account data. Extended profile fields await backend API
              support.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {pendingNotice && (
              <div
                role="status"
                className="mb-4 flex items-start gap-2.5 rounded-xl border border-sky-200 bg-sky-50 px-4 py-3 text-sm text-sky-900"
              >
                <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-sky-600" />
                <span>{pendingNotice}</span>
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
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
                  helperText="Email changes are managed via authentication endpoints."
                />
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <Input
                  label="Professional Title"
                  name="headline"
                  placeholder="e.g. Staff Backend Engineer"
                  value={headline}
                  onChange={(e) => setHeadline(e.target.value)}
                />
                <Input
                  label="Industry"
                  name="industry"
                  placeholder="e.g. Developer Tools & AI"
                  value={industry}
                  onChange={(e) => setIndustry(e.target.value)}
                />
              </div>

              <Textarea
                label="Professional Bio"
                name="bio"
                rows={4}
                placeholder="Describe your writing focus, expertise, and LinkedIn voice..."
                value={bio}
                onChange={(e) => setBio(e.target.value)}
              />

              <div className="flex justify-end">
                <Button type="submit">Save Profile Changes</Button>
              </div>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  );
};
