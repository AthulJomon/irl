import { Ionicons } from '@expo/vector-icons';
import { router } from 'expo-router';
import { useMemo } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { CATEGORIES, type When } from '@/api/types';
import { CityMap } from '@/components/CityMap';
import { EmptyCard, EventCard } from '@/components/EventCard';
import { LocationPrompt } from '@/components/LocationPrompt';
import { Chip, PrimaryButton, Segmented } from '@/components/ui';
import { useEvents, useToggleSignal } from '@/hooks/queries';
import { useDebounced } from '@/hooks/useDebounced';
import { CITY_CENTRE, snapBBox } from '@/lib/geo';
import { categoryColors, colors, TOUCH } from '@/lib/theme';
import { useAuth } from '@/state/auth';
import { useMapFilters, type CategoryFilter } from '@/state/filters';
import { useUserLocation } from '@/state/location';

const WHENS: { id: When; label: string }[] = [
  { id: 'tonight', label: 'Tonight' },
  { id: 'weekend', label: 'This weekend' },
  { id: 'any', label: 'Anytime' },
];

/** Screen 1: Map. */
export default function MapScreen() {
  const insets = useSafeAreaInsets();
  const f = useMapFilters();
  const { requireAuth } = useAuth();
  const loc = useUserLocation();
  const q = useDebounced(f.q, 300);
  const near = loc.status === 'granted' && loc.position ? loc.position : CITY_CENTRE;

  const query = useMemo(
    () => ({
      bbox: snapBBox(f.bbox),
      when: f.when,
      category: f.category === 'All' ? undefined : [f.category],
      q: q || undefined,
      near,
    }),
    [f.bbox, f.when, f.category, q, near],
  );
  const events = useEvents(query);
  const list = useMemo(() => events.data?.events ?? [], [events.data]);
  // Highest-ranked event in view is selected by default (results come sorted by rank).
  const selected = list.find((e) => e.id === f.selectedId) ?? list[0] ?? null;
  const going = useToggleSignal('going');

  const toggleGoing = () => {
    if (!selected) return;
    const id = selected.id;
    requireAuth(() => {
      const on = !selected.me?.going;
      going.mutate({ id, on, count: selected.going_count });
    }, 'going');
  };

  return (
    <View style={styles.screen}>
      <CityMap events={list} selectedId={selected?.id ?? null} onSelect={f.select} onRegionChange={f.setBBox} />

      <View style={[styles.header, { paddingTop: insets.top + 12 }]}>
        <View style={styles.brandRow}>
          <View style={styles.brand}>
            <Text accessibilityRole="header" style={styles.wordmark}>
              irl<Text style={{ color: colors.accent }}>.</Text>
            </Text>
            <Text style={styles.city}>Bengaluru</Text>
          </View>
          <Pressable accessibilityRole="button" accessibilityLabel="Your profile" testID="profile-button" onPress={() => router.push('/profile')} style={styles.profile}>
            <Ionicons name="person-outline" size={20} color={colors.text} />
          </Pressable>
        </View>
        <View style={styles.search}>
          <Ionicons name="search" size={18} color={colors.muted} />
          <TextInput
            testID="search"
            accessibilityLabel="Search events"
            placeholder="Gigs, runs, food walks…"
            placeholderTextColor={colors.muted}
            value={f.q}
            onChangeText={f.setQ}
            returnKeyType="search"
            style={styles.searchInput}
          />
        </View>
        <Segmented label="When" options={WHENS} value={f.when} onChange={f.setWhen} testIDPrefix="when" />
        <ScrollView horizontal showsHorizontalScrollIndicator={false} accessibilityLabel="Category" contentContainerStyle={styles.chips}>
          {(['All', ...CATEGORIES] as CategoryFilter[]).map((c) => (
            <Chip
              key={c}
              testID={`chip-${c}`}
              label={c}
              on={f.category === c}
              dot={c === 'All' ? colors.text : categoryColors[c]}
              onPress={() => f.setCategory(c)}
            />
          ))}
        </ScrollView>
        <LocationPrompt />
      </View>

      <View style={styles.bottom} pointerEvents="box-none">
        <Pressable
          testID="drop-button"
          accessibilityRole="button"
          accessibilityLabel="Drop an event"
          onPress={() => router.push('/drop')}
          style={styles.fab}
        >
          <Ionicons name="add" size={28} color={colors.onAccent} />
        </Pressable>
        <View style={styles.sheet}>
          <View style={styles.grabber} />
          {events.isError && !list.length ? (
            <View style={{ gap: 10 }}>
              <Text style={styles.errorText}>Couldn’t load events. Check your connection.</Text>
              <PrimaryButton label="Try again" onPress={() => events.refetch()} />
            </View>
          ) : selected ? (
            <EventCard event={selected} onToggleGoing={toggleGoing} onDetails={() => router.push(`/event/${selected.id}`)} />
          ) : events.isPending ? (
            <Text style={styles.errorText}>Finding what’s on…</Text>
          ) : (
            <EmptyCard />
          )}
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg },
  header: { position: 'absolute', top: 0, left: 0, right: 0, paddingHorizontal: 16, paddingBottom: 12, gap: 12, backgroundColor: 'rgba(14,17,22,0.92)' },
  brandRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  brand: { flexDirection: 'row', alignItems: 'baseline', gap: 8 },
  wordmark: { fontSize: 28, fontWeight: '700', color: colors.text, letterSpacing: -0.5 },
  city: { fontSize: 13, color: colors.muted },
  profile: { width: TOUCH, height: TOUCH, borderRadius: TOUCH / 2, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.surface2, alignItems: 'center', justifyContent: 'center' },
  search: { flexDirection: 'row', alignItems: 'center', gap: 8, height: 44, paddingHorizontal: 14, borderRadius: 12, backgroundColor: colors.surface2, borderWidth: 1, borderColor: colors.border },
  searchInput: { flex: 1, color: colors.text, fontSize: 15, height: 44 },
  chips: { gap: 8, paddingVertical: 5 },
  bottom: { position: 'absolute', left: 0, right: 0, bottom: 0 },
  fab: { alignSelf: 'flex-end', marginRight: 16, marginBottom: 12, width: 52, height: 52, borderRadius: 26, backgroundColor: colors.accent, alignItems: 'center', justifyContent: 'center', elevation: 6, shadowColor: '#000', shadowOpacity: 0.5, shadowRadius: 10, shadowOffset: { width: 0, height: 6 } },
  sheet: { paddingHorizontal: 16, paddingTop: 10, paddingBottom: 16, borderTopLeftRadius: 20, borderTopRightRadius: 20, backgroundColor: colors.surface, borderTopWidth: 1, borderTopColor: colors.border, gap: 10 },
  grabber: { width: 36, height: 4, borderRadius: 2, backgroundColor: colors.borderStrong, alignSelf: 'center' },
  errorText: { fontSize: 15, color: colors.text2, marginVertical: 8 },
});
