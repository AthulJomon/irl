import { Ionicons } from '@expo/vector-icons';
import { StyleSheet, Text, View } from 'react-native';
import type { EventListItem } from '@/api/types';
import { formatStart } from '@/lib/time';
import { categoryColors, colors } from '@/lib/theme';
import { PrimaryButton, SecondaryButton } from './ui';

export const EMPTY_TEXT = 'Nothing on for this filter yet. Try another time, or drop one yourself.';

/** Bottom card for the selected pin (spec Screen 1). */
export function EventCard({
  event,
  onToggleGoing,
  onDetails,
}: {
  event: EventListItem;
  onToggleGoing: () => void;
  onDetails: () => void;
}) {
  const going = !!event.me?.going;
  return (
    <View testID="event-card" accessibilityLabel="Selected event" style={styles.wrap}>
      <View style={styles.row}>
        <View style={styles.catRow}>
          <View style={[styles.dot, { backgroundColor: categoryColors[event.category] }]} />
          <Text style={styles.cat}>
            {event.category}
            {event.vibe ? ` · ${event.vibe}` : ''}
          </Text>
        </View>
        <Text testID="card-going-count" style={styles.meta}>
          {event.going_count} going
        </Text>
      </View>
      <Text testID="card-title" style={styles.title} numberOfLines={2}>
        {event.title}
      </Text>
      <Text style={styles.where}>
        {event.locality} · {formatStart(event.starts_at)}
      </Text>
      <View style={styles.sourceRow}>
        <Ionicons name="checkmark" size={14} color={colors.success} />
        <Text style={styles.meta} numberOfLines={1}>
          {event.source_summary}
        </Text>
      </View>
      <View style={styles.actions}>
        <PrimaryButton
          testID="card-going"
          label={going ? 'You’re going ✓' : 'I’m going'}
          accessibilityLabel={going ? 'You’re going. Tap to undo' : 'I’m going'}
          outline={going}
          onPress={onToggleGoing}
          style={{ flex: 1 }}
        />
        <SecondaryButton testID="card-details" label="Details" onPress={onDetails} style={{ flex: 1 }} />
      </View>
    </View>
  );
}

export function EmptyCard({ message = EMPTY_TEXT }: { message?: string }) {
  return (
    <View testID="event-card-empty" style={styles.wrap}>
      <Text style={styles.empty}>{message}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: 10 },
  row: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  catRow: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  dot: { width: 8, height: 8, borderRadius: 4 },
  cat: { fontSize: 12, fontWeight: '600', color: colors.muted, textTransform: 'uppercase', letterSpacing: 0.8 },
  meta: { fontSize: 12, color: colors.muted, flexShrink: 1 },
  title: { fontSize: 22, fontWeight: '700', color: colors.text, lineHeight: 26 },
  where: { fontSize: 14, color: colors.text2 },
  sourceRow: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  actions: { flexDirection: 'row', gap: 8 },
  empty: { marginTop: 8, marginBottom: 12, fontSize: 15, color: colors.text2 },
});
