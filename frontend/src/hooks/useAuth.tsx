import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import {
  clearStoredTokens,
  readStoredTokens,
  registerUnauthorizedHandler,
  saveStoredTokens,
} from '../services/apiClient';
import { authService } from '../services/authService';
import { ApiClientError } from '../types/api';
import type { UserResponse } from '../types/auth';

interface AuthContextValue {
  user: UserResponse | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  sessionError: string | null;
  clearSessionError: () => void;
  login: (email: string, password: string, rememberMe: boolean) => Promise<UserResponse>;
  register: (fullName: string, email: string, password: string) => Promise<UserResponse>;
  logout: () => Promise<void>;
  refreshUser: (signal?: AbortSignal) => Promise<UserResponse | null>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserResponse | null>(null);
  const [sessionError, setSessionError] = useState<string | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(() => {
    const { accessToken, refreshToken } = readStoredTokens();
    return Boolean(accessToken || refreshToken);
  });
  const inFlightMeRef = useRef<Promise<UserResponse | null> | null>(null);

  const clearSessionError = useCallback(() => {
    setSessionError(null);
  }, []);

  const handleForceSignOut = useCallback((reason?: string) => {
    clearStoredTokens();
    setUser(null);
    if (reason) {
      setSessionError(reason);
    }
  }, []);

  useEffect(() => {
    registerUnauthorizedHandler(handleForceSignOut);
    return () => registerUnauthorizedHandler(null);
  }, [handleForceSignOut]);

  const refreshUser = useCallback(async (signal?: AbortSignal): Promise<UserResponse | null> => {
    const { accessToken, refreshToken } = readStoredTokens();
    if (!accessToken && !refreshToken) {
      setUser(null);
      return null;
    }

    if (inFlightMeRef.current) {
      return inFlightMeRef.current;
    }

    const request = (async () => {
      try {
        const profile = await authService.getCurrentUser(signal);
        setUser(profile);
        setSessionError(null);
        return profile;
      } catch (err) {
        if (err instanceof ApiClientError && err.isAborted) {
          return null;
        }
        const isAuthFailure =
          err instanceof ApiClientError && (err.status === 401 || err.status === 403);
        if (isAuthFailure) {
          clearStoredTokens();
          setUser(null);
          setSessionError(err.detail);
        } else if (err instanceof ApiClientError && err.status === 0) {
          setSessionError(err.detail);
        } else {
          clearStoredTokens();
          setUser(null);
        }
        return null;
      } finally {
        inFlightMeRef.current = null;
      }
    })();

    inFlightMeRef.current = request;
    return request;
  }, []);

  useEffect(() => {
    const { accessToken, refreshToken } = readStoredTokens();
    if (!accessToken && !refreshToken) {
      return;
    }

    let active = true;
    (async () => {
      try {
        await refreshUser();
      } finally {
        if (active) {
          setIsLoading(false);
        }
      }
    })();
    return () => {
      active = false;
    };
  }, [refreshUser]);

  const login = useCallback(
    async (email: string, password: string, rememberMe: boolean): Promise<UserResponse> => {
      const tokens = await authService.login({ email, password });
      saveStoredTokens(tokens, rememberMe);
      const profile = await authService.getCurrentUser();
      setUser(profile);
      setSessionError(null);
      return profile;
    },
    [],
  );

  const register = useCallback(
    async (fullName: string, email: string, password: string): Promise<UserResponse> => {
      const auth = await authService.register({
        full_name: fullName,
        email,
        password,
      });
      saveStoredTokens(auth.tokens, false);
      setUser(auth.user);
      setSessionError(null);
      return auth.user;
    },
    [],
  );

  const logout = useCallback(async (): Promise<void> => {
    const { refreshToken } = readStoredTokens();
    try {
      if (refreshToken) {
        await authService.logout(refreshToken);
      }
    } catch {
      // Clear local session regardless if server is unreachable or token already revoked
    } finally {
      clearStoredTokens();
      setUser(null);
      setSessionError(null);
    }
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      isAuthenticated: user !== null,
      isLoading,
      sessionError,
      clearSessionError,
      login,
      register,
      logout,
      refreshUser,
    }),
    [user, isLoading, sessionError, clearSessionError, login, register, logout, refreshUser],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return ctx;
}
