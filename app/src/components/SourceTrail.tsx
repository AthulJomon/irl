import { Ionicons } from '@expo/vector-icons';
import { Linking, Pressable, StyleSheet, Text, View } from 'react-native';
import type { EventDetail } from '@/api/types';
import { PLATFORM_BADGE } from '@/lib/format';
import { formatAgo } from '@/lib/time';
import { colors } from '@/lib/theme';

/** "Why it's on the map": one row per platform group, each opening the original post. */
export function SourceTrail({ event }: { event: EventDetail }) {
  return (
    <View testID="source-trail" style={styles.box}>
      <Text accessibilityRole="header" style={styles.h}>
        Why it’s on the map
      </Text>
      {event.sources.map((s, i) => {
        const b = PLATFORM_BADGE[s.platform] ?? PLATFORM_BADGE.listing;
        const url = s.urls[0];
        return (
          <Pressable
            key={`${s.platform}-${i}`}
            testID={`source-${s.platform}`}
            accessibilityRole={url ? 'link' : 'text'}
            accessibilityLabel={`${s.summary}${url ? '. Opens the original post' : ''}`}
            disabled={!url}
            onPress={() => url && Linking.openURL(url)}
            style={styles.row}
          >
            <View style={[styles.badge, { backgroundColor: b.bg }]}>
              <Text style={[styles.badgeText, { color: b.fg }]} numberOfLines={1}>
                {b.label}
              </Text>
            </View>
            <Text style={styles.text}>{s.summary}</Text>
            {url ? <Ionicons name="open-outline" size={14} color={colors.muted} /> : null}
          </Pressable>
        );
      })}
      {event.verification ? (
        <View testID="verification-row" style={styles.row}>
          <View style={[styles.badge, { backgroundColor: '#1A2B22' }]}>
            <Ionicons name="checkmark" size={16} color={colors.success} />
          </View>
          <Text style={styles.text}>
            {event.verification.by === 'venue' ? 'Venue' : 'Host'} confirmed date & time · updated {formatAgo(event.verification.at)}
          </Text>
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  box: { backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border, borderRadius: 14, padding: 14, gap: 10 },
  h: { fontSize: 14, fontWeight: '700', color: colors.text },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10, minHeight: 44 },
  badge: { minWidth: 28, height: 28, paddingHorizontal: 4, borderRadius: 8, alignItems: 'center', justifyContent: 'center' },
  badgeText: { fontSize: 11, fontWeight: '700' },
  text: { flex: 1, fontSize: 13, color: colors.text2 },
});
