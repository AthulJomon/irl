import { router } from 'expo-router';
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { onTokenRejected, setApiToken } from '@/api';
import type { AuthResponse, User } from '@/api/types';
import { KEYS, storage } from '@/lib/storage';

type PendingAction = () => void | Promise<void>;

interface AuthState {
  ready: boolean;
  token: string | null;
  user: User | null;
  /** Saves the token after a successful sign-in and runs the action that asked for it. */
  completeSignIn: (res: AuthResponse) => Promise<void>;
  /** Drops the waiting action when the user closes sign-in. */
  cancelSignIn: () => void;
  signOut: () => Promise<void>;
  /**
   * Runs `action` now when signed in. Otherwise opens sign-in and runs it once
   * sign-in succeeds (spec Screen 1 AC: "asks them to sign in first, then
   * completes the action").
   */
  requireAuth: (action: PendingAction, reason?: string) => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children, initialToken }: { children: ReactNode; initialToken?: string | null }) {
  const [token, setToken] = useState<string | null>(initialToken ?? null);
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(initialToken !== undefined);
  const pending = useRef<PendingAction | null>(null);
  const tokenRef = useRef(token);
  tokenRef.current = token;

  useEffect(() => {
    setApiToken(token);
  }, [token]);

  useEffect(() => {
    if (initialToken !== undefined) {
      setApiToken(initialToken);
      return;
    }
    let live = true;
    (async () => {
      const [t, u] = await Promise.all([storage.get(KEYS.token), storage.get(KEYS.user)]);
      if (!live) return;
      setApiToken(t);
      setToken(t);
      if (u) {
        try {
          setUser(JSON.parse(u));
        } catch {
          // ignore
        }
      }
      setReady(true);
    })();
    return () => {
      live = false;
    };
  }, [initialToken]);

  const completeSignIn = useCallback(async (res: AuthResponse) => {
    setApiToken(res.token);
    tokenRef.current = res.token;
    setToken(res.token);
    setUser(res.user);
    await Promise.all([storage.set(KEYS.token, res.token), storage.set(KEYS.user, JSON.stringify(res.user))]);
    const action = pending.current;
    pending.current = null;
    if (router.canGoBack()) router.back();
    if (action) await action();
  }, []);

  const cancelSignIn = useCallback(() => {
    pending.current = null;
  }, []);

  const signOut = useCallback(async () => {
    setApiToken(null);
    setToken(null);
    setUser(null);
    await Promise.all([storage.remove(KEYS.token), storage.remove(KEYS.user)]);
  }, []);

  // The backend turned the stored sign-in down (expired or revoked): sign out, so the app stops
  // sending it and the next action that needs sign-in asks for it again.
  useEffect(() => onTokenRejected(() => void signOut()), [signOut]);

  const requireAuth = useCallback((action: PendingAction, reason?: string) => {
    if (tokenRef.current) {
      void action();
      return;
    }
    pending.current = action;
    router.push({ pathname: '/sign-in', params: reason ? { reason } : {} });
  }, []);

  const value = useMemo<AuthState>(
    () => ({ ready, token, user, completeSignIn, cancelSignIn, signOut, requireAuth }),
    [ready, token, user, completeSignIn, cancelSignIn, signOut, requireAuth],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
