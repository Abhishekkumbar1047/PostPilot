import React from 'react';
import { Link } from 'react-router-dom';
import { Compass } from 'lucide-react';
import { PostPilotLogo } from '../assets/PostPilotLogo';
import { Button } from '../components/ui/Button';

export const NotFoundPage: React.FC = () => (
  <div className="flex min-h-screen flex-col items-center justify-center bg-surface-50 px-4 text-center">
    <PostPilotLogo size="lg" />
    <div className="mt-8 flex h-14 w-14 items-center justify-center rounded-2xl bg-brand-50 text-brand-600">
      <Compass className="h-7 w-7" aria-hidden="true" />
    </div>
    <h1 className="mt-4 text-3xl font-bold text-slate-900">Page not found</h1>
    <p className="mt-2 max-w-md text-sm text-slate-600">
      The page you requested does not exist or has been moved.
    </p>
    <div className="mt-6 flex gap-3">
      <Link to="/">
        <Button variant="outline">Back to Home</Button>
      </Link>
      <Link to="/dashboard">
        <Button>Open Dashboard</Button>
      </Link>
    </div>
  </div>
);
