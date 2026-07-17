import React, { useEffect, useState } from 'react';
import {
  View, Text, StyleSheet, ScrollView, Pressable, ActivityIndicator, Dimensions, Linking,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { LinearGradient } from 'expo-linear-gradient';
import { BlurView } from 'expo-blur';
import * as WebBrowser from 'expo-web-browser';
import * as Haptics from 'expo-haptics';
import { Ionicons } from '@expo/vector-icons';
import { theme } from '@/src/theme';
import { api, HistoryItem, StoreCart } from '@/src/api';

const { width } = Dimensions.get('window');
const ALT_CARD_WIDTH = width * 0.72;

const openMap = (store: StoreCart, e?: any) => {
  if (e?.stopPropagation) e.stopPropagation();
  const query = store.chain || store.store_name;
  Linking.openURL(`https://www.google.com/maps/search/?api=1&query=supermercato+${encodeURIComponent(query)}`).catch(() => {});
};

export default function ResultsScreen() {
  const insets = useSafeAreaInsets();
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id: string }>();

  const [data, setData] = useState<HistoryItem | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const list = await api.history();
        const found = list.find((h) => h.id === id);
        if (!alive) return;
        if (!found) {
          setError('Comparison not found');
        } else {
          setData(found);
        }
      } catch (e: any) {
        if (alive) setError(e?.message || 'Failed to load comparison');
      }
    })();
    return () => { alive = false; };
  }, [id]);

  if (error) {
    return (
      <View style={[styles.root, styles.center]}>
        <Text style={styles.errorText}>{error}</Text>
        <Pressable style={styles.backBtn} onPress={() => router.back()}>
          <Text style={styles.backBtnText}>Go back</Text>
        </Pressable>
      </View>
    );
  }

  if (!data) {
    return (
      <View style={[styles.root, styles.center]} testID="results-loading">
        <ActivityIndicator color={theme.color.brand} />
      </View>
    );
  }

  const [winner, ...alternates] = data.stores;

  const openAffiliate = async (url: string, storeId: string) => {
    Haptics.selectionAsync().catch(() => {});
    // Fire-and-forget click tracking so partner conversion is provable
    if (data) {
      api.trackClick(data.id, storeId).catch(() => {});
    }
    try {
      await WebBrowser.openBrowserAsync(url, {
        toolbarColor: theme.color.surface,
        controlsColor: theme.color.brand,
      });
    } catch {}
  };

  return (
    <View style={styles.root} testID="results-screen">
      <ScrollView
        contentContainerStyle={{ paddingBottom: insets.bottom + 100 }}
        showsVerticalScrollIndicator={false}
      >
        {/* Top bar */}
        <View style={[styles.topBar, { paddingTop: insets.top + theme.space.md }]}>
          <Pressable
            testID="results-back"
            onPress={() => router.back()}
            style={({ pressed }) => [styles.iconBtn, pressed && { opacity: 0.7 }]}
            hitSlop={10}
          >
            <Ionicons name="chevron-back" size={20} color={theme.color.onSurface} />
          </Pressable>
          <Text style={styles.topBarTitle}>Winner Dashboard</Text>
          <View style={styles.iconBtn} />
        </View>

        {/* Winner Hero */}
        <View style={styles.heroWrap}>
          <LinearGradient
            colors={['rgba(0,230,118,0.25)', 'rgba(0,230,118,0.05)', 'rgba(11,15,25,0)']}
            start={{ x: 0, y: 0 }}
            end={{ x: 1, y: 1 }}
            style={StyleSheet.absoluteFillObject}
          />
          {/* Decorative grid */}
          <View style={styles.gridDeco} pointerEvents="none">
            {Array.from({ length: 8 }).map((_, i) => (
              <View key={`h-${i}`} style={[styles.gridLineH, { top: (i * 100) / 7 + '%' as any }]} />
            ))}
            {Array.from({ length: 8 }).map((_, i) => (
              <View key={`v-${i}`} style={[styles.gridLineV, { left: (i * 100) / 7 + '%' as any }]} />
            ))}
          </View>

          <BlurView intensity={30} tint="dark" style={styles.heroCard}>
            <View style={styles.badgeRow}>
              <View style={styles.bestBadge} testID="best-match-badge">
                <Ionicons name="trophy" size={12} color={theme.color.brandOn} />
                <Text style={styles.bestBadgeText}>BEST MATCH</Text>
              </View>
              <View style={styles.rankPill}>
                <Text style={styles.rankPillText}>#1 of {data.stores.length}</Text>
              </View>
            </View>

            <View style={styles.storeRow}>
              <View style={styles.storeAvatar}>
                <Text style={styles.storeAvatarText}>{winner.store_name.charAt(0)}</Text>
              </View>
              <View style={{ flex: 1 }}>
                <Text style={styles.storeName} testID="winner-store-name">{winner.store_name}</Text>
                <Text style={styles.storeTagline}>{winner.tagline}</Text>
              </View>
              <Pressable
                onPress={(e) => openMap(winner, e)}
                style={({ pressed }) => [styles.mapBtnWinner, pressed && { opacity: 0.7 }]}
                hitSlop={12}
              >
                <Ionicons name="location" size={14} color={theme.color.brandOn} />
                <Text style={styles.mapBtnWinnerText}>Map</Text>
              </Pressable>
            </View>

            <View style={styles.priceBlock}>
              <Text style={styles.priceLabel}>TOTAL CART PRICE</Text>
              <View style={styles.priceRow}>
                <Text style={styles.currency}>€</Text>
                <Text style={styles.priceValue} testID="winner-total-price">
                  {winner.total_price.toFixed(2)}
                </Text>
              </View>
              <View style={styles.savingsRow}>
                <View style={styles.savingsPill}>
                  <Ionicons name="trending-down" size={12} color={theme.color.brand} />
                  <Text style={styles.savingsText}>
                    You save €{data.savings_vs_worst.toFixed(2)} vs. most expensive
                  </Text>
                </View>
              </View>
            </View>

            <Pressable
              testID="shop-winner-button"
              onPress={() => openAffiliate(winner.affiliate_url, winner.store_id)}
              style={({ pressed }) => [styles.shopCta, pressed && { opacity: 0.9, transform: [{ scale: 0.99 }] }]}
            >
              <Ionicons name="bag-handle" size={16} color={theme.color.brandOn} />
              <Text style={styles.shopCtaText}>Shop this cart at {winner.store_name}</Text>
              <Ionicons name="arrow-forward" size={16} color={theme.color.brandOn} />
            </Pressable>
            <Text style={styles.affiliateDisclosure}>
              Supports CheapestCart via affiliate link
            </Text>
          </BlurView>
        </View>

        {/* Alternatives */}
        {alternates.length > 0 && (
          <View style={styles.section}>
            <View style={styles.sectionHead}>
              <Text style={styles.sectionTitle}>Alternative Carts</Text>
              <Text style={styles.sectionHint}>Scroll →</Text>
            </View>
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              contentContainerStyle={{ paddingHorizontal: theme.space.lg, gap: theme.space.md }}
              testID="alternatives-scroll"
            >
              {alternates.map((store, i) => (
                <AlternateCard
                  key={store.store_id}
                  store={store}
                  rank={i + 2}
                  winnerPrice={winner.total_price}
                  onShop={() => openAffiliate(store.affiliate_url, store.store_id)}
                />
              ))}
            </ScrollView>
          </View>
        )}

        {/* Item breakdown */}
        <View style={styles.section}>
          <View style={styles.sectionHead}>
            <Text style={styles.sectionTitle}>Item Breakdown</Text>
            <Text style={styles.sectionHint}>at {winner.store_name}</Text>
          </View>

          <View style={styles.breakdownCard}>
            {winner.items.map((it, idx) => (
              <View key={`${it.query}-${idx}`}>
                <View style={styles.breakRow} testID={`breakdown-row-${idx}`}>
                  <View style={styles.breakLeft}>
                    <View style={[styles.matchDot, !it.matched && { backgroundColor: theme.color.warning }]} />
                    <View style={{ flex: 1 }}>
                      <Text style={styles.breakQuery}>{it.query}</Text>
                      <Text style={styles.breakNorm} numberOfLines={1}>
                        {it.matched ? it.normalized : 'No match found'}
                      </Text>
                    </View>
                  </View>
                  <Text style={[styles.breakPrice, !it.matched && { color: theme.color.onSurface3 }]}>
                    {it.matched ? `€${it.price.toFixed(2)}` : '—'}
                  </Text>
                </View>
                {idx < winner.items.length - 1 && <View style={styles.breakDivider} />}
              </View>
            ))}
            <View style={styles.totalRow}>
              <Text style={styles.totalLabel}>Total</Text>
              <Text style={styles.totalValue} testID="breakdown-total">€{winner.total_price.toFixed(2)}</Text>
            </View>
          </View>
        </View>

        {/* Comparison summary */}
        <View style={styles.section}>
          <View style={styles.sectionHead}>
            <Text style={styles.sectionTitle}>All Stores</Text>
          </View>
          <View style={styles.allStores}>
            {data.stores.map((s, i) => (
              <View key={s.store_id} style={styles.allRow} testID={`allstore-${s.store_id}`}>
                <View style={styles.allRankBox}>
                  <Text style={[styles.allRank, i === 0 && { color: theme.color.brand }]}>#{i + 1}</Text>
                </View>
                <View style={{ flex: 1 }}>
                  <Text style={styles.allName}>{s.store_name}</Text>
                  <Text style={styles.allTag}>{s.tagline}</Text>
                </View>
                <Pressable
                  onPress={(e) => openMap(s, e)}
                  style={({ pressed }) => [styles.mapBtnAll, pressed && { opacity: 0.7 }]}
                  hitSlop={10}
                >
                  <Ionicons name="location-outline" size={16} color={theme.color.onSurface2} />
                </Pressable>
                <Text style={[styles.allPrice, i === 0 && { color: theme.color.brand }, { marginLeft: 8 }]}>
                  €{s.total_price.toFixed(2)}
                </Text>
              </View>
            ))}
          </View>
        </View>
      </ScrollView>

      {/* Bottom action */}
      <View style={[styles.bottomBar, { paddingBottom: Math.max(insets.bottom + 8, 16) }]}>
        <Pressable
          testID="new-comparison-button"
          onPress={() => router.replace('/(tabs)')}
          style={({ pressed }) => [styles.bottomBtn, pressed && { opacity: 0.9 }]}
        >
          <Ionicons name="refresh" size={16} color={theme.color.brandOn} />
          <Text style={styles.bottomBtnText}>New Comparison</Text>
        </Pressable>
      </View>
    </View>
  );
}

function AlternateCard({ store, rank, winnerPrice, onShop }: { store: StoreCart; rank: number; winnerPrice: number; onShop: () => void }) {
  const diff = store.total_price - winnerPrice;
  return (
    <View style={styles.altCard} testID={`alt-card-${store.store_id}`}>
      <View style={styles.altHead}>
        <View style={[styles.storeAvatarSmall]}>
          <Text style={styles.storeAvatarSmallText}>{store.store_name.charAt(0)}</Text>
        </View>
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
          <Pressable
            onPress={(e) => openMap(store, e)}
            style={({ pressed }) => [styles.mapBtnAlt, pressed && { opacity: 0.7 }]}
            hitSlop={8}
          >
            <Ionicons name="location-outline" size={14} color={theme.color.brand} />
          </Pressable>
          <View style={styles.rankPillSmall}>
            <Text style={styles.rankPillTextSmall}>#{rank}</Text>
          </View>
        </View>
      </View>
      <Text style={styles.altStoreName}>{store.store_name}</Text>
      <Text style={styles.altTagline}>{store.tagline}</Text>

      <View style={styles.altPriceRow}>
        <Text style={styles.altCurrency}>€</Text>
        <Text style={styles.altPrice}>{store.total_price.toFixed(2)}</Text>
      </View>
      <View style={styles.altDiffPill}>
        <Ionicons name="trending-up" size={12} color={theme.color.warning} />
        <Text style={styles.altDiffText}>+€{diff.toFixed(2)} vs winner</Text>
      </View>

      <Pressable
        testID={`shop-alt-${store.store_id}`}
        onPress={onShop}
        style={({ pressed }) => [styles.altShopBtn, pressed && { opacity: 0.7 }]}
      >
        <Text style={styles.altShopText}>Shop</Text>
        <Ionicons name="arrow-forward" size={13} color={theme.color.brand} />
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: theme.color.surface },
  center: { alignItems: 'center', justifyContent: 'center' },
  errorText: { color: theme.color.error, fontSize: 14, marginBottom: theme.space.md },
  backBtn: {
    paddingHorizontal: 16, paddingVertical: 10,
    borderRadius: theme.radius.pill,
    backgroundColor: theme.color.surface2,
    borderWidth: 1, borderColor: theme.color.border,
  },
  backBtnText: { color: theme.color.onSurface, fontWeight: '600' },
  topBar: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: theme.space.lg,
    paddingBottom: theme.space.sm,
  },
  iconBtn: {
    width: 36, height: 36, borderRadius: 10,
    alignItems: 'center', justifyContent: 'center',
    backgroundColor: theme.color.surface2,
    borderWidth: 1, borderColor: theme.color.border,
  },
  topBarTitle: {
    color: theme.color.onSurface,
    fontSize: 14, fontWeight: '700', letterSpacing: 0.2,
  },
  heroWrap: {
    marginHorizontal: theme.space.lg,
    marginTop: theme.space.md,
    borderRadius: theme.radius.lg,
    overflow: 'hidden',
    backgroundColor: '#0F1526',
    borderWidth: 1, borderColor: 'rgba(0,230,118,0.25)',
  },
  gridDeco: { ...StyleSheet.absoluteFillObject, opacity: 0.3 },
  gridLineH: { position: 'absolute', left: 0, right: 0, height: 1, backgroundColor: 'rgba(0,230,118,0.06)' },
  gridLineV: { position: 'absolute', top: 0, bottom: 0, width: 1, backgroundColor: 'rgba(0,230,118,0.06)' },
  heroCard: {
    padding: theme.space.xl,
    overflow: 'hidden',
  },
  badgeRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: theme.space.lg,
  },
  bestBadge: {
    flexDirection: 'row', alignItems: 'center', gap: 6,
    paddingHorizontal: 10, paddingVertical: 5,
    borderRadius: theme.radius.pill,
    backgroundColor: theme.color.brand,
  },
  bestBadgeText: {
    color: theme.color.brandOn,
    fontSize: 10, fontWeight: '800', letterSpacing: 1.2,
  },
  rankPill: {
    paddingHorizontal: 10, paddingVertical: 4,
    borderRadius: theme.radius.pill,
    backgroundColor: 'rgba(255,255,255,0.06)',
    borderWidth: 1, borderColor: 'rgba(255,255,255,0.1)',
  },
  rankPillText: { color: theme.color.onSurface2, fontSize: 11, fontWeight: '700' },
  storeRow: { flexDirection: 'row', alignItems: 'center', gap: 12, marginBottom: theme.space.xl },
  storeAvatar: {
    width: 52, height: 52, borderRadius: 26,
    alignItems: 'center', justifyContent: 'center',
    backgroundColor: theme.color.brandTint,
    borderWidth: 1, borderColor: 'rgba(0,230,118,0.4)',
  },
  storeAvatarText: { color: theme.color.brand, fontSize: 22, fontWeight: '800' },
  storeName: { color: theme.color.onSurface, fontSize: 22, fontWeight: '800', letterSpacing: -0.3 },
  storeTagline: { color: theme.color.onSurface3, fontSize: 12, marginTop: 2 },
  priceBlock: {},
  priceLabel: {
    color: theme.color.onSurface3,
    fontSize: 10, fontWeight: '700', letterSpacing: 1.5,
    marginBottom: 6,
  },
  priceRow: { flexDirection: 'row', alignItems: 'baseline' },
  currency: { color: theme.color.brand, fontSize: 24, fontWeight: '700', marginRight: 4 },
  priceValue: {
    color: theme.color.brand,
    fontSize: 52, fontWeight: '800', letterSpacing: -1.5,
    lineHeight: 56,
  },
  savingsRow: { marginTop: theme.space.md },
  savingsPill: {
    alignSelf: 'flex-start',
    flexDirection: 'row', alignItems: 'center', gap: 6,
    paddingHorizontal: 10, paddingVertical: 6,
    borderRadius: theme.radius.pill,
    backgroundColor: 'rgba(0,230,118,0.08)',
    borderWidth: 1, borderColor: 'rgba(0,230,118,0.25)',
  },
  savingsText: { color: theme.color.brand, fontSize: 12, fontWeight: '700' },

  shopCta: {
    marginTop: theme.space.xl,
    height: 52,
    borderRadius: theme.radius.pill,
    backgroundColor: theme.color.brand,
    flexDirection: 'row',
    alignItems: 'center', justifyContent: 'center',
    gap: 8,
    paddingHorizontal: theme.space.lg,
    shadowColor: theme.color.brand,
    shadowOpacity: 0.35, shadowRadius: 14, shadowOffset: { width: 0, height: 6 },
    elevation: 6,
  },
  shopCtaText: {
    color: theme.color.brandOn,
    fontSize: 14, fontWeight: '800', letterSpacing: 0.2,
    flexShrink: 1,
  },
  affiliateDisclosure: {
    color: theme.color.onSurface3,
    fontSize: 10,
    textAlign: 'center',
    marginTop: theme.space.sm,
    letterSpacing: 0.2,
  },

  section: { marginTop: theme.space.xl },
  sectionHead: {
    flexDirection: 'row', justifyContent: 'space-between', alignItems: 'baseline',
    paddingHorizontal: theme.space.lg,
    marginBottom: theme.space.md,
  },
  sectionTitle: { color: theme.color.onSurface, fontSize: 15, fontWeight: '700' },
  sectionHint: { color: theme.color.onSurface3, fontSize: 11, fontWeight: '600' },

  altCard: {
    width: ALT_CARD_WIDTH,
    padding: theme.space.lg,
    borderRadius: theme.radius.md,
    backgroundColor: theme.color.surface2,
    borderWidth: 1, borderColor: theme.color.border,
  },
  altHead: { flexDirection: 'row', justifyContent: 'space-between', marginBottom: theme.space.md },
  storeAvatarSmall: {
    width: 36, height: 36, borderRadius: 18,
    alignItems: 'center', justifyContent: 'center',
    backgroundColor: theme.color.surface3,
  },
  storeAvatarSmallText: { color: theme.color.onSurface, fontSize: 14, fontWeight: '800' },
  rankPillSmall: {
    paddingHorizontal: 10, paddingVertical: 3,
    borderRadius: theme.radius.pill,
    backgroundColor: theme.color.surface3,
    alignSelf: 'flex-start',
  },
  rankPillTextSmall: { color: theme.color.onSurface2, fontSize: 10, fontWeight: '700' },
  altStoreName: { color: theme.color.onSurface, fontSize: 18, fontWeight: '700' },
  altTagline: { color: theme.color.onSurface3, fontSize: 11, marginTop: 2, marginBottom: theme.space.md },
  altPriceRow: { flexDirection: 'row', alignItems: 'baseline' },
  altCurrency: { color: theme.color.onSurface, fontSize: 16, fontWeight: '700', marginRight: 2 },
  altPrice: { color: theme.color.onSurface, fontSize: 30, fontWeight: '800', letterSpacing: -0.8 },
  altDiffPill: {
    marginTop: theme.space.md,
    flexDirection: 'row', alignItems: 'center', gap: 5,
    paddingHorizontal: 8, paddingVertical: 4,
    borderRadius: theme.radius.pill,
    backgroundColor: 'rgba(245,158,11,0.10)',
    alignSelf: 'flex-start',
  },
  altDiffText: { color: theme.color.warning, fontSize: 11, fontWeight: '700' },

  altShopBtn: {
    marginTop: theme.space.md,
    height: 36,
    borderRadius: theme.radius.pill,
    borderWidth: 1,
    borderColor: 'rgba(0,230,118,0.35)',
    backgroundColor: 'rgba(0,230,118,0.06)',
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
  },
  altShopText: {
    color: theme.color.brand,
    fontSize: 13,
    fontWeight: '700',
    letterSpacing: 0.2,
  },

  breakdownCard: {
    marginHorizontal: theme.space.lg,
    backgroundColor: theme.color.surface2,
    borderRadius: theme.radius.md,
    borderWidth: 1, borderColor: theme.color.border,
    paddingHorizontal: theme.space.lg,
    paddingVertical: theme.space.sm,
  },
  breakRow: {
    flexDirection: 'row', alignItems: 'center',
    paddingVertical: theme.space.md,
    gap: 12,
  },
  breakLeft: { flexDirection: 'row', alignItems: 'center', flex: 1, gap: 10 },
  matchDot: { width: 8, height: 8, borderRadius: 4, backgroundColor: theme.color.brand },
  breakQuery: { color: theme.color.onSurface, fontSize: 14, fontWeight: '600' },
  breakNorm: { color: theme.color.onSurface3, fontSize: 11, marginTop: 2 },
  breakPrice: { color: theme.color.onSurface, fontSize: 15, fontWeight: '700' },
  breakDivider: { height: 1, backgroundColor: theme.color.border },
  totalRow: {
    flexDirection: 'row', justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: theme.space.md,
    borderTopWidth: 1, borderTopColor: theme.color.borderStrong,
    marginTop: 4,
  },
  totalLabel: { color: theme.color.onSurface2, fontSize: 13, fontWeight: '700', letterSpacing: 0.4 },
  totalValue: { color: theme.color.brand, fontSize: 20, fontWeight: '800' },

  allStores: {
    marginHorizontal: theme.space.lg,
    backgroundColor: theme.color.surface2,
    borderRadius: theme.radius.md,
    borderWidth: 1, borderColor: theme.color.border,
    overflow: 'hidden',
  },
  allRow: {
    flexDirection: 'row', alignItems: 'center',
    padding: theme.space.lg, gap: 12,
    borderBottomWidth: 1, borderBottomColor: theme.color.border,
  },
  allRankBox: {
    width: 36, height: 36, borderRadius: 10,
    alignItems: 'center', justifyContent: 'center',
    backgroundColor: theme.color.surface3,
  },
  allRank: { color: theme.color.onSurface, fontSize: 12, fontWeight: '800' },
  allName: { color: theme.color.onSurface, fontSize: 14, fontWeight: '700' },
  allTag: { color: theme.color.onSurface3, fontSize: 11, marginTop: 2 },
  allPrice: { color: theme.color.onSurface, fontSize: 16, fontWeight: '800' },

  bottomBar: {
    position: 'absolute', left: 0, right: 0, bottom: 0,
    paddingHorizontal: theme.space.lg,
    paddingTop: theme.space.md,
    backgroundColor: 'rgba(11,15,25,0.92)',
    borderTopWidth: 1, borderTopColor: theme.color.border,
  },
  bottomBtn: {
    height: 52,
    borderRadius: theme.radius.pill,
    backgroundColor: theme.color.brand,
    flexDirection: 'row', alignItems: 'center', justifyContent: 'center',
    gap: 8,
    shadowColor: theme.color.brand,
    shadowOpacity: 0.35, shadowRadius: 14, shadowOffset: { width: 0, height: 6 },
    elevation: 6,
  },
  bottomBtnText: { color: theme.color.brandOn, fontSize: 15, fontWeight: '800' },
  mapBtnWinner: {
    flexDirection: 'row', alignItems: 'center', gap: 4,
    backgroundColor: theme.color.brand,
    paddingHorizontal: 12, paddingVertical: 6,
    borderRadius: theme.radius.pill,
  },
  mapBtnWinnerText: {
    color: theme.color.brandOn, fontSize: 11, fontWeight: '800', letterSpacing: 0.5,
  },
  mapBtnAlt: {
    width: 26, height: 26, borderRadius: 13,
    backgroundColor: 'rgba(0,230,118,0.1)',
    alignItems: 'center', justifyContent: 'center',
    borderWidth: 1, borderColor: 'rgba(0,230,118,0.25)',
  },
  mapBtnAll: {
    width: 30, height: 30, borderRadius: 15,
    backgroundColor: theme.color.surface3,
    alignItems: 'center', justifyContent: 'center',
  },
});
