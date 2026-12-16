import React, { useState } from 'react';
import { Link, NavLink } from 'react-router-dom';
import { Menu, X } from 'lucide-react';
import { PostPilotLogo } from '../../assets/PostPilotLogo';
import { useAuth } from '../../hooks/useAuth';
import { Button } from '../ui/Button';

export const PublicNavbar: React.FC = () => {
  const { isAuthenticated } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200/80 bg-white/90 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8">
        <Link to="/" aria-label="PostPilot AI Home">
          <PostPilotLogo />
        </Link>

        <nav aria-label="Public navigation" className="hidden items-center gap-6 md:flex">
          <a
            href="/#features"
            className="text-sm font-medium text-slate-600 hover:text-slate-900"
          >
            Features
          </a>
          <a
            href="/#how-it-works"
            className="text-sm font-medium text-slate-600 hover:text-slate-900"
          >
            How It Works
          </a>
          <a
            href="/#comparison"
            className="text-sm font-medium text-slate-600 hover:text-slate-900"
          >
            RAG vs. LoRA
          </a>
        </nav>

        <div className="hidden items-center gap-3 md:flex">
          {isAuthenticated ? (
            <Link to="/dashboard">
              <Button size="sm">Open Dashboard</Button>
            </Link>
          ) : (
            <>
              <NavLink to="/login">
                <Button variant="ghost" size="sm">
                  Sign In
                </Button>
              </NavLink>
              <NavLink to="/register">
                <Button size="sm">Get Started</Button>
              </NavLink>
            </>
          )}
        </div>

        <button
          type="button"
          className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 md:hidden"
          aria-label={mobileOpen ? 'Close navigation menu' : 'Open navigation menu'}
          aria-expanded={mobileOpen}
          onClick={() => setMobileOpen((prev) => !prev)}
        >
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      {mobileOpen && (
        <div className="border-t border-slate-200 bg-white px-4 py-4 md:hidden">
          <nav className="flex flex-col gap-3" aria-label="Mobile public navigation">
            <a
              href="/#features"
              onClick={() => setMobileOpen(false)}
              className="text-sm font-medium text-slate-700"
            >
              Features
            </a>
            <a
              href="/#how-it-works"
              onClick={() => setMobileOpen(false)}
              className="text-sm font-medium text-slate-700"
            >
              How It Works
            </a>
            <a
              href="/#comparison"
              onClick={() => setMobileOpen(false)}
              className="text-sm font-medium text-slate-700"
            >
              RAG vs. LoRA
            </a>
            <div className="mt-2 flex flex-col gap-2 border-t border-slate-100 pt-3">
              {isAuthenticated ? (
                <Link to="/dashboard" onClick={() => setMobileOpen(false)}>
                  <Button className="w-full">Open Dashboard</Button>
                </Link>
              ) : (
                <>
                  <Link to="/login" onClick={() => setMobileOpen(false)}>
                    <Button variant="outline" className="w-full">
                      Sign In
                    </Button>
                  </Link>
                  <Link to="/register" onClick={() => setMobileOpen(false)}>
                    <Button className="w-full">Create Account</Button>
                  </Link>
                </>
              )}
            </div>
          </nav>
        </div>
      )}
    </header>
  );
};

export const PublicFooter: React.FC = () => (
  <footer className="border-t border-slate-200 bg-white py-10">
    <div className="mx-auto flex max-w-7xl flex-col items-start justify-between gap-6 px-4 sm:flex-row sm:items-center sm:px-6 lg:px-8">
      <div>
        <PostPilotLogo size="sm" />
        <p className="mt-2 text-xs text-slate-500">
          Personalized LinkedIn Post Generator — Retrieval-Based Few-Shot Prompting vs. Local LoRA
          Fine-Tuning.
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-5 text-xs font-medium text-slate-600">
        <a href="/#features" className="hover:text-slate-900">
          Features
        </a>
        <a href="/#how-it-works" className="hover:text-slate-900">
          Architecture
        </a>
        <Link to="/login" className="hover:text-slate-900">
          Sign In
        </Link>
        <Link to="/register" className="hover:text-slate-900">
          Register
        </Link>
      </div>
    </div>
  </footer>
);
