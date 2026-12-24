import { keepPreviousData, useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query';
import type {
  Category,
  EventDetail,
  EventListItem,
  EventListResponse,
  EventsQuery,
  FlagReason,
  LngLatPoint,
  SavedResponse,
} from '@/api/types';
import { useApi } from '@/state/api';

export const keys = {
  events: (q: EventsQuery) => ['events', q] as const,
  allEvents: ['events'] as const,
  event: (id: string) => ['event', id] as const,
  saved: ['saved'] as const,
  venues: (q: string) => ['venues', q] as const,
};

/**
 * Pins for the current view. Previous results stay on screen while the next
 * box or filter loads, so pins don't flicker (Screen 1 AC 2 and 3).
 */
export function useEvents(query: EventsQuery) {
  const api = useApi();
  return useQuery({
    queryKey: keys.events(query),
    queryFn: () => api.listEvents(query),
    placeholderData: keepPreviousData,
    staleTime: 30_000,
  });
}

export function useEvent(id: string, near?: LngLatPoint | null) {
  const api = useApi();
  return useQuery({
    queryKey: [...keys.event(id), near ? `${near.lng.toFixed(3)},${near.lat.toFixed(3)}` : 'nonear'],
    queryFn: () => api.getEvent(id, near ?? undefined),
    staleTime: 15_000,
    retry: (count, err: any) => err?.status !== 404 && count < 2,
  });
}

export function useSaved(enabled: boolean) {
  const api = useApi();
  return useQuery({ queryKey: keys.saved, queryFn: () => api.getSaved(), enabled });
}

type Patch = { going?: boolean; saved?: boolean; going_count?: number };

/** Applies a change to one event everywhere it is cached: map lists, detail and saved. */
export function patchEventEverywhere(qc: QueryClient, id: string, patch: Patch) {
  const apply = <T extends EventListItem | EventDetail>(e: T): T => {
    if (e.id !== id) return e;
    const me = { going: false, saved: false, ...(e.me ?? {}) };
    if (patch.going !== undefined) me.going = patch.going;
    if (patch.saved !== undefined) me.saved = patch.saved;
    return { ...e, me, going_count: patch.going_count ?? e.going_count };
  };
  qc.setQueriesData<EventListResponse>({ queryKey: keys.allEvents }, (old) =>
    old ? { ...old, events: old.events.map(apply) } : old,
  );
  qc.setQueriesData<EventDetail>({ queryKey: ['event', id] }, (old) => (old ? apply(old) : old));
  qc.setQueriesData<SavedResponse>({ queryKey: keys.saved }, (old) =>
    old ? { ...old, events: old.events.map(apply) } : old,
  );
}

function snapshot(qc: QueryClient, id: string) {
  return [
    ...qc.getQueriesData({ queryKey: keys.allEvents }),
    ...qc.getQueriesData({ queryKey: ['event', id] }),
    ...qc.getQueriesData({ queryKey: keys.saved }),
  ];
}

/**
 * "I'm going" and Save: optimistic, rolled back on error, and kept in sync
 * between the map card, the detail screen and the Saved tab (spec A5).
 */
export function useToggleSignal(type: 'going' | 'saved') {
  const api = useApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, on }: { id: string; on: boolean; count: number }) =>
      on ? api.addSignal(id, type) : api.removeSignal(id, type),
    onMutate: async ({ id, on, count }) => {
      await qc.cancelQueries({ queryKey: keys.allEvents });
      await qc.cancelQueries({ queryKey: ['event', id] });
      const snap = snapshot(qc, id);
      if (type === 'going') patchEventEverywhere(qc, id, { going: on, going_count: Math.max(0, count + (on ? 1 : -1)) });
      else patchEventEverywhere(qc, id, { saved: on });
      return { snap };
    },
    onError: (_e, _v, ctx) => {
      ctx?.snap.forEach(([key, data]) => qc.setQueryData(key, data));
    },
    onSuccess: (res, { id }) => {
      patchEventEverywhere(qc, id, { going: res.me.going, saved: res.me.saved, going_count: res.going_count });
      if (type === 'saved') void qc.invalidateQueries({ queryKey: keys.saved });
    },
  });
}

export function useConfirmEvent() {
  const api = useApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.addSignal(id, 'confirm'),
    onSuccess: (_r, id) => qc.invalidateQueries({ queryKey: ['event', id] }),
  });
}

export function useFlagEvent() {
  const api = useApi();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, reason, note }: { id: string; reason: FlagReason; note?: string }) => api.flagEvent(id, reason, note),
    onSuccess: (_r, { id }) => markFlagged(qc, id),
    // 409 means this user already flagged it: show it as done.
    onError: (e: any, { id }) => {
      if (e?.status === 409) markFlagged(qc, id);
    },
  });
}

function markFlagged(qc: QueryClient, id: string) {
  qc.setQueriesData<EventDetail>({ queryKey: ['event', id] }, (old) =>
    old ? { ...old, me: { going: false, saved: false, ...(old.me ?? {}), flagged: true } } : old,
  );
}

export type { Category };
