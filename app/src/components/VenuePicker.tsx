import { Ionicons } from '@expo/vector-icons';
import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { ActivityIndicator, FlatList, Modal, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import type { LngLatPoint, VenueSearchResult } from '@/api/types';
import { useDebounced } from '@/hooks/useDebounced';
import type { PickedPlace } from '@/lib/drop';
import { CITY_CENTRE, LOCALITIES } from '@/lib/geo';
import { colors } from '@/lib/theme';
import { useApi } from '@/state/api';
import { IconButton } from './ui';

export type { PickedPlace };

/**
 * "Pin the place on the map" (Screen 3 AC 4): search a venue (known venues
 * first, then the geocoder) or drop the pin on a neighbourhood centre.
 */
export function VenuePicker({
  visible,
  near,
  onPick,
  onClose,
}: {
  visible: boolean;
  near?: LngLatPoint | null;
  onPick: (p: PickedPlace) => void;
  onClose: () => void;
}) {
  const api = useApi();
  const insets = useSafeAreaInsets();
  const [text, setText] = useState('');
  const q = useDebounced(text.trim(), 300);
  const results = useQuery({
    queryKey: ['venues', q, near?.lng, near?.lat],
    queryFn: () => api.searchVenues(q, near ?? CITY_CENTRE),
    enabled: visible && q.length >= 2,
  });

  const pickResult = (r: VenueSearchResult) =>
    onPick({ venue_id: r.venue_id, name: r.name, locality: r.locality, location: r.location });

  return (
    <Modal visible={visible} animationType="slide" onRequestClose={onClose}>
      <View testID="venue-picker" style={[styles.screen, { paddingTop: insets.top + 12 }]}>
        <View style={styles.head}>
          <IconButton label="Close" onPress={onClose} style={{ backgroundColor: colors.surface2 }}>
            <Ionicons name="close" size={20} color={colors.text} />
          </IconButton>
          <Text style={styles.title}>Pin the place</Text>
        </View>
        <TextInput
          testID="venue-search"
          accessibilityLabel="Search a venue"
          autoFocus
          placeholder="Search a venue, e.g. Toit"
          placeholderTextColor={colors.muted}
          value={text}
          onChangeText={setText}
          style={styles.input}
        />
        {results.isFetching ? <ActivityIndicator color={colors.accent} /> : null}
        {q.length >= 2 ? (
          <FlatList
            data={results.data ?? []}
            keyExtractor={(r, i) => `${r.venue_id ?? r.name}-${i}`}
            keyboardShouldPersistTaps="handled"
            renderItem={({ item }) => (
              <Pressable
                testID={`venue-${item.venue_id ?? 'geo'}`}
                accessibilityRole="button"
                accessibilityLabel={`${item.name}, ${item.locality}`}
                onPress={() => pickResult(item)}
                style={styles.row}
              >
                <Ionicons name={item.source === 'irl' ? 'location' : 'search'} size={18} color={colors.accent} />
                <View style={{ flex: 1 }}>
                  <Text style={styles.rowTitle}>{item.name}</Text>
                  <Text style={styles.rowSub}>{item.address ?? item.locality}</Text>
                </View>
              </Pressable>
            )}
            ListEmptyComponent={results.isFetched ? <Text style={styles.rowSub}>No places found. Try another name.</Text> : undefined}
          />
        ) : (
          <View style={{ gap: 8 }}>
            <Text style={styles.section}>Or drop the pin in a neighbourhood</Text>
            <View style={styles.areas}>
              {LOCALITIES.map((l) => (
                <Pressable
                  key={l.name}
                  testID={`area-${l.name}`}
                  accessibilityRole="button"
                  accessibilityLabel={`Drop the pin in ${l.name}`}
                  onPress={() => onPick({ name: l.name, locality: l.name, location: l.point })}
                  style={styles.area}
                >
                  <Text style={styles.areaText}>{l.name}</Text>
                </Pressable>
              ))}
            </View>
          </View>
        )}
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg, paddingHorizontal: 16, gap: 12 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  title: { fontSize: 22, fontWeight: '700', color: colors.text },
  input: { height: 48, paddingHorizontal: 14, borderRadius: 12, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.surface, color: colors.text, fontSize: 15 },
  row: { flexDirection: 'row', alignItems: 'center', gap: 12, minHeight: 56, borderBottomWidth: 1, borderBottomColor: colors.divider },
  rowTitle: { color: colors.text, fontSize: 15, fontWeight: '600' },
  rowSub: { color: colors.muted, fontSize: 13 },
  section: { color: colors.text2, fontSize: 13, fontWeight: '600' },
  areas: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  area: { minHeight: 44, paddingHorizontal: 14, borderRadius: 22, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.surface2, justifyContent: 'center' },
  areaText: { color: colors.text2, fontSize: 13 },
});
