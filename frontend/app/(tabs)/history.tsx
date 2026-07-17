import React, { useCallback, useEffect, useState } from 'react';
import {
  View, Text, StyleSheet, FlatList, Pressable, RefreshControl, ActivityIndicator,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useFocusEffect, useRouter } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { theme } from '@/src/theme';
import { api, HistoryItem } from '@/src/api';

function formatDate(iso: string) {
  const d = new Date(iso);
  const now = new Date();
  const sameDay = d.toDateString() === now.toDateString();
  const time = d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
  if (sameDay) return `Today · ${time}`;
  return d.toLocaleDateString(undefined, { day: '2-digit', month: 'short', year: 'numeric' }) + ` · ${time}`;
}

export default function HistoryScreen() {
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const [items, setItems] = useState<HistoryItem[] | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const data = await api.history();
      setItems(data);
    } catch (e: any) {
      setError(e?.message || 'Failed to load history');
      setItems([]);
    }
  }, []);

  useFocusEffect(useCallback(() => { load(); }, [load]));

  useEffect(() => { load(); }, [load]);

  const onRefresh = useCallback(async () => {
    setRefreshing(true);
    await load();
    setRefreshing(false);
  }, [load]);

  const clearAll = useCallback(async () => {
    try {
      await api.clearHistory();
      setItems([]);
    } catch {}
  }, []);

  const openItem = useCallback((h: HistoryItem) => {
    router.push({ pathname: '/results', params: { id: h.id } });
  }, [router]);

  if (items === null) {
    return (
      <View style={[styles.root, styles.centerFill]} testID="history-loading">
        <ActivityIndicator color={theme.color.brand} />
      </View>
    );
  }

  return (
    <View style={styles.root} testID="history-screen">
      <View style={[styles.header, { paddingTop: insets.top + theme.space.md }]}>
        <View style={styles.headerRow}>
          <View>
            <Text style={styles.title}>History</Text>
            <Text style={styles.subtitle}>
              {items.length === 0 ? 'No past comparisons yet' : `${items.length} saved comparison${items.length > 1 ? 's' : ''}`}
            </Text>
          </View>
          {items.length > 0 && (
            <Pressable
              onPress={clearAll}
              testID="history-clear-all"
              style={({ pressed }) => [styles.clearBtn, pressed && { opacity: 0.7 }]}
              hitSlop={8}
            >
              <Ionicons name="trash-outline" size={14} color={theme.color.onSurface3} />
              <Text style={styles.clearBtnText}>Clear</Text>
            </Pressable>
          )}
        </View>
      </View>

      {items.length === 0 ? (
        <View style={styles.empty}>
          <View style={styles.emptyIcon}>
            <Ionicons name="receipt-outline" size={40} color={theme.color.onSurface3} />
          </View>
          <Text style={styles.emptyTitle}>No past comparisons</Text>
          <Text style={styles.emptyText}>
            Your saved cheapest cart comparisons will appear here.
          </Text>
          {error && <Text style={styles.errorText}>{error}</Text>}
        </View>
      ) : (
        <FlatList
          data={items}
          keyExtractor={(i) => i.id}
          contentContainerStyle={{
            paddingHorizontal: theme.space.lg,
            paddingBottom: insets.bottom + theme.space.xl,
            paddingTop: theme.space.sm,
          }}
          ItemSeparatorComponent={() => <View style={{ height: theme.space.md }} />}
          refreshControl={
            <RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={theme.color.brand} />
          }
          renderItem={({ item, index }) => (
            <Pressable
              onPress={() => openItem(item)}
              testID={`history-row-${index}`}
              style={({ pressed }) => [styles.card, pressed && { opacity: 0.8 }]}
            >
              <View style={styles.cardTop}>
                <View style={styles.storeCircle}>
                  <Text style={styles.storeInitial}>{item.winner_store.charAt(0)}</Text>
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={styles.cardStore}>{item.winner_store}</Text>
                  <Text style={styles.cardDate}>{formatDate(item.created_at)}</Text>
                </View>
                <View style={styles.priceCol}>
                  <Text style={styles.cardTotal}>€{item.total_price.toFixed(2)}</Text>
                  <View style={styles.savedPill}>
                    <Ionicons name="trending-down" size={10} color={theme.color.brand} />
                    <Text style={styles.savedText}>€{item.savings_vs_worst.toFixed(2)}</Text>
                  </View>
                </View>
              </View>
              <View style={styles.divider} />
              <View style={styles.cardBottom}>
                <Ionicons name="basket-outline" size={13} color={theme.color.onSurface3} />
                <Text style={styles.cardItems} numberOfLines={1}>
                  {item.items_requested.slice(0, 4).join(' · ')}
                  {item.items_requested.length > 4 ? ` · +${item.items_requested.length - 4}` : ''}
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
  root: { flex: 1, backgroundColor: theme.color.surface },
  centerFill: { alignItems: 'center', justifyContent: 'center' },
  header: { paddingHorizontal: theme.space.lg, paddingBottom: theme.space.md },
  headerRow: { flexDirection: 'row', alignItems: 'flex-end', justifyContent: 'space-between' },
  title: { color: theme.color.onSurface, fontSize: 30, fontWeight: '800', letterSpacing: -0.5 },
  subtitle: { color: theme.color.onSurface3, fontSize: 13, marginTop: 4 },
  clearBtn: {
    flexDirection: 'row', alignItems: 'center', gap: 6,
    paddingHorizontal: 10, paddingVertical: 8,
    borderRadius: theme.radius.pill,
    borderWidth: 1, borderColor: theme.color.border,
  },
  clearBtnText: { color: theme.color.onSurface3, fontSize: 12, fontWeight: '600' },
  empty: {
    flex: 1, alignItems: 'center', justifyContent: 'center',
    paddingHorizontal: theme.space.xl,
  },
  emptyIcon: {
    width: 88, height: 88, borderRadius: 44,
    borderWidth: 1, borderColor: theme.color.border,
    alignItems: 'center', justifyContent: 'center',
    backgroundColor: theme.color.surface2,
    marginBottom: theme.space.lg,
  },
  emptyTitle: { color: theme.color.onSurface, fontSize: 17, fontWeight: '700', marginBottom: 6 },
  emptyText: { color: theme.color.onSurface3, fontSize: 13, textAlign: 'center', lineHeight: 20 },
  errorText: { color: theme.color.error, fontSize: 12, marginTop: theme.space.md },
  card: {
    backgroundColor: theme.color.surface2,
    borderRadius: theme.radius.md,
    borderWidth: 1, borderColor: theme.color.border,
    padding: theme.space.lg,
  },
  cardTop: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  storeCircle: {
    width: 40, height: 40, borderRadius: 20,
    alignItems: 'center', justifyContent: 'center',
    backgroundColor: theme.color.brandTint,
    borderWidth: 1, borderColor: 'rgba(0,230,118,0.35)',
  },
  storeInitial: { color: theme.color.brand, fontWeight: '800', fontSize: 16 },
  cardStore: { color: theme.color.onSurface, fontSize: 15, fontWeight: '700' },
  cardDate: { color: theme.color.onSurface3, fontSize: 12, marginTop: 2 },
  priceCol: { alignItems: 'flex-end' },
  cardTotal: { color: theme.color.onSurface, fontSize: 17, fontWeight: '800' },
  savedPill: {
    flexDirection: 'row', alignItems: 'center', gap: 4,
    paddingHorizontal: 8, paddingVertical: 3,
    borderRadius: theme.radius.pill,
    backgroundColor: 'rgba(0,230,118,0.10)',
    marginTop: 4,
  },
  savedText: { color: theme.color.brand, fontSize: 11, fontWeight: '700' },
  divider: {
    height: 1, backgroundColor: theme.color.border,
    marginVertical: theme.space.md,
  },
  cardBottom: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  cardItems: {
    flex: 1, color: theme.color.onSurface2,
    fontSize: 12,
  },
});
