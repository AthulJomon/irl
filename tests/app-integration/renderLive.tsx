import { QueryClient } from '@tanstack/react-query';
import { Stack } from 'expo-router';
import { renderRouter } from 'expo-router/testing-library';
import TabsLayout from '@/app/(tabs)/_layout';
import MapScreen from '@/app/(tabs)/index';
import SavedScreen from '@/app/(tabs)/saved';
import DropScreen from '@/app/drop';
import EventDetailScreen from '@/app/event/[id]';
import ProfileScreen from '@/app/profile';
import SignInScreen from '@/app/sign-in';
import { setApiToken } from '@/api';
import { AppProviders } from '@/state/providers';
import { liveApi } from './liveApi';

/**
 * Renders the app's real screens and router, wired to the live backend instead of the mock API.
 * Pass a token to start signed in (null starts signed out).
 */
export async function renderLive(opts: { url?: string; token?: string | null } = {}) {
  // The API client keeps the token in a module variable; clear the last test's token first.
  setApiToken(opts.token ?? null);
  const api = liveApi();
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: Infinity }, mutations: { retry: false } },
  });
  const location = { status: 'denied' as const, asked: true, position: null };
  function Root() {
    return (
      <AppProviders api={api} queryClient={queryClient} initialToken={opts.token ?? null} location={location}>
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
