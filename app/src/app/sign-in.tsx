import { Ionicons } from '@expo/vector-icons';
import { router, useLocalSearchParams } from 'expo-router';
import { useCallback, useState } from 'react';
import { KeyboardAvoidingView, Platform, StyleSheet, Text, TextInput, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { isApiError } from '@/api';
import { config, googleConfigured } from '@/api/config';
import { MOCK_OTP_CODE } from '@/api/mock/server';
import { GoogleSignInButton } from '@/components/GoogleSignInButton';
import { IconButton, PrimaryButton } from '@/components/ui';
import { toE164 } from '@/lib/phone';
import { colors } from '@/lib/theme';
import { useApi } from '@/state/api';
import { useAuth } from '@/state/auth';

const REASONS: Record<string, string> = {
  going: 'Sign in to say you’re going.',
  save: 'Sign in to save events.',
  confirm: 'Sign in to confirm this event.',
  flag: 'Sign in to flag an event.',
  drop: 'Sign in to drop an event.',
  saved: 'Sign in to see your saved events.',
};

/**
 * Sign-in (spec A2): phone OTP, and Google when configured. Opened by any
 * signed-in action; when it succeeds the action that asked for it runs.
 */
export default function SignInScreen() {
  const api = useApi();
  const insets = useSafeAreaInsets();
  const { completeSignIn, cancelSignIn } = useAuth();
  const { reason } = useLocalSearchParams<{ reason?: string }>();
  const [phone, setPhone] = useState('');
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const close = () => {
    cancelSignIn();
    if (router.canGoBack()) router.back();
  };

  const sendCode = async () => {
    const e164 = toE164(phone);
    if (!e164) {
      setError('Enter a 10-digit mobile number.');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.requestOtp(e164);
      setSentTo(e164);
    } catch (e) {
      setError(
        isApiError(e, 429)
          ? 'Too many codes. Try again in a few minutes.'
          : isApiError(e, 503)
            ? 'We couldn’t send a text right now. Try again in a minute.'
            : 'Couldn’t send the code. Try again.',
      );
    } finally {
      setBusy(false);
    }
  };

  const verify = async () => {
    if (!sentTo) return;
    setBusy(true);
    setError(null);
    try {
      await completeSignIn(await api.verifyOtp(sentTo, code.trim()));
    } catch (e) {
      setError(isApiError(e, 400) || isApiError(e, 401) ? 'That code isn’t right.' : 'Couldn’t sign you in. Try again.');
      setBusy(false);
    }
  };

  const onGoogle = useCallback(
    async (idToken: string) => {
      setBusy(true);
      try {
        await completeSignIn(await api.signInWithGoogle(idToken));
      } catch {
        setError('Google sign-in failed. Try again.');
        setBusy(false);
      }
    },
    [api, completeSignIn],
  );

  return (
    <KeyboardAvoidingView behavior={Platform.OS === 'ios' ? 'padding' : undefined} style={[styles.screen, { paddingTop: insets.top + 16 }]}>
      <View style={styles.head}>
        <IconButton testID="signin-close" label="Close" onPress={close} style={{ backgroundColor: colors.surface2 }}>
          <Ionicons name="close" size={20} color={colors.text} />
        </IconButton>
        <Text accessibilityRole="header" style={styles.title}>
          Sign in
        </Text>
      </View>
      <Text style={styles.lead}>{REASONS[reason ?? ''] ?? 'Sign in to go, save and drop events.'} Browsing never needs an account.</Text>

      {!sentTo ? (
        <View style={styles.block}>
          <Text style={styles.label}>Mobile number</Text>
          <View style={styles.phoneRow}>
            <Text style={styles.prefix}>+91</Text>
            <TextInput
              testID="signin-phone"
              accessibilityLabel="Mobile number"
              keyboardType="phone-pad"
              placeholder="98765 43210"
              placeholderTextColor={colors.muted}
              value={phone}
              onChangeText={setPhone}
              maxLength={14}
              style={[styles.input, { flex: 1 }]}
            />
          </View>
          <PrimaryButton testID="signin-send" label="Send code" loading={busy} disabled={!toE164(phone)} onPress={sendCode} />
          {googleConfigured() ? <GoogleSignInButton onIdToken={onGoogle} onError={setError} /> : null}
        </View>
      ) : (
        <View style={styles.block}>
          <Text style={styles.label}>Enter the 6-digit code sent to {sentTo}</Text>
          <TextInput
            testID="signin-code"
            accessibilityLabel="Sign-in code"
            keyboardType="number-pad"
            autoComplete="sms-otp"
            textContentType="oneTimeCode"
            maxLength={6}
            value={code}
            onChangeText={setCode}
            style={styles.input}
          />
          <PrimaryButton testID="signin-verify" label="Sign in" loading={busy} disabled={code.trim().length !== 6} onPress={verify} />
          <Text style={styles.link} accessibilityRole="button" onPress={() => setSentTo(null)}>
            Use a different number
          </Text>
          {config.useMockApi ? <Text style={styles.hint}>Mock mode: the code is {MOCK_OTP_CODE}.</Text> : null}
        </View>
      )}
      {error ? (
        <Text testID="signin-error" style={styles.error}>
          {error}
        </Text>
      ) : null}
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg, paddingHorizontal: 16, gap: 16 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  title: { fontSize: 24, fontWeight: '700', color: colors.text },
  lead: { fontSize: 15, color: colors.text2, lineHeight: 22 },
  block: { gap: 12 },
  label: { fontSize: 13, fontWeight: '600', color: colors.text2 },
  phoneRow: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  prefix: { color: colors.text, fontSize: 15, paddingHorizontal: 12, height: 48, lineHeight: 48, borderRadius: 12, backgroundColor: colors.surface2, overflow: 'hidden' },
  input: { height: 48, paddingHorizontal: 14, borderRadius: 12, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.surface, color: colors.text, fontSize: 16 },
  link: { color: colors.accent, fontSize: 14, minHeight: 44, textAlignVertical: 'center' },
  hint: { color: colors.muted, fontSize: 12 },
  error: { color: colors.danger, fontSize: 14 },
});
