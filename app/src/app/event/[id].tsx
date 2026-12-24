import { Ionicons } from '@expo/vector-icons';
import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { isApiError, type EventDetail, type FlagReason } from '@/api';
import { config } from '@/api/config';
import { FlagSheet } from '@/components/FlagSheet';
import { SourceTrail } from '@/components/SourceTrail';
import { IconButton, PrimaryButton } from '@/components/ui';
import { useConfirmEvent, useEvent, useFlagEvent, useToggleSignal } from '@/hooks/queries';
import { openDirections } from '@/lib/directions';
import { crowdLabel, formatPrice } from '@/lib/format';
import { formatKm } from '@/lib/geo';
import { formatStart } from '@/lib/time';
import { categoryColors, categoryTints, colors, TOUCH } from '@/lib/theme';
import { useAuth } from '@/state/auth';
import { useUserLocation } from '@/state/location';

/** Distance (km) within which we ask "Is this happening?" on pending events (spec Q15). */
const CONFIRM_RADIUS_KM = 3;

/** Screen 2: Event detail. */
export default function EventDetailScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const loc = useUserLocation();
  // Distance only when the user granted location (Screen 2 AC 2).
  const near = loc.status === 'granted' ? loc.position : null;
  const q = useEvent(String(id), near);
  const insets = useSafeAreaInsets();

  const goBack = () => (router.canGoBack() ? router.back() : router.replace('/'));

  if (q.isPending) {
    return (
      <View style={[styles.center, { paddingTop: insets.top }]}>
        <ActivityIndicator color={colors.accent} />
      </View>
    );
  }
  if (q.isError || !q.data) {
    const gone = isApiError(q.error, 404);
    return (
      <View style={[styles.center, { paddingTop: insets.top, gap: 16 }]}>
        <Text style={styles.body}>{gone ? 'This event isn’t on the map any more.' : 'Couldn’t load this event.'}</Text>
        <PrimaryButton label="Back to map" onPress={goBack} />
      </View>
    );
  }
  return <Detail event={q.data} onBack={goBack} />;
}

function Detail({ event, onBack }: { event: EventDetail; onBack: () => void }) {
  const insets = useSafeAreaInsets();
  const { requireAuth } = useAuth();
  const going = useToggleSignal('going');
  const saved = useToggleSignal('saved');
  const confirm = useConfirmEvent();
  const flag = useFlagEvent();
  const [flagOpen, setFlagOpen] = useState(false);
  const [flagError, setFlagError] = useState<string | null>(null);

  const me = event.me ?? { going: false, saved: false };
  const price = formatPrice(event.price_inr);
  const catColor = categoryColors[event.category];

  const toggleGoing = () =>
    requireAuth(() => going.mutate({ id: event.id, on: !me.going, count: event.going_count }), 'going');
  const toggleSaved = () => requireAuth(() => saved.mutate({ id: event.id, on: !me.saved, count: event.going_count }), 'save');
  const sendFlag = (reason: FlagReason) => {
    setFlagError(null);
    flag.mutate(
      { id: event.id, reason },
      {
        onError: (e) => {
          if (!isApiError(e, 409)) setFlagError('Couldn’t send that. Try again.');
        },
      },
    );
  };
  const flagSent = flag.isSuccess || isApiError(flag.error, 409) || !!me.flagged;
  const showConfirm =
    config.enableConfirm &&
    event.status === 'pending' && event.distance_km !== undefined && event.distance_km <= CONFIRM_RADIUS_KM;

  return (
    <View style={styles.screen}>
      <View style={[styles.band, { backgroundColor: catColor, paddingTop: insets.top + 16 }]}>
        <IconButton testID="back" label="Back to map" onPress={onBack} style={[styles.back, { top: insets.top + 16 }]}>
          <Ionicons name="chevron-back" size={22} color={colors.text} />
        </IconButton>
        <Text testID="detail-tag" style={[styles.tag, { backgroundColor: categoryTints[event.category] }]}>
          {event.category}
          {event.vibe ? ` · ${event.vibe}` : ''}
        </Text>
      </View>

      <ScrollView contentContainerStyle={styles.content}>
        <View style={{ gap: 6 }}>
          <Text testID="detail-title" accessibilityRole="header" style={styles.title}>
            {event.title}
          </Text>
          <Text style={styles.when}>
            {formatStart(event.starts_at)} · {event.locality}
          </Text>
          <Text testID="detail-venue" style={styles.venue}>
            {event.venue.name}
            {event.venue.address ? `, ${event.venue.address}` : ''}
            {price ? ` · ${price === 'Free' ? 'Free entry' : `Entry ${price}`}` : ''}
          </Text>
        </View>

        <View style={styles.tiles}>
          <Tile label="Going" value={String(event.going_count)} testID="tile-going" />
          <Tile label="Crowd" value={crowdLabel(event.crowd, event.going_count)} testID="tile-crowd" />
          {event.distance_km !== undefined ? <Tile label="Distance" value={formatKm(event.distance_km)} testID="tile-distance" /> : null}
        </View>

        {showConfirm ? (
          <View testID="confirm-prompt" style={styles.confirm}>
            <Text style={styles.confirmTitle}>Is this happening?</Text>
            {me.confirmed || confirm.isSuccess ? (
              <Text style={styles.body}>Thanks for confirming.</Text>
            ) : (
              <PrimaryButton
                testID="confirm-button"
                label="Yes, it’s on"
                loading={confirm.isPending}
                onPress={() => requireAuth(() => confirm.mutate(event.id), 'confirm')}
              />
            )}
          </View>
        ) : null}

        <SourceTrail event={event} />

        {flagSent ? (
          <Text testID="flag-done" style={styles.flagDone}>
            You flagged this. Thanks, we’ll check it.
          </Text>
        ) : (
          <Pressable
            testID="flag-link"
            accessibilityRole="button"
            accessibilityLabel="Not happening? Flag it"
            onPress={() => requireAuth(() => setFlagOpen(true), 'flag')}
            style={styles.flagLink}
          >
            <Text style={styles.flagText}>Not happening? Flag it</Text>
          </Pressable>
        )}
      </ScrollView>

      <View style={[styles.footer, { paddingBottom: 20 + insets.bottom }]}>
        <PrimaryButton
          testID="detail-going"
          label={me.going ? 'You’re going ✓' : 'I’m going'}
          accessibilityLabel={me.going ? 'You’re going. Tap to undo' : 'I’m going'}
          outline={me.going}
          onPress={toggleGoing}
          style={{ flex: 2, minHeight: 50 }}
        />
        <IconButton testID="detail-save" label={me.saved ? 'Saved. Tap to remove' : 'Save'} selected={me.saved} onPress={toggleSaved} style={styles.square}>
          <Ionicons name={me.saved ? 'bookmark' : 'bookmark-outline'} size={20} color={me.saved ? colors.accent : colors.text} />
        </IconButton>
        <IconButton testID="detail-directions" label="Directions" onPress={() => openDirections(event.location, event.venue.name)} style={styles.square}>
          <Ionicons name="navigate-outline" size={20} color={colors.text} />
        </IconButton>
      </View>

      <FlagSheet
        visible={flagOpen}
        sent={flagSent}
        sending={flag.isPending}
        error={flagError}
        onPick={sendFlag}
        onClose={() => setFlagOpen(false)}
      />
    </View>
  );
}

function Tile({ label, value, testID }: { label: string; value: string; testID?: string }) {
  return (
    <View testID={testID} style={styles.tile} accessible accessibilityLabel={`${label}: ${value}`}>
      <Text style={styles.tileLabel}>{label}</Text>
      <Text style={styles.tileValue}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg },
  center: { flex: 1, backgroundColor: colors.bg, alignItems: 'center', justifyContent: 'center', padding: 24 },
  band: { height: 180, justifyContent: 'flex-end', padding: 16 },
  back: { position: 'absolute', left: 16, backgroundColor: colors.bg },
  tag: { alignSelf: 'flex-start', fontSize: 12, fontWeight: '700', letterSpacing: 1, textTransform: 'uppercase', color: colors.bg, paddingVertical: 6, paddingHorizontal: 10, borderRadius: 8, overflow: 'hidden' },
  content: { padding: 16, paddingTop: 18, gap: 16 },
  title: { fontSize: 26, fontWeight: '700', color: colors.text, lineHeight: 30 },
  when: { fontSize: 15, color: colors.text2 },
  venue: { fontSize: 14, color: colors.muted },
  body: { fontSize: 15, color: colors.text2, textAlign: 'center' },
  tiles: { flexDirection: 'row', gap: 8 },
  tile: { flex: 1, backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border, borderRadius: 12, padding: 10, gap: 2 },
  tileLabel: { fontSize: 11, color: colors.muted, textTransform: 'uppercase', letterSpacing: 0.6 },
  tileValue: { fontSize: 18, fontWeight: '700', color: colors.text },
  confirm: { backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.accent, borderRadius: 14, padding: 14, gap: 10 },
  confirmTitle: { fontSize: 15, fontWeight: '700', color: colors.text },
  flagLink: { alignSelf: 'flex-start', minHeight: TOUCH, justifyContent: 'center' },
  flagText: { color: colors.muted, fontSize: 13, textDecorationLine: 'underline' },
  flagDone: { color: colors.muted, fontSize: 13, minHeight: TOUCH, textAlignVertical: 'center' },
  footer: { flexDirection: 'row', gap: 8, paddingHorizontal: 16, paddingTop: 12, borderTopWidth: 1, borderTopColor: colors.divider },
  square: { width: 50, height: 50, borderRadius: 12, borderWidth: 1, borderColor: colors.borderStrong },
});
