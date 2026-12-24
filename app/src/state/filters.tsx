import { createContext, useContext, useMemo, useState, type ReactNode } from 'react';
import type { BBox, Category, When } from '@/api/types';
import { CITY_BBOX } from '@/lib/geo';

export type CategoryFilter = Category | 'All';

interface MapFilters {
  when: When;
  category: CategoryFilter;
  q: string;
  bbox: BBox;
  selectedId: string | null;
  setWhen: (w: When) => void;
  setCategory: (c: CategoryFilter) => void;
  setQ: (q: string) => void;
  setBBox: (b: BBox) => void;
  select: (id: string | null) => void;
}

const Ctx = createContext<MapFilters | null>(null);

/**
 * Map filters and selection live above the navigator so going to an event and
 * back keeps them (spec Screen 2 AC: "Back returns to the map with the same
 * filters and selection"). Defaults: Tonight and All (Screen 1 AC 1).
 */
export function MapFiltersProvider({ children }: { children: ReactNode }) {
  const [when, setWhen] = useState<When>('tonight');
  const [category, setCategory] = useState<CategoryFilter>('All');
  const [q, setQ] = useState('');
  const [bbox, setBBox] = useState<BBox>(CITY_BBOX);
  const [selectedId, select] = useState<string | null>(null);
  const value = useMemo(
    () => ({ when, category, q, bbox, selectedId, setWhen, setCategory, setQ, setBBox, select }),
    [when, category, q, bbox, selectedId],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useMapFilters(): MapFilters {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error('useMapFilters must be used inside MapFiltersProvider');
  return ctx;
}
