import { Ionicons } from '@expo/vector-icons';
import { useMutation } from '@tanstack/react-query';
import { router } from 'expo-router';
import { useEffect, useMemo, useRef, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { isApiError } from '@/api';
import { CATEGORIES, type DropCreateBody, type DropPreviewResponse } from '@/api/types';
import { VenuePicker } from '@/components/VenuePicker';
import { Chip, IconButton, PrimaryButton, Segmented, SecondaryButton } from '@/components/ui';
import { nearestLocality } from '@/lib/geo';
import { DROP_NOTE, DROP_SUCCESS_BODY, DROP_SUCCESS_TITLE, dropFormProblems, LINK_RE, type DropForm } from '@/lib/drop';
import { atTime, dayOptions, formatClock, formatStart, istParts, istStartOfDay, parseTime, toIstIso } from '@/lib/time';
import { colors } from '@/lib/theme';
import { useApi } from '@/state/api';
import { useAuth } from '@/state/auth';
import { useUserLocation } from '@/state/location';

type Mode = 'link' | 'manual';

/** Screen 3: Drop an event. */
export default function DropScreen() {
  const insets = useSafeAreaInsets();
  const { token, requireAuth } = useAuth();
  const close = () => (router.canGoBack() ? router.back() : router.replace('/'));

  return (
    <View style={[styles.screen, { paddingTop: insets.top }]}>
      <View style={styles.head}>
        <IconButton testID="drop-close" label="Close" onPress={close} style={{ backgroundColor: colors.surface2 }}>
          <Ionicons name="close" size={20} color={colors.text} />
        </IconButton>
        <Text accessibilityRole="header" style={styles.title}>
          Drop an event
        </Text>
      </View>
      {token ? (
        <DropFormView onDone={close} />
      ) : (
        <View testID="drop-signin" style={styles.gate}>
          <Text style={styles.gateText}>Sign in to drop an event. It only takes your phone number.</Text>
          <PrimaryButton label="Sign in" onPress={() => requireAuth(() => undefined, 'drop')} />
        </View>
      )}
    </View>
  );
}

function DropFormView({ onDone }: { onDone: () => void }) {
  const api = useApi();
  const insets = useSafeAreaInsets();
  const loc = useUserLocation();
  const days = useMemo(() => dayOptions(), []);
  const [mode, setMode] = useState<Mode>('link');
  const [link, setLink] = useState('');
  const [preview, setPreview] = useState<DropPreviewResponse | null>(null);
  const [linkError, setLinkError] = useState<string | null>(null);
  const [form, setForm] = useState<DropForm>({ title: '', dayKey: null, time: '', category: null, place: null });
  const [endsAt, setEndsAt] = useState<string | undefined>();
  const [price, setPrice] = useState<number | undefined>();
  const [pickerOpen, setPickerOpen] = useState(false);
  const lastLink = useRef('');

  const set = (patch: Partial<DropForm>) => setForm((f) => ({ ...f, ...patch }));

  const previewM = useMutation({
    mutationFn: (url: string) => api.previewDrop(url),
    onSuccess: (res) => {
      setPreview(res);
      setLinkError(null);
      const d = res.draft;
      const start = d.starts_at ? new Date(d.starts_at) : null;
      const dayKey = start ? days.find((x) => x.date.getTime() === istStartOfDay(start).getTime())?.key ?? null : null;
      setForm((f) => ({
        title: d.title ?? f.title,
        dayKey: dayKey ?? f.dayKey,
        time: start ? formatClock({ hour: istParts(start).hour, minute: istParts(start).minute }) : f.time,
        category: d.category ?? f.category,
        place:
          d.location && (d.venue_name || d.locality)
            ? { name: d.venue_name ?? d.locality!, locality: d.locality ?? nearestLocality(d.location), location: d.location }
            : f.place,
      }));
      setEndsAt(d.ends_at ?? undefined);
      setPrice(d.price_inr ?? undefined);
    },
    onError: (e) => {
      setPreview(null);
      // 422 could_not_read, a timeout, or anything else: fill it in by hand (Screen 3 AC 1).
      setLinkError(
        isApiError(e, 422)
          ? 'We couldn’t read that link. Fill it in by hand below.'
          : 'That took too long. Fill it in by hand below.',
      );
      setMode('manual');
    },
  });

  // Read the link shortly after it is pasted or typed.
  useEffect(() => {
    const url = link.trim();
    if (!LINK_RE.test(url) || url === lastLink.current) return;
    const t = setTimeout(() => {
      lastLink.current = url;
      previewM.mutate(url);
    }, 600);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [link]);

  const submitM = useMutation({
    mutationFn: (body: DropCreateBody) => api.createDrop(body),
  });

  const problems = dropFormProblems(form);
  const ready = problems.length === 0;
  const existingId = preview?.existing_event_id ?? null;
  const showFields = mode === 'manual' || (!!preview && !existingId);

  const submit = () => {
    if (!ready) return;
    const day = days.find((d) => d.key === form.dayKey)!;
    const starts = atTime(day.date, parseTime(form.time)!);
    const p = form.place!;
    const body: DropCreateBody = {
      title: form.title.trim(),
      category: form.category!,
      starts_at: toIstIso(starts),
      ...(endsAt ? { ends_at: endsAt } : {}),
      ...(p.venue_id ? { venue_id: p.venue_id } : { venue: { name: p.name, location: p.location, locality: p.locality } }),
      ...(price !== undefined ? { price_inr: price } : {}),
      ...(link.trim() && LINK_RE.test(link.trim()) ? { source_url: link.trim() } : {}),
    };
    submitM.mutate(body);
  };

  if (submitM.isSuccess && submitM.data.status !== 'pending') {
    const id = submitM.data.event_id;
    return (
      <View testID="drop-already" style={styles.success}>
        <Text style={styles.successTitle}>It’s already on the map</Text>
        <Text style={styles.successBody}>Someone dropped this one before you, so we added your link to it.</Text>
        <PrimaryButton label="See it" onPress={() => router.replace(`/event/${id}`)} />
      </View>
    );
  }

  if (submitM.isSuccess) {
    return (
      <View testID="drop-success" style={styles.success}>
        <View style={styles.tick}>
          <Ionicons name="checkmark" size={34} color={colors.onAccent} />
        </View>
        <Text style={styles.successTitle}>{DROP_SUCCESS_TITLE}</Text>
        <Text style={styles.successBody}>{DROP_SUCCESS_BODY}</Text>
        <SecondaryButton label="Back to map" onPress={onDone} />
      </View>
    );
  }

  return (
    <>
      <ScrollView contentContainerStyle={styles.body} keyboardShouldPersistTaps="handled">
        <Segmented
          label="How to add"
          options={[
            { id: 'link', label: 'Paste a link' },
            { id: 'manual', label: 'Fill it in' },
          ]}
          value={mode}
          onChange={setMode}
          testIDPrefix="mode"
        />

        {mode === 'link' ? (
          <View style={{ gap: 8 }}>
            <Text style={styles.label}>Paste an Instagram, X or event-page link</Text>
            <TextInput
              testID="drop-link"
              accessibilityLabel="Event link"
              placeholder="https://instagram.com/p/…"
              placeholderTextColor={colors.muted}
              autoCapitalize="none"
              autoCorrect={false}
              keyboardType="url"
              value={link}
              onChangeText={setLink}
              style={styles.input}
            />
            <Text style={styles.help}>We read the post and fill in the name, time and place for you. You check it before it goes on the map.</Text>
            {previewM.isPending ? (
              <View style={styles.previewBox}>
                <ActivityIndicator color={colors.accent} />
                <Text style={styles.help}>Reading the post…</Text>
              </View>
            ) : null}
            {preview && existingId ? (
              <View testID="drop-existing" style={styles.previewBox}>
                <Text style={styles.previewTag}>Already on the map</Text>
                <Text style={styles.previewTitle}>{preview.draft.title}</Text>
                <Text style={styles.help}>Someone dropped this one already, so we’ll count your link towards it.</Text>
                <PrimaryButton label="See it" onPress={() => router.replace(`/event/${existingId}`)} />
              </View>
            ) : preview ? (
              <View testID="drop-preview" style={styles.previewBox}>
                <Text style={styles.previewTag}>Auto-filled preview</Text>
                <Text style={styles.previewTitle}>{preview.draft.title ?? 'Untitled event'}</Text>
                <Text style={styles.previewLine}>
                  {preview.draft.starts_at ? formatStart(preview.draft.starts_at) : 'Time not found'}
                  {preview.draft.locality ? ` · ${preview.draft.locality}` : ''}
                </Text>
                <Text style={styles.help}>Category guess: {preview.draft.category ?? 'none'} · edit anything below</Text>
              </View>
            ) : null}
          </View>
        ) : linkError ? (
          <Text testID="drop-link-error" style={styles.warn}>
            {linkError}
          </Text>
        ) : null}

        {showFields ? (
          <>
            <View style={{ gap: 8 }}>
              <Text style={styles.label}>What’s happening?</Text>
              <TextInput
                testID="drop-name"
                accessibilityLabel="Event name"
                placeholder="e.g. Terrace jam session"
                placeholderTextColor={colors.muted}
                value={form.title}
                onChangeText={(title) => set({ title })}
                style={styles.input}
              />
            </View>
            <View style={{ gap: 8 }}>
              <Text style={styles.label}>Day</Text>
              <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 8 }} accessibilityLabel="Day">
                {days.map((d) => (
                  <Chip key={d.key} testID={`day-${d.key}`} label={d.label} on={form.dayKey === d.key} onPress={() => set({ dayKey: d.key })} />
                ))}
              </ScrollView>
            </View>
            <View style={{ gap: 8 }}>
              <Text style={styles.label}>Time</Text>
              <TextInput
                testID="drop-time"
                accessibilityLabel="Start time"
                placeholder="7:00 PM"
                placeholderTextColor={colors.muted}
                value={form.time}
                onChangeText={(time) => set({ time })}
                style={styles.input}
              />
              {form.time && problems.includes('time') ? (
                <Text style={styles.warn}>{parseTime(form.time) ? 'That time has already passed.' : 'Try a time like 7:00 PM.'}</Text>
              ) : null}
            </View>
            <View style={{ gap: 8 }}>
              <Text style={styles.label}>Vibe</Text>
              <View accessibilityLabel="Category" style={styles.cats}>
                {CATEGORIES.map((c) => (
                  <Chip key={c} testID={`cat-${c}`} label={c} on={form.category === c} onPress={() => set({ category: c })} />
                ))}
              </View>
            </View>
            <Pressable
              testID="drop-place"
              accessibilityRole="button"
              accessibilityLabel={form.place ? `Place: ${form.place.name}, ${form.place.locality}. Change` : 'Pin the place on the map'}
              onPress={() => setPickerOpen(true)}
              style={styles.place}
            >
              <Ionicons name="location-outline" size={20} color={colors.accent} />
              <Text style={styles.placeText}>{form.place ? form.place.name : 'Pin the place on the map'}</Text>
              {form.place ? <Text style={styles.help}>{form.place.locality}</Text> : null}
            </Pressable>
          </>
        ) : null}
        {submitM.isError ? <Text style={styles.warn}>Couldn’t put it on the map. Try again.</Text> : null}
      </ScrollView>

      <View style={[styles.footer, { paddingBottom: 20 + insets.bottom }]}>
        <PrimaryButton
          testID="drop-submit"
          label="Put it on the map"
          disabled={!ready || !showFields}
          loading={submitM.isPending}
          onPress={submit}
          style={{ minHeight: 52 }}
        />
        <Text style={styles.note}>{DROP_NOTE}</Text>
      </View>

      <VenuePicker
        visible={pickerOpen}
        near={loc.status === 'granted' ? loc.position : null}
        onClose={() => setPickerOpen(false)}
        onPick={(place) => {
          set({ place });
          setPickerOpen(false);
        }}
      />
    </>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg },
  head: { flexDirection: 'row', alignItems: 'center', gap: 12, padding: 16 },
  title: { fontSize: 24, fontWeight: '700', color: colors.text },
  gate: { padding: 16, gap: 16 },
  gateText: { color: colors.text2, fontSize: 15, lineHeight: 22 },
  body: { paddingHorizontal: 16, paddingBottom: 24, gap: 16 },
  label: { fontSize: 13, fontWeight: '600', color: colors.text2 },
  input: { height: 48, paddingHorizontal: 14, borderRadius: 12, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.surface, color: colors.text, fontSize: 15 },
  help: { fontSize: 13, lineHeight: 19, color: colors.muted },
  warn: { fontSize: 13, color: '#F5C451' },
  previewBox: { backgroundColor: colors.surface, borderWidth: 1, borderStyle: 'dashed', borderColor: colors.borderStrong, borderRadius: 14, padding: 14, gap: 8 },
  previewTag: { fontSize: 11, fontWeight: '700', letterSpacing: 0.8, textTransform: 'uppercase', color: colors.accent },
  previewTitle: { fontSize: 18, fontWeight: '700', color: colors.text },
  previewLine: { fontSize: 14, color: colors.text2 },
  cats: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  place: { minHeight: 56, borderRadius: 12, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.surface, flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 14 },
  placeText: { flex: 1, color: colors.text, fontSize: 15 },
  footer: { paddingHorizontal: 16, paddingTop: 12, borderTopWidth: 1, borderTopColor: colors.divider, gap: 8 },
  note: { fontSize: 12, color: colors.muted, textAlign: 'center' },
  success: { flex: 1, paddingHorizontal: 24, paddingBottom: 80, alignItems: 'center', justifyContent: 'center', gap: 14 },
  tick: { width: 72, height: 72, borderRadius: 36, backgroundColor: colors.accent, alignItems: 'center', justifyContent: 'center' },
  successTitle: { fontSize: 24, fontWeight: '700', color: colors.text, textAlign: 'center' },
  successBody: { fontSize: 15, lineHeight: 22, color: colors.text2, textAlign: 'center' },
});

