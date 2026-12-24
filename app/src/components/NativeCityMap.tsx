import { Camera, GeoJSONSource, Layer, Map, type CameraRef, type GeoJSONSourceRef, type StyleSpecification } from '@maplibre/maplibre-react-native';
import { useMemo, useRef } from 'react';
import { StyleSheet } from 'react-native';
import { config } from '@/api/config';
import { CATEGORIES } from '@/api/types';
import { CITY_CENTRE } from '@/lib/geo';
import { categoryColors, colors } from '@/lib/theme';
import type { CityMapProps } from './CityMap';

/** Used when EXPO_PUBLIC_MAP_STYLE_URL is empty: a dark background with no tiles. */
const EMPTY_DARK_STYLE: StyleSpecification = {
  version: 8,
  sources: {},
  glyphs: 'https://demotiles.maplibre.org/font/{fontstack}/{range}.pbf',
  layers: [{ id: 'bg', type: 'background', paint: { 'background-color': colors.bg } }],
};

const categoryColorExpr: any = [
  'match',
  ['get', 'category'],
  ...CATEGORIES.flatMap((c) => [c, categoryColors[c]]),
  colors.muted,
];

/**
 * MapLibre map with clustered pins. Pins are filled with the category colour and
 * labelled with the going count; the selected pin is 1.2x larger with an accent
 * border (spec Screen 1).
 */
export function NativeCityMap({ events, selectedId, onSelect, onRegionChange }: CityMapProps) {
  const camera = useRef<CameraRef>(null);
  const source = useRef<GeoJSONSourceRef>(null);

  const data = useMemo<GeoJSON.FeatureCollection>(
    () => ({
      type: 'FeatureCollection',
      features: events.map((e) => ({
        type: 'Feature',
        id: e.id,
        geometry: { type: 'Point', coordinates: [e.location.lng, e.location.lat] },
        properties: {
          id: e.id,
          category: e.category,
          going: e.going_count,
          label: String(e.going_count),
          selected: e.id === selectedId,
        },
      })),
    }),
    [events, selectedId],
  );

  return (
    <Map
      style={StyleSheet.absoluteFill}
      mapStyle={config.mapStyleUrl || EMPTY_DARK_STYLE}
      logo={false}
      attributionPosition={{ bottom: 240, left: 8 }}
      compass={false}
      touchPitch={false}
      onRegionDidChange={(e) => {
        const b = e.nativeEvent.bounds;
        onRegionChange?.([b[0], b[1], b[2], b[3]]);
      }}
    >
      <Camera ref={camera} initialViewState={{ center: [CITY_CENTRE.lng, CITY_CENTRE.lat], zoom: 11.5 }} minZoom={9} maxZoom={18} />
      <GeoJSONSource
        ref={source}
        id="events"
        data={data}
        cluster
        clusterRadius={44}
        clusterMaxZoom={12}
        hitbox={{ top: 10, right: 10, bottom: 10, left: 10 }}
        onPress={async (e) => {
          const f = e.nativeEvent.features[0];
          if (!f) return;
          const p: any = f.properties ?? {};
          if (p.cluster) {
            const zoom = await source.current?.getClusterExpansionZoom(p.cluster_id);
            const [lng, lat] = (f.geometry as GeoJSON.Point).coordinates;
            camera.current?.easeTo({ center: [lng, lat], zoom: zoom ?? 13, duration: 400 });
            return;
          }
          if (p.id) onSelect(String(p.id));
        }}
      >
        <Layer
          type="circle"
          id="clusters"
          filter={['has', 'point_count']}
          paint={{
            'circle-color': colors.surface2,
            'circle-radius': ['step', ['get', 'point_count'], 20, 5, 24, 20, 30],
            'circle-stroke-color': colors.accent,
            'circle-stroke-width': 2,
          }}
        />
        <Layer
          type="symbol"
          id="cluster-count"
          filter={['has', 'point_count']}
          layout={{ 'text-field': ['get', 'point_count_abbreviated'], 'text-size': 13, 'text-allow-overlap': true }}
          paint={{ 'text-color': colors.text }}
        />
        <Layer
          type="circle"
          id="pins"
          filter={['!', ['has', 'point_count']]}
          paint={{
            'circle-color': categoryColorExpr,
            'circle-radius': ['case', ['get', 'selected'], 24, 20],
            'circle-stroke-color': ['case', ['get', 'selected'], colors.accent, colors.bg],
            'circle-stroke-width': 3,
          }}
        />
        <Layer
          type="symbol"
          id="pin-labels"
          filter={['!', ['has', 'point_count']]}
          layout={{ 'text-field': ['get', 'label'], 'text-size': 12, 'text-allow-overlap': true, 'text-font': ['Open Sans Semibold'] }}
          paint={{ 'text-color': colors.bg }}
        />
      </GeoJSONSource>
    </Map>
  );
}
