import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Check, CheckCircle2, Eye, EyeOff, X } from 'lucide-react';
import { PostPilotLogo } from '../assets/PostPilotLogo';
import { Button } from '../components/ui/Button';
import { Card, CardContent } from '../components/ui/Card';
import { Input } from '../components/ui/FormControls';
import { useAuth } from '../hooks/useAuth';
import { useToast } from '../hooks/useToast';
import { ApiClientError } from '../types/api';
import { evaluatePasswordStrength, isValidEmail } from '../utils/validation';

interface RegisterErrors {
  fullName?: string;
  email?: string;
  password?: string;
  confirmPassword?: string;
  form?: string;
}

export const RegisterPage: React.FC = () => {
  const { register } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [errors, setErrors] = useState<RegisterErrors>({});
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  const strength = evaluatePasswordStrength(password);

  const validate = (): RegisterErrors => {
    const next: RegisterErrors = {};
    const trimmedName = fullName.trim();
    if (!trimmedName) {
      next.fullName = 'Full name is required.';
    } else if (trimmedName.length < 2) {
      next.fullName = 'Full name must be at least 2 characters.';
    }

    if (!email.trim()) {
      next.email = 'Email address is required.';
    } else if (!isValidEmail(email)) {
      next.email = 'Enter a valid email address.';
    }

    if (!password) {
      next.password = 'Password is required.';
    } else if (!strength.hasMinLength || !strength.hasLetter || !strength.hasDigit) {
      next.password = 'Use at least 8 characters including a letter and a number.';
    }

    if (!confirmPassword) {
      next.confirmPassword = 'Please confirm your password.';
    } else if (confirmPassword !== password) {
      next.confirmPassword = 'Passwords do not match.';
    }

    return next;
  };

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (isSubmitting) return;
    setSuccessMessage(null);
    const validationErrors = validate();
    if (Object.keys(validationErrors).length > 0) {
      setErrors(validationErrors);
      return;
    }

    setErrors({});
    setIsSubmitting(true);
    try {
      const user = await register(fullName.trim(), email.trim(), password);
      setSuccessMessage(`Account created for ${user.email}. Redirecting to your dashboard...`);
      showToast({
        title: 'Account created',
        description: `Welcome to PostPilot AI, ${user.full_name}!`,
        variant: 'success',
      });
      navigate('/dashboard');
    } catch (err) {
      if (err instanceof ApiClientError) {
        const nextErrors: RegisterErrors = {
          form: err.detail,
          fullName: err.fieldErrors?.full_name,
          email: err.fieldErrors?.email,
          password: err.fieldErrors?.password,
        };
        setErrors(nextErrors);
        showToast({ title: 'Registration failed', description: err.detail, variant: 'error' });
      } else {
        const message = 'Unable to complete registration. Please try again.';
        setErrors({ form: message });
        showToast({ title: 'Registration failed', description: message, variant: 'error' });
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const strengthColor =
    strength.score <= 1
      ? 'bg-rose-500'
      : strength.score === 2
        ? 'bg-amber-500'
        : strength.score === 3
          ? 'bg-brand-600'
          : 'bg-emerald-600';

  return (
    <div className="flex min-h-screen flex-col justify-center bg-surface-50 px-4 py-12 sm:px-6 lg:px-8">
      <div className="mx-auto w-full max-w-md">
        <div className="mb-6 flex flex-col items-center text-center">
          <Link to="/" aria-label="PostPilot Home">
            <PostPilotLogo size="lg" />
          </Link>
          <h1 className="mt-5 text-2xl font-bold tracking-tight text-slate-900">
            Create your PostPilot account
          </h1>
          <p className="mt-1.5 text-sm text-slate-600">
            Start crafting persona-consistent LinkedIn content.
          </p>
        </div>

        <Card>
          <CardContent>
            {errors.form && (
              <div
                role="alert"
                className="mb-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
              >
                {errors.form}
              </div>
            )}

            {successMessage && (
              <div
                role="status"
                className="mb-4 flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
              >
                <CheckCircle2 className="h-4 w-4 shrink-0" />
                <span>{successMessage}</span>
              </div>
            )}

            <form onSubmit={handleSubmit} noValidate className="space-y-4">
              <Input
                label="Full name"
                name="fullName"
                type="text"
                autoComplete="name"
                placeholder="Alex Rivera"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                error={errors.fullName}
              />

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

              <div>
                <Input
                  label="Password"
                  name="password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="new-password"
                  placeholder="Create a strong password"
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

                {password.length > 0 && (
                  <div className="mt-2.5 space-y-2 rounded-xl bg-surface-50 p-3">
                    <div className="flex items-center justify-between text-xs">
                      <span className="text-slate-600">Password strength</span>
                      <span className="font-semibold text-slate-800">{strength.label}</span>
                    </div>
                    <div className="grid grid-cols-4 gap-1.5" aria-hidden="true">
                      {[1, 2, 3, 4].map((step) => (
                        <div
                          key={step}
                          className={`h-1.5 rounded-full transition-colors ${
                            strength.score >= step ? strengthColor : 'bg-slate-200'
                          }`}
                        />
                      ))}
                    </div>
                    <ul className="space-y-1 text-xs text-slate-600">
                      <li className="flex items-center gap-1.5">
                        {strength.hasMinLength ? (
                          <Check className="h-3.5 w-3.5 text-emerald-600" />
                        ) : (
                          <X className="h-3.5 w-3.5 text-slate-400" />
                        )}
                        At least 8 characters
                      </li>
                      <li className="flex items-center gap-1.5">
                        {strength.hasLetter && strength.hasDigit ? (
                          <Check className="h-3.5 w-3.5 text-emerald-600" />
                        ) : (
                          <X className="h-3.5 w-3.5 text-slate-400" />
                        )}
                        Contains letters and numbers
                      </li>
                    </ul>
                  </div>
                )}
              </div>

              <Input
                label="Confirm password"
                name="confirmPassword"
                type={showConfirmPassword ? 'text' : 'password'}
                autoComplete="new-password"
                placeholder="Re-enter your password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                error={errors.confirmPassword}
                rightElement={
                  <button
                    type="button"
                    onClick={() => setShowConfirmPassword((prev) => !prev)}
                    aria-label={
                      showConfirmPassword ? 'Hide confirm password' : 'Show confirm password'
                    }
                    className="rounded-lg p-1.5 text-slate-500 hover:text-slate-800"
                  >
                    {showConfirmPassword ? (
                      <EyeOff className="h-4 w-4" />
                    ) : (
                      <Eye className="h-4 w-4" />
                    )}
                  </button>
                }
              />

              <Button type="submit" className="w-full" size="lg" isLoading={isSubmitting}>
                Create Account
              </Button>
            </form>

            <p className="mt-5 text-center text-sm text-slate-600">
              Already have an account?{' '}
              <Link to="/login" className="font-semibold text-brand-600 hover:text-brand-700">
                Sign in
              </Link>
            </p>
          </CardContent>
        </Card>
      </div>
    </div>
  );
};
