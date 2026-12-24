import { QueryClient } from '@tanstack/react-query';
import { Stack } from 'expo-router';
import { renderRouter } from 'expo-router/testing-library';
import { getApiToken } from '@/api';
import type { IrlApi } from '@/api/client';
import { createMockApi } from '@/api/mock/server';
import TabsLayout from '@/app/(tabs)/_layout';
import MapScreen from '@/app/(tabs)/index';
import SavedScreen from '@/app/(tabs)/saved';
import DropScreen from '@/app/drop';
import EventDetailScreen from '@/app/event/[id]';
import ProfileScreen from '@/app/profile';
import SignInScreen from '@/app/sign-in';
import { AppProviders } from '@/state/providers';

export interface RenderAppOptions {
  url?: string;
  signedIn?: boolean;
  location?: { status: 'granted' | 'denied' | 'unknown'; asked: boolean; position: { lng: number; lat: number } | null };
  api?: IrlApi;
  now?: () => Date;
}

/** Renders the real screens with the mock API (no delay) inside the app's providers. */
export async function renderApp(opts: RenderAppOptions = {}) {
  const api = opts.api ?? createMockApi(getApiToken, { latencyMs: 0, now: opts.now });
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity }, mutations: { retry: false } } });
  const location = opts.location ?? { status: 'denied' as const, asked: true, position: null };
  function Root() {
    return (
      <AppProviders api={api} queryClient={queryClient} initialToken={opts.signedIn ? 'mock_test_token' : null} location={location}>
        <Stack screenOptions={{ headerShown: false }} />
      </AppProviders>
    );
  }
  const result = await renderRouter(
    {
      _layout: Root,
      '(tabs)/_layout': TabsLayout,
      '(tabs)/index': MapScreen,
      '(tabs)/saved': SavedScreen,
      'event/[id]': EventDetailScreen,
      drop: DropScreen,
      'sign-in': SignInScreen,
      profile: ProfileScreen,
    },
    { initialUrl: opts.url ?? '/' },
  );
  return { ...result, api, queryClient };
}
