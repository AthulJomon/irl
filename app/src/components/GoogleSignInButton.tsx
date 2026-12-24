import * as Google from 'expo-auth-session/providers/google';
import * as WebBrowser from 'expo-web-browser';
import { useEffect } from 'react';
import { config } from '@/api/config';
import { SecondaryButton } from './ui';

WebBrowser.maybeCompleteAuthSession();

/**
 * Google sign-in. Only rendered when Google client IDs are set
 * (EXPO_PUBLIC_GOOGLE_*_CLIENT_ID). The ID token goes to POST /v1/auth/google.
 */
export function GoogleSignInButton({ onIdToken, onError }: { onIdToken: (t: string) => void; onError: (m: string) => void }) {
  const [request, response, promptAsync] = Google.useIdTokenAuthRequest({
    iosClientId: config.google.iosClientId || undefined,
    androidClientId: config.google.androidClientId || undefined,
    webClientId: config.google.webClientId || undefined,
  });

  useEffect(() => {
    if (response?.type === 'success') {
      const idToken = (response.params as Record<string, string>).id_token;
      if (idToken) onIdToken(idToken);
      else onError('Google didn’t send a sign-in token. Try again.');
    } else if (response?.type === 'error') {
      onError('Google sign-in failed. Try again.');
    }
  }, [response, onIdToken, onError]);

  return <SecondaryButton testID="google-signin" label="Continue with Google" onPress={() => request && promptAsync()} />;
}
