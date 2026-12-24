import { QueryClient, QueryClientProvider, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { SafeAreaProvider } from 'react-native-safe-area-context';
import type { IrlApi } from '@/api/client';
import { ApiProvider } from './api';
import { AuthProvider, useAuth } from './auth';
import { MapFiltersProvider } from './filters';
import { LocationProvider } from './location';

/** Refetches with the new token after sign-in or sign-out, so `me` fields appear. */
function RefetchOnAuthChange() {
  const { token } = useAuth();
  const qc = useQueryClient();
  const first = useRef(true);
  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    void qc.invalidateQueries();
  }, [token, qc]);
  return null;
}

export function AppProviders({
  children,
  queryClient,
  api,
  initialToken,
  location,
}: {
  children: ReactNode;
  queryClient?: QueryClient;
  /** Tests pass a mock API, a token and a fixed location. */
  api?: IrlApi;
  initialToken?: string | null;
  location?: Parameters<typeof LocationProvider>[0]['initial'];
}) {
  const [qc] = useState(() => queryClient ?? new QueryClient({ defaultOptions: { queries: { retry: 1 } } }));
  return (
    <SafeAreaProvider>
      <QueryClientProvider client={qc}>
        <ApiProvider api={api}>
          <AuthProvider initialToken={initialToken}>
            <LocationProvider initial={location}>
              <MapFiltersProvider>
                <RefetchOnAuthChange />
                {children}
              </MapFiltersProvider>
            </LocationProvider>
          </AuthProvider>
        </ApiProvider>
      </QueryClientProvider>
    </SafeAreaProvider>
  );
}

