import { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View, type LayoutChangeEvent } from 'react-native';
import type { BBox, EventListItem } from '@/api/types';
import { CITY_BBOX, LOCALITIES } from '@/lib/geo';
import { categoryColors, colors } from '@/lib/theme';
import type { CityMapProps } from './CityMap';

/**
 * A plain map drawn with views, used where the native MapLibre module is not
 * available (Expo Go, Jest). It shows the whole city with locality names and
 * tappable pins, like the Main design. The real map (pan, zoom, clustering)
 * needs a development build; see app/README.md.
 */
export function FallbackMap({ events, selectedId, onSelect, onRegionChange, bbox = CITY_BBOX }: CityMapProps & { bbox?: BBox }) {
  const [size, setSize] = useState({ w: 0, h: 0 });

  useEffect(() => {
    onRegionChange?.(bbox);
    // Report once: this map can't pan.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const onLayout = (e: LayoutChangeEvent) => setSize({ w: e.nativeEvent.layout.width, h: e.nativeEvent.layout.height });
  const project = (lng: number, lat: number) => ({
    x: ((lng - bbox[0]) / (bbox[2] - bbox[0])) * size.w,
    y: ((bbox[3] - lat) / (bbox[3] - bbox[1])) * size.h,
  });

  return (
    <View style={StyleSheet.absoluteFill} onLayout={onLayout} testID="fallback-map">
      {size.w > 0 &&
        LOCALITIES.map((l) => {
          const p = project(l.point.lng, l.point.lat);
          return (
            <Text key={l.name} style={[styles.locality, { left: p.x - 40, top: p.y + 22 }]} importantForAccessibility="no">
              {l.name.toUpperCase()}
            </Text>
          );
        })}
      {events.map((e) => (
        <Pin key={e.id} event={e} selected={e.id === selectedId} onPress={() => onSelect(e.id)} pos={size.w ? project(e.location.lng, e.location.lat) : { x: 0, y: 0 }} />
      ))}
    </View>
  );
}

function Pin({ event, selected, onPress, pos }: { event: EventListItem; selected: boolean; onPress: () => void; pos: { x: number; y: number } }) {
  const scale = selected ? 1.2 : 1;
  return (
    <Pressable
      testID={`pin-${event.id}`}
      accessibilityRole="button"
      accessibilityLabel={`${event.title}, ${event.going_count} going`}
      accessibilityState={{ selected }}
      onPress={onPress}
      hitSlop={4}
      style={[
        styles.pin,
        {
          left: pos.x - 20,
          top: pos.y - 20,
          backgroundColor: categoryColors[event.category],
          borderColor: selected ? colors.accent : colors.bg,
          transform: [{ scale }],
          zIndex: selected ? 2 : 1,
        },
      ]}
    >
      <Text style={styles.pinText}>{event.going_count}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  locality: {
    position: 'absolute',
    width: 80,
    textAlign: 'center',
    color: colors.faint,
    fontSize: 9,
    letterSpacing: 1,
  },
  pin: {
    position: 'absolute',
    minWidth: 40,
    height: 40,
    paddingHorizontal: 8,
    borderRadius: 20,
    borderWidth: 3,
    alignItems: 'center',
    justifyContent: 'center',
    shadowColor: '#000',
    shadowOpacity: 0.5,
    shadowRadius: 7,
    shadowOffset: { width: 0, height: 4 },
    elevation: 6,
  },
  pinText: { color: colors.bg, fontSize: 12, fontWeight: '700' },
});
