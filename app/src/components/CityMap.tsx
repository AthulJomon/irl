import { TurboModuleRegistry } from 'react-native';
import type { BBox, EventListItem } from '@/api/types';
import { FallbackMap } from './FallbackMap';

export interface CityMapProps {
  events: EventListItem[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  /** Called with the visible box after the user pans or zooms. */
  onRegionChange?: (bbox: BBox) => void;
}

/** True when the MapLibre native module is in this build (not in Expo Go or Jest). */
export function hasNativeMap(): boolean {
  try {
    return TurboModuleRegistry.get('MLRNMapViewModule') != null;
  } catch {
    return false;
  }
}

/** The map on screen 1: MapLibre when available, otherwise the plain fallback map. */
export function CityMap(props: CityMapProps) {
  if (hasNativeMap()) {
    // Required lazily so Expo Go and Jest never load the native module.
    const { NativeCityMap } = require('./NativeCityMap') as typeof import('./NativeCityMap');
    return <NativeCityMap {...props} />;
  }
  return <FallbackMap {...props} />;
}
