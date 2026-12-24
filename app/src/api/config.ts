/** Settings read from EXPO_PUBLIC_* variables (see app/.env.example). */
export const config = {
  useMockApi: (process.env.EXPO_PUBLIC_USE_MOCK_API ?? 'true') !== 'false',
  apiUrl: process.env.EXPO_PUBLIC_API_URL ?? 'http://localhost:8000',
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
