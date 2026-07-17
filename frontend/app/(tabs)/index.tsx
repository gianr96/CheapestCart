import React, { useCallback, useState } from 'react';
import {
  View, Text, StyleSheet, TextInput, Pressable, FlatList, KeyboardAvoidingView,
  Platform, Keyboard, TouchableWithoutFeedback,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import * as Haptics from 'expo-haptics';
import { theme } from '@/src/theme';
import { api } from '@/src/api';
import ProcessingOverlay from '@/src/components/ProcessingOverlay';

export default function HomeScreen() {
  const insets = useSafeAreaInsets();
  const router = useRouter();

  const [input, setInput] = useState('');
  const [items, setItems] = useState<string[]>([]);
  const [processing, setProcessing] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const addItem = useCallback((raw?: string) => {
    const value = (raw ?? input).trim();
    if (!value) return;
    setItems((prev) => {
      const exists = prev.some((p) => p.toLowerCase() === value.toLowerCase());
      if (exists) return prev;
      return [...prev, value];
    });
    setInput('');
    Haptics.selectionAsync().catch(() => {});
  }, [input]);

  const removeItem = useCallback((name: string) => {
    setItems((prev) => prev.filter((p) => p !== name));
    Haptics.selectionAsync().catch(() => {});
  }, []);

  const clearAll = useCallback(() => {
    setItems([]);
    Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light).catch(() => {});
  }, []);

  const findCheapest = useCallback(async () => {
    if (items.length === 0) return;
    Keyboard.dismiss();
    setErrorMsg(null);
    setProcessing(true);
    const startedAt = Date.now();
    try {
      const [result] = await Promise.all([
        api.compare(items),
        new Promise((r) => setTimeout(r, 2200)),
      ]);
      // Ensure minimum 2.2s so user experiences the loader
      const elapsed = Date.now() - startedAt;
      if (elapsed < 2200) await new Promise((r) => setTimeout(r, 2200 - elapsed));
      Haptics.notificationAsync(Haptics.NotificationFeedbackType.Success).catch(() => {});
      setProcessing(false);
      router.push({ pathname: '/results', params: { id: result.id } });
    } catch (e: any) {
      setProcessing(false);
      setErrorMsg(e?.message || 'Something went wrong. Please try again.');
      Haptics.notificationAsync(Haptics.NotificationFeedbackType.Error).catch(() => {});
    }
  }, [items, router]);

  return (
    <View style={styles.root} testID="home-screen">
      {/* Header */}
      <View style={[styles.header, { paddingTop: insets.top + theme.space.md }]}>
        <View style={styles.brandRow}>
          <View style={styles.logoBadge}>
            <Ionicons name="flash" size={16} color={theme.color.brand} />
          </View>
          <Text style={styles.brandText}>CheapestCart</Text>
          <View style={styles.pilotPill}>
            <View style={styles.pilotDot} />
            <Text style={styles.pilotText}>EU PILOT</Text>
          </View>
        </View>
        <Text style={styles.title} testID="home-title">Current Cart</Text>
        <Text style={styles.subtitle}>
          {items.length === 0
            ? 'Type an item and add it to your list.'
            : `${items.length} item${items.length > 1 ? 's' : ''} · ready to compare`}
        </Text>
      </View>

      <KeyboardAvoidingView
        style={{ flex: 1 }}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        keyboardVerticalOffset={0}
      >
        {/* Input — outside TouchableWithoutFeedback so touches reach TextInput */}
            <View style={styles.inputWrap}>
              <View style={styles.inputBox}>
                <Ionicons name="search" size={18} color={theme.color.onSurface3} />
                <TextInput
                  testID="grocery-input"
                  value={input}
                  onChangeText={setInput}
                  onSubmitEditing={() => addItem()}
                  returnKeyType="done"
                  blurOnSubmit={false}
                  placeholder="Add item (e.g. Pasta, Milk...)"
                  placeholderTextColor={theme.color.onSurface3}
                  style={styles.input}
                  autoCapitalize="none"
                  autoCorrect={false}
                />
                <Pressable
                  testID="add-item-button"
                  onPress={() => addItem()}
                  style={({ pressed }) => [styles.addBtn, pressed && { opacity: 0.7 }]}
                  hitSlop={8}
                >
                  <Ionicons name="add" size={20} color={theme.color.brandOn} />
                </Pressable>
              </View>
            </View>

        {/* List area — tap here dismisses keyboard */}
        <TouchableWithoutFeedback onPress={Keyboard.dismiss} accessible={false}>
          <View style={{ flex: 1 }}>
            {items.length === 0 ? (
              <View style={styles.emptyWrap} testID="empty-state">
                <View style={styles.emptyIcon}>
                  <Ionicons name="cart-outline" size={44} color={theme.color.onSurface3} />
                </View>
                <Text style={styles.emptyTitle}>Your cart is empty</Text>
                <Text style={styles.emptyText}>
                  Start typing an item above to build your grocery list, then find the cheapest supermarket.
                </Text>
              </View>
            ) : (
              <FlatList
                data={items}
                keyExtractor={(item) => item}
                keyboardShouldPersistTaps="handled"
                testID="cart-list"
                contentContainerStyle={{ paddingHorizontal: theme.space.lg, paddingBottom: 180, paddingTop: theme.space.md }}
                ItemSeparatorComponent={() => <View style={{ height: theme.space.sm }} />}
                ListHeaderComponent={
                  <View style={styles.listHead}>
                    <Text style={styles.listHeadLabel}>ITEMS</Text>
                    <Pressable onPress={clearAll} hitSlop={8} testID="clear-all-button">
                      <Text style={styles.clearText}>Clear all</Text>
                    </Pressable>
                  </View>
                }
                renderItem={({ item, index }) => (
                  <View style={styles.row} testID={`cart-row-${index}`}>
                    <View style={styles.rowIcon}>
                      <Ionicons name="pricetag" size={14} color={theme.color.brand} />
                    </View>
                    <Text style={styles.rowText} numberOfLines={1}>{item}</Text>
                    <Pressable
                      onPress={() => removeItem(item)}
                      hitSlop={12}
                      testID={`remove-${index}`}
                      style={({ pressed }) => [styles.trashBtn, pressed && { opacity: 0.6 }]}
                    >
                      <Ionicons name="close" size={16} color={theme.color.onSurface3} />
                    </Pressable>
                  </View>
                )}
              />
            )}
          </View>
        </TouchableWithoutFeedback>
      </KeyboardAvoidingView>

      {/* Error toast */}
      {errorMsg && (
        <View style={[styles.errorToast, { bottom: 120 + insets.bottom }]} testID="error-toast">
          <Ionicons name="alert-circle" size={16} color={theme.color.error} />
          <Text style={styles.errorText}>{errorMsg}</Text>
        </View>
      )}

      {/* Sticky CTA */}
      <View
        style={[styles.ctaWrap, { paddingBottom: Math.max(insets.bottom + theme.space.sm, theme.space.lg) }]}
        pointerEvents="box-none"
      >
        <Pressable
          testID="find-cheapest-button"
          onPress={findCheapest}
          disabled={items.length === 0 || processing}
          style={({ pressed }) => [
            styles.cta,
            items.length === 0 && styles.ctaDisabled,
            pressed && items.length > 0 && { opacity: 0.9, transform: [{ scale: 0.99 }] },
          ]}
        >
          <Ionicons
            name="sparkles"
            size={18}
            color={items.length === 0 ? theme.color.onSurface3 : theme.color.brandOn}
          />
          <Text
            style={[
              styles.ctaText,
              items.length === 0 && { color: theme.color.onSurface3 },
            ]}
          >
            Find Cheapest Cart
          </Text>
          {items.length > 0 && (
            <View style={styles.ctaBadge}>
              <Text style={styles.ctaBadgeText}>{items.length}</Text>
            </View>
          )}
        </Pressable>
      </View>

      <ProcessingOverlay visible={processing} />
    </View>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: theme.color.surface,
  },
  header: {
    paddingHorizontal: theme.space.lg,
    paddingBottom: theme.space.md,
  },
  brandRow: {
    flexDirection: 'row', alignItems: 'center', gap: 8,
    marginBottom: theme.space.lg,
  },
  logoBadge: {
    width: 28, height: 28, borderRadius: 8,
    backgroundColor: theme.color.brandTint,
    alignItems: 'center', justifyContent: 'center',
    borderWidth: 1, borderColor: 'rgba(0,230,118,0.35)',
  },
  brandText: {
    color: theme.color.onSurface,
    fontSize: 15,
    fontWeight: '700',
    letterSpacing: 0.3,
  },
  pilotPill: {
    marginLeft: 'auto',
    flexDirection: 'row', alignItems: 'center', gap: 6,
    paddingHorizontal: 10, paddingVertical: 4,
    borderRadius: theme.radius.pill,
    backgroundColor: 'rgba(0,230,118,0.08)',
    borderWidth: 1, borderColor: 'rgba(0,230,118,0.25)',
  },
  pilotDot: {
    width: 6, height: 6, borderRadius: 3,
    backgroundColor: theme.color.brand,
  },
  pilotText: {
    color: theme.color.onBrandTint,
    fontSize: 10, fontWeight: '700', letterSpacing: 1,
  },
  title: {
    color: theme.color.onSurface,
    fontSize: 30, fontWeight: '800', letterSpacing: -0.5,
  },
  subtitle: {
    color: theme.color.onSurface3,
    fontSize: 13, marginTop: 4,
  },
  inputWrap: {
    paddingHorizontal: theme.space.lg,
    paddingTop: theme.space.sm,
    paddingBottom: theme.space.md,
  },
  inputBox: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    backgroundColor: theme.color.surface2,
    borderRadius: theme.radius.md,
    borderWidth: 1,
    borderColor: theme.color.border,
    paddingHorizontal: 14,
    height: 52,
  },
  input: {
    flex: 1,
    color: theme.color.onSurface,
    fontSize: 15,
    padding: 0,
  },
  addBtn: {
    width: 34, height: 34,
    borderRadius: 10,
    backgroundColor: theme.color.brand,
    alignItems: 'center', justifyContent: 'center',
  },
  emptyWrap: {
    flex: 1,
    alignItems: 'center', justifyContent: 'center',
    paddingHorizontal: theme.space.xl,
  },
  emptyIcon: {
    width: 88, height: 88, borderRadius: 44,
    borderWidth: 1, borderColor: theme.color.border,
    alignItems: 'center', justifyContent: 'center',
    backgroundColor: theme.color.surface2,
    marginBottom: theme.space.lg,
  },
  emptyTitle: {
    color: theme.color.onSurface,
    fontSize: 17, fontWeight: '700',
    marginBottom: 6,
  },
  emptyText: {
    color: theme.color.onSurface3,
    fontSize: 13, textAlign: 'center', lineHeight: 20,
  },
  listHead: {
    flexDirection: 'row', justifyContent: 'space-between',
    alignItems: 'center',
    paddingHorizontal: 4,
    paddingTop: theme.space.md, paddingBottom: theme.space.sm,
  },
  listHeadLabel: {
    color: theme.color.onSurface3,
    fontSize: 11, fontWeight: '700', letterSpacing: 1.5,
  },
  clearText: {
    color: theme.color.onSurface3,
    fontSize: 12, fontWeight: '600',
  },
  row: {
    flexDirection: 'row', alignItems: 'center',
    backgroundColor: theme.color.surface2,
    borderRadius: theme.radius.md,
    borderWidth: 1, borderColor: theme.color.border,
    paddingHorizontal: 14, height: 56,
    gap: 12,
  },
  rowIcon: {
    width: 28, height: 28, borderRadius: 8,
    alignItems: 'center', justifyContent: 'center',
    backgroundColor: 'rgba(0,230,118,0.08)',
  },
  rowText: {
    flex: 1,
    color: theme.color.onSurface,
    fontSize: 15, fontWeight: '500',
  },
  trashBtn: {
    width: 30, height: 30, borderRadius: 8,
    alignItems: 'center', justifyContent: 'center',
    backgroundColor: theme.color.surface3,
  },
  ctaWrap: {
    position: 'absolute', left: 0, right: 0, bottom: 0,
    paddingHorizontal: theme.space.lg,
    paddingTop: theme.space.md,
    backgroundColor: 'rgba(11,15,25,0.85)',
    borderTopWidth: 1, borderTopColor: theme.color.border,
  },
  cta: {
    height: 56,
    borderRadius: theme.radius.pill,
    backgroundColor: theme.color.brand,
    flexDirection: 'row',
    alignItems: 'center', justifyContent: 'center',
    gap: 10,
    shadowColor: theme.color.brand,
    shadowOpacity: 0.45,
    shadowRadius: 16, shadowOffset: { width: 0, height: 6 },
    elevation: 6,
  },
  ctaDisabled: {
    backgroundColor: theme.color.surface3,
    shadowOpacity: 0,
    elevation: 0,
  },
  ctaText: {
    color: theme.color.brandOn,
    fontSize: 16, fontWeight: '800', letterSpacing: 0.3,
  },
  ctaBadge: {
    minWidth: 22, height: 22, paddingHorizontal: 6,
    borderRadius: 11,
    backgroundColor: 'rgba(5,46,22,0.35)',
    alignItems: 'center', justifyContent: 'center',
  },
  ctaBadgeText: {
    color: theme.color.brandOn,
    fontSize: 12, fontWeight: '700',
  },
  errorToast: {
    position: 'absolute', left: 16, right: 16,
    flexDirection: 'row', alignItems: 'center', gap: 8,
    backgroundColor: theme.color.surface2,
    borderRadius: theme.radius.md,
    borderWidth: 1, borderColor: 'rgba(239,68,68,0.35)',
    paddingHorizontal: 14, paddingVertical: 12,
  },
  errorText: {
    flex: 1, color: theme.color.onSurface,
    fontSize: 13,
  },
});
