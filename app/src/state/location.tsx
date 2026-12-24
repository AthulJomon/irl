import * as Location from 'expo-location';
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import type { LngLatPoint } from '@/api/types';
import { KEYS, storage } from '@/lib/storage';

type Status = 'unknown' | 'granted' | 'denied';

interface LocationState {
  status: Status;
  /** True once we have asked (or decided not to ask) so the prompt shows once. */
  asked: boolean;
  /** The user's position. Only ever sent as `near` on requests; never stored on the server. */
  position: LngLatPoint | null;
  /** Shows the system permission dialog after our own plain-language prompt. */
  request: () => Promise<void>;
  /** "Not now": remember that we asked and carry on without location. */
  dismiss: () => Promise<void>;
}

const Ctx = createContext<LocationState | null>(null);

/** Spec A8: ask before first use with a plain reason; the app works fully without it. */
export function LocationProvider({ children, initial }: { children: ReactNode; initial?: Partial<LocationState> }) {
  const [status, setStatus] = useState<Status>(initial?.status ?? 'unknown');
  const [asked, setAsked] = useState<boolean>(initial?.asked ?? false);
  const [position, setPosition] = useState<LngLatPoint | null>(initial?.position ?? null);

  const readPosition = useCallback(async () => {
    try {
      const last = await Location.getLastKnownPositionAsync();
      const pos = last ?? (await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced }));
      setPosition({ lng: pos.coords.longitude, lat: pos.coords.latitude });
    } catch {
      // No fix: carry on without distance.
    }
  }, []);

  useEffect(() => {
    if (initial) return;
    (async () => {
      const wasAsked = (await storage.get(KEYS.locationAsked)) === '1';
      setAsked(wasAsked);
      try {
        const perm = await Location.getForegroundPermissionsAsync();
        if (perm.granted) {
          setStatus('granted');
          await readPosition();
        } else if (perm.status === 'denied') {
          setStatus('denied');
        }
      } catch {
        // Location module unavailable (e.g. tests): leave unknown.
      }
    })();
  }, [initial, readPosition]);

  const request = useCallback(async () => {
    setAsked(true);
    await storage.set(KEYS.locationAsked, '1');
    try {
      const perm = await Location.requestForegroundPermissionsAsync();
      if (perm.granted) {
        setStatus('granted');
        await readPosition();
      } else {
        setStatus('denied');
      }
    } catch {
      setStatus('denied');
    }
  }, [readPosition]);

  const dismiss = useCallback(async () => {
    setAsked(true);
    await storage.set(KEYS.locationAsked, '1');
  }, []);

  const value = useMemo(() => ({ status, asked, position, request, dismiss }), [status, asked, position, request, dismiss]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useUserLocation(): LocationState {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error('useUserLocation must be used inside LocationProvider');
  return ctx;
}
