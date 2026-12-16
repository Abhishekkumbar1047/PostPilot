import React, { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { Eye, EyeOff } from 'lucide-react';
import { PostPilotLogo } from '../assets/PostPilotLogo';
import { Button } from '../components/ui/Button';
import { Card, CardContent } from '../components/ui/Card';
import { Modal } from '../components/ui/Feedback';
import { Input } from '../components/ui/FormControls';
import { useAuth } from '../hooks/useAuth';
import { useToast } from '../hooks/useToast';
import { ApiClientError } from '../types/api';
import { isValidEmail } from '../utils/validation';

interface LoginErrors {
  email?: string;
  password?: string;
  form?: string;
}

export const LoginPage: React.FC = () => {
  const { login, sessionError, clearSessionError } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const redirectTo =
    (location.state as { from?: { pathname?: string } } | null)?.from?.pathname || '/dashboard';

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [rememberMe, setRememberMe] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [errors, setErrors] = useState<LoginErrors>({});
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [forgotModalOpen, setForgotModalOpen] = useState(false);

  const validate = (): LoginErrors => {
    const next: LoginErrors = {};
    if (!email.trim()) {
      next.email = 'Email address is required.';
    } else if (!isValidEmail(email)) {
      next.email = 'Enter a valid email address.';
    }

    if (!password) {
      next.password = 'Password is required.';
    }
    return next;
  };

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (isSubmitting) return;
    clearSessionError();
    const validationErrors = validate();
    if (Object.keys(validationErrors).length > 0) {
      setErrors(validationErrors);
      return;
    }

    setErrors({});
    setIsSubmitting(true);
    try {
      const user = await login(email.trim(), password, rememberMe);
      showToast({
        title: 'Signed in',
        description: `Welcome back, ${user.full_name}.`,
        variant: 'success',
      });
      navigate(redirectTo, { replace: true });
    } catch (err) {
      if (err instanceof ApiClientError) {
        setErrors({
          form: err.detail,
          email: err.fieldErrors?.email,
          password: err.fieldErrors?.password,
        });
        showToast({ title: 'Sign in failed', description: err.detail, variant: 'error' });
      } else {
        const message = 'Unable to sign in. Please verify your credentials.';
        setErrors({ form: message });
        showToast({ title: 'Sign in failed', description: message, variant: 'error' });
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col justify-center bg-surface-50 px-4 py-12 sm:px-6 lg:px-8">
      <div className="mx-auto w-full max-w-md">
        <div className="mb-6 flex flex-col items-center text-center">
          <Link to="/" aria-label="PostPilot Home">
            <PostPilotLogo size="lg" />
          </Link>
          <h1 className="mt-5 text-2xl font-bold tracking-tight text-slate-900">
            Sign in to PostPilot AI
          </h1>
          <p className="mt-1.5 text-sm text-slate-600">
            Access your dashboard, generator studio, and datasets.
          </p>
        </div>

        <Card>
          <CardContent>
            {(errors.form || sessionError) && (
              <div
                role="alert"
                className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
              >
                {errors.form ?? sessionError}
              </div>
            )}

            <form onSubmit={handleSubmit} noValidate className="space-y-4">
              <Input
                label="Email address"
                name="email"
                type="email"
                autoComplete="email"
                placeholder="alex@company.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                error={errors.email}
              />

              <Input
                label="Password"
                name="password"
                type={showPassword ? 'text' : 'password'}
                autoComplete="current-password"
                placeholder="Enter your password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                error={errors.password}
                rightElement={
                  <button
                    type="button"
                    onClick={() => setShowPassword((prev) => !prev)}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    className="rounded-lg p-1.5 text-slate-500 hover:text-slate-800"
                  >
                    {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                }
              />

              <div className="flex items-center justify-between">
                <label className="inline-flex items-center gap-2 text-sm text-slate-600">
                  <input
                    type="checkbox"
                    checked={rememberMe}
                    onChange={(e) => setRememberMe(e.target.checked)}
                    className="h-4 w-4 rounded border-slate-300 text-brand-600 focus:ring-brand-600"
                  />
                  <span>Keep me signed in</span>
                </label>

                <button
                  type="button"
                  onClick={() => setForgotModalOpen(true)}
                  className="text-sm font-medium text-brand-600 hover:text-brand-700"
                >
                  Forgot password?
                </button>
              </div>

              <Button type="submit" className="w-full" size="lg" isLoading={isSubmitting}>
                Sign In
              </Button>
            </form>

            <p className="mt-5 text-center text-sm text-slate-600">
              New to PostPilot AI?{' '}
              <Link to="/register" className="font-semibold text-brand-600 hover:text-brand-700">
                Create an account
              </Link>
            </p>
          </CardContent>
        </Card>
      </div>

      <Modal
        isOpen={forgotModalOpen}
        onClose={() => setForgotModalOpen(false)}
        title="Password Reset"
        footer={<Button onClick={() => setForgotModalOpen(false)}>Close</Button>}
      >
        <p className="text-sm text-slate-600">
          Self-service password reset email delivery is not yet available in the current backend
          authentication stage (Stage 3). Please contact your workspace administrator if you need
          an account reset.
        </p>
      </Modal>
    </div>
  );
};
