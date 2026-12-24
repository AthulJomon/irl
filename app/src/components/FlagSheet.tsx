import { Modal, Pressable, StyleSheet, Text, View } from 'react-native';
import type { FlagReason } from '@/api/types';
import { colors } from '@/lib/theme';
import { PrimaryButton } from './ui';

export const FLAG_REASONS: { id: FlagReason; label: string }[] = [
  { id: 'not_happening', label: 'It’s not happening' },
  { id: 'wrong_details', label: 'Wrong time or place' },
  { id: 'not_an_event', label: 'It’s not an event' },
  { id: 'unsafe', label: 'It looks unsafe' },
];

export const FLAG_THANKS = 'Thanks, we’ll check it';

/** Asks for a flag reason (spec Screen 2 AC 6). */
export function FlagSheet({
  visible,
  sent,
  sending,
  error,
  onPick,
  onClose,
}: {
  visible: boolean;
  sent: boolean;
  sending: boolean;
  error: string | null;
  onPick: (r: FlagReason) => void;
  onClose: () => void;
}) {
  return (
    <Modal visible={visible} transparent animationType="slide" onRequestClose={onClose}>
      <Pressable style={styles.scrim} accessibilityLabel="Close" onPress={onClose} />
      <View testID="flag-sheet" style={styles.sheet}>
        {sent ? (
          <>
            <Text style={styles.title}>{FLAG_THANKS}</Text>
            <PrimaryButton label="Done" onPress={onClose} />
          </>
        ) : (
          <>
            <Text style={styles.title}>What’s wrong with it?</Text>
            {FLAG_REASONS.map((r) => (
              <Pressable
                key={r.id}
                testID={`flag-${r.id}`}
                accessibilityRole="button"
                accessibilityLabel={r.label}
                disabled={sending}
                onPress={() => onPick(r.id)}
                style={styles.option}
              >
                <Text style={styles.optionText}>{r.label}</Text>
              </Pressable>
            ))}
            {error ? <Text style={styles.error}>{error}</Text> : null}
          </>
        )}
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  scrim: { flex: 1, backgroundColor: 'rgba(0,0,0,0.5)' },
  sheet: { backgroundColor: colors.surface, padding: 16, paddingBottom: 32, gap: 10, borderTopLeftRadius: 20, borderTopRightRadius: 20 },
  title: { color: colors.text, fontSize: 18, fontWeight: '700', marginBottom: 4 },
  option: { minHeight: 48, borderRadius: 12, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.surface2, justifyContent: 'center', paddingHorizontal: 14 },
  optionText: { color: colors.text, fontSize: 15 },
  error: { color: colors.danger, fontSize: 13 },
});
