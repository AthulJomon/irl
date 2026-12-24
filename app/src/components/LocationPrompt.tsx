import { StyleSheet, Text, View } from 'react-native';
import { colors } from '@/lib/theme';
import { useUserLocation } from '@/state/location';
import { PrimaryButton, SecondaryButton } from './ui';

/**
 * Spec A8: before the first use of location, say plainly why we want it. The
 * system dialog only shows after "Use my location".
 */
export function LocationPrompt() {
  const loc = useUserLocation();
  if (loc.asked || loc.status !== 'unknown') return null;
  return (
    <View testID="location-prompt" style={styles.card}>
      <Text style={styles.title}>See how far things are?</Text>
      <Text style={styles.body}>
        irl. uses your location only to show distance and put nearby events first. It is never stored or shown to anyone.
      </Text>
      <View style={styles.row}>
        <PrimaryButton testID="location-allow" label="Use my location" onPress={loc.request} style={{ flex: 1 }} />
        <SecondaryButton testID="location-later" label="Not now" onPress={loc.dismiss} style={{ flex: 1 }} />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: { backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border, borderRadius: 14, padding: 12, gap: 8 },
  title: { color: colors.text, fontSize: 15, fontWeight: '700' },
  body: { color: colors.text2, fontSize: 13, lineHeight: 18 },
  row: { flexDirection: 'row', gap: 8 },
});
