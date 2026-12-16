import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import {
  clearStoredTokens,
  readStoredTokens,
  registerUnauthorizedHandler,
  saveStoredTokens,
} from '../services/apiClient';
import { authService } from '../services/authService';
import type { UserResponse } from '../types/auth';

interface AuthContextValue {
  user: UserResponse | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  login: (email: string, password: string, rememberMe: boolean) => Promise<UserResponse>;
  register: (fullName: string, email: string, password: string) => Promise<UserResponse>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<UserResponse | null>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(() => {
    const { accessToken, refreshToken } = readStoredTokens();
    return Boolean(accessToken || refreshToken);
  });

  const handleForceSignOut = useCallback(() => {
    clearStoredTokens();
    setUser(null);
  }, []);

  useEffect(() => {
    registerUnauthorizedHandler(handleForceSignOut);
    return () => registerUnauthorizedHandler(null);
  }, [handleForceSignOut]);

  const refreshUser = useCallback(async (): Promise<UserResponse | null> => {
    const { accessToken, refreshToken } = readStoredTokens();
    if (!accessToken && !refreshToken) {
      setUser(null);
      return null;
    }

    try {
      const profile = await authService.getCurrentUser();
      setUser(profile);
      return profile;
    } catch {
      clearStoredTokens();
      setUser(null);
      return null;
    }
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
    }
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      isAuthenticated: user !== null,
      isLoading,
      login,
      register,
      logout,
      refreshUser,
    }),
    [user, isLoading, login, register, logout, refreshUser],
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
