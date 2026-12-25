import Constants from 'expo-constants';

import { resolveApiSettings } from './apiSettings';

/*
 * Settings read from EXPO_PUBLIC_* variables (see app/.env.example and docs/SETUP.md).
 * Each variable is read as `process.env.EXPO_PUBLIC_...` on purpose: Expo only bakes values into
 * the app bundle when they are written out like that.
 */

const api = resolveApiSettings(
  {
    useMock: process.env.EXPO_PUBLIC_USE_MOCK_API,
    apiUrl: process.env.EXPO_PUBLIC_API_URL,
  },
  // The Expo dev server's address (e.g. "192.168.1.10:8081"); empty in release builds.
  Constants.expoConfig?.hostUri,
);

if (api.warning) {
  console.warn(`[irl.] ${api.warning}`);
}

export const config = {
  /** "mock" uses the in-app stand-in API, "real" the irl. backend at apiUrl. */
  apiMode: api.mode,
  useMockApi: api.useMockApi,
  apiUrl: api.apiUrl,
  apiWarning: api.warning,
  mapStyleUrl: process.env.EXPO_PUBLIC_MAP_STYLE_URL ?? '',
  /** "Is this happening?" on pending events (spec Q15 is undecided, so off by default). */
  enableConfirm: process.env.EXPO_PUBLIC_ENABLE_CONFIRM === 'true',
  google: {
    iosClientId: process.env.EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID ?? '',
    androidClientId: process.env.EXPO_PUBLIC_GOOGLE_ANDROID_CLIENT_ID ?? '',
    webClientId: process.env.EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID ?? '',
  },
};

export const googleConfigured = () =>
  !!(config.google.iosClientId || config.google.androidClientId || config.google.webClientId);
