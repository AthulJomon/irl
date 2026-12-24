import { Ionicons } from '@expo/vector-icons';
import { useQuery } from '@tanstack/react-query';
import { router } from 'expo-router';
import { StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { IconButton, PrimaryButton, SecondaryButton } from '@/components/ui';
import { colors } from '@/lib/theme';
import { useApi } from '@/state/api';
import { useAuth } from '@/state/auth';

/** Minimal profile: the design has none, so this shows scout points (spec Q18) and sign out. */
export default function ProfileScreen() {
  const api = useApi();
  const insets = useSafeAreaInsets();
  const { token, user, signOut, requireAuth } = useAuth();
  const me = useQuery({ queryKey: ['me', token], queryFn: () => api.getMe(), enabled: !!token });
  const u = me.data ?? user;
  const close = () => (router.canGoBack() ? router.back() : router.replace('/'));

  return (
    <View style={[styles.screen, { paddingTop: insets.top + 16 }]}>
      <View style={styles.head}>
        <IconButton label="Close" onPress={close} style={{ backgroundColor: colors.surface2 }}>
          <Ionicons name="close" size={20} color={colors.text} />
        </IconButton>
        <Text accessibilityRole="header" style={styles.title}>
          You
        </Text>
      </View>
      {token ? (
        <View style={{ gap: 16 }}>
          <Text style={styles.name}>{u?.display_name ?? 'irl. scout'}</Text>
          <View style={styles.tile}>
            <Text style={styles.tileLabel}>Scout points</Text>
            <Text testID="scout-points" style={styles.tileValue}>
              {u?.scout_points ?? 0}
            </Text>
            <Text style={styles.small}>You earn one when an event you dropped goes live.</Text>
          </View>
          <SecondaryButton testID="sign-out" label="Sign out" onPress={signOut} />
        </View>
      ) : (
        <View style={{ gap: 16 }}>
          <Text style={styles.small}>You can browse without an account. Sign in to go, save and drop events.</Text>
          <PrimaryButton label="Sign in" onPress={() => requireAuth(() => undefined)} />
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg, paddingHorizontal: 16, gap: 16 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  title: { fontSize: 24, fontWeight: '700', color: colors.text },
  name: { fontSize: 20, fontWeight: '700', color: colors.text },
  tile: { backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border, borderRadius: 14, padding: 14, gap: 4 },
  tileLabel: { fontSize: 11, color: colors.muted, textTransform: 'uppercase', letterSpacing: 0.6 },
  tileValue: { fontSize: 28, fontWeight: '700', color: colors.accent },
  small: { fontSize: 14, color: colors.text2, lineHeight: 20 },
});
