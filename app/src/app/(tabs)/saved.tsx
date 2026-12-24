import { router } from 'expo-router';
import { FlatList, Pressable, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { PrimaryButton } from '@/components/ui';
import { useSaved } from '@/hooks/queries';
import { visibleSaved } from '@/lib/saved';
import { formatStart } from '@/lib/time';
import { categoryColors, colors } from '@/lib/theme';
import { useAuth } from '@/state/auth';

/** Saved tab (spec A7): saved events, soonest first. */
export default function SavedScreen() {
  const insets = useSafeAreaInsets();
  const { token, requireAuth } = useAuth();
  const saved = useSaved(!!token);
  const list = visibleSaved(saved.data?.events ?? []);

  return (
    <View style={[styles.screen, { paddingTop: insets.top + 16 }]}>
      <Text accessibilityRole="header" style={styles.title}>
        Saved
      </Text>
      {!token ? (
        <View style={{ gap: 12 }}>
          <Text style={styles.body}>Sign in to keep a list of events you want to go to.</Text>
          <PrimaryButton label="Sign in" onPress={() => requireAuth(() => undefined, 'saved')} />
        </View>
      ) : (
        <FlatList
          testID="saved-list"
          data={list}
          keyExtractor={(e) => e.id}
          refreshing={saved.isRefetching}
          onRefresh={() => saved.refetch()}
          contentContainerStyle={{ gap: 10, paddingBottom: 24 }}
          ListEmptyComponent={
            saved.isPending ? undefined : <Text style={styles.body}>Nothing saved yet. Tap the bookmark on an event to keep it here.</Text>
          }
          renderItem={({ item }) => (
            <Pressable
              testID={`saved-${item.id}`}
              accessibilityRole="button"
              accessibilityLabel={`${item.title}, ${formatStart(item.starts_at)}, ${item.locality}`}
              onPress={() => router.push(`/event/${item.id}`)}
              style={styles.row}
            >
              <View style={[styles.bar, { backgroundColor: categoryColors[item.category] }]} />
              <View style={{ flex: 1, gap: 2 }}>
                <Text style={styles.rowTitle}>{item.title}</Text>
                <Text style={styles.rowSub}>
                  {formatStart(item.starts_at)} · {item.locality}
                </Text>
              </View>
            </Pressable>
          )}
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.bg, paddingHorizontal: 16, gap: 16 },
  title: { fontSize: 28, fontWeight: '700', color: colors.text },
  body: { fontSize: 15, color: colors.text2, lineHeight: 22 },
  row: { flexDirection: 'row', gap: 12, alignItems: 'center', minHeight: 64, padding: 12, borderRadius: 14, backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border },
  bar: { width: 4, alignSelf: 'stretch', borderRadius: 2 },
  rowTitle: { fontSize: 16, fontWeight: '600', color: colors.text },
  rowSub: { fontSize: 13, color: colors.muted },
});
