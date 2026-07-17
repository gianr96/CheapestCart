import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  View, Text, StyleSheet, ScrollView, RefreshControl, ActivityIndicator, Animated, Easing,
  Pressable, Linking,
} from 'react-native';
import * as Clipboard from 'expo-clipboard';
import * as Haptics from 'expo-haptics';
import { useSafeAreaInsets } from 'react-native-safe-area-context';
import { useFocusEffect } from 'expo-router';
import { Ionicons } from '@expo/vector-icons';
import { theme } from '@/src/theme';
import { api, AffiliateStat, PartnerInfo, WebhookFailure } from '@/src/api';

// Deterministic accent per store id so bars visually distinguishable
const STORE_ACCENT: Record<string, string> = {
  eurospin: theme.color.brand,
  conad: '#60A5FA',
  esselunga: '#A78BFA',
};

function timeAgo(iso: string | null | undefined): string {
  if (!iso) return 'never';
  const d = new Date(iso);
  const diff = Math.max(0, Date.now() - d.getTime());
  const s = Math.floor(diff / 1000);
  if (s < 60) return `${s}s ago`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m ago`;
  const h = Math.floor(m / 60);
  if (h < 24) return `${h}h ago`;
  const days = Math.floor(h / 24);
  if (days < 30) return `${days}d ago`;
  return d.toLocaleDateString(undefined, { day: '2-digit', month: 'short', year: 'numeric' });
}

const FAILURE_STYLES: Record<string, { color: string; bg: string; border: string; icon: string; label: string }> = {
  missing_signature: { color: '#F87171', bg: 'rgba(248,113,113,0.10)', border: 'rgba(248,113,113,0.35)', icon: 'lock-closed-outline', label: 'MISSING SIG' },
  invalid_signature: { color: '#F87171', bg: 'rgba(248,113,113,0.10)', border: 'rgba(248,113,113,0.35)', icon: 'close-circle-outline', label: 'INVALID SIG' },
  missing_timestamp: { color: '#F59E0B', bg: 'rgba(245,158,11,0.10)', border: 'rgba(245,158,11,0.35)', icon: 'time-outline', label: 'NO TIMESTAMP' },
  bad_timestamp:     { color: '#F59E0B', bg: 'rgba(245,158,11,0.10)', border: 'rgba(245,158,11,0.35)', icon: 'alert-circle-outline', label: 'BAD TIMESTAMP' },
  stale_timestamp:   { color: '#F59E0B', bg: 'rgba(245,158,11,0.10)', border: 'rgba(245,158,11,0.35)', icon: 'hourglass-outline', label: 'STALE TIMESTAMP' },
};

function failureStyle(reason: string) {
  const s = FAILURE_STYLES[reason] || FAILURE_STYLES.invalid_signature;
  return {
    color: s.color,
    icon: s.icon,
    chip: { backgroundColor: s.bg, borderColor: s.border },
  };
}

function failureLabel(reason: string) {
  return FAILURE_STYLES[reason]?.label || reason.toUpperCase().replace(/_/g, ' ');
}

export default function StatsScreen() {
  const insets = useSafeAreaInsets();
  const [stats, setStats] = useState<AffiliateStat[] | null>(null);
  const [partners, setPartners] = useState<PartnerInfo[]>([]);
  const [failures, setFailures] = useState<WebhookFailure[]>([]);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [revealed, setRevealed] = useState<{ storeId: string; secret: string } | null>(null);
  const [rotatingId, setRotatingId] = useState<string | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const toastTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    if (toastTimer.current) clearTimeout(toastTimer.current);
    toastTimer.current = setTimeout(() => setToast(null), 1800);
  }, []);

  const load = useCallback(async () => {
    setError(null);
    try {
      const [s, p, f] = await Promise.all([
        api.affiliateStats(),
        api.listPartners(),
        api.webhookFailures(50),
      ]);
      setStats(s);
      setPartners(p);
      setFailures(f);
    } catch (e: any) {
      setError(e?.message || 'Failed to load stats');
      setStats([]);
      setPartners([]);
      setFailures([]);
    }
  }, []);

  useFocusEffect(useCallback(() => { load(); }, [load]));
  useEffect(() => { load(); }, [load]);

  const onRefresh = useCallback(async () => {
    setRefreshing(true);
    await load();
    setRefreshing(false);
  }, [load]);

  const copyToClipboard = useCallback(async (text: string, label: string) => {
    try {
      await Clipboard.setStringAsync(text);
      Haptics.selectionAsync().catch(() => {});
      showToast(`${label} copied`);
    } catch {
      showToast('Copy failed');
    }
  }, [showToast]);

  const rotateSecret = useCallback(async (storeId: string) => {
    setRotatingId(storeId);
    Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium).catch(() => {});
    try {
      const res = await api.rotatePartner(storeId);
      setRevealed({ storeId: res.store_id, secret: res.secret });
      await load(); // refresh preview + rotated_at
    } catch (e: any) {
      showToast(e?.message || 'Rotate failed');
    } finally {
      setRotatingId(null);
    }
  }, [load, showToast]);

  const clearFailures = useCallback(async () => {
    try {
      await api.clearWebhookFailures();
      setFailures([]);
      showToast('Failures cleared');
    } catch (e: any) {
      showToast(e?.message || 'Failed to clear');
    }
  }, [showToast]);

  if (stats === null) {
    return (
      <View style={[styles.root, styles.center]} testID="stats-loading">
        <ActivityIndicator color={theme.color.brand} />
      </View>
    );
  }

  const total = stats.reduce((sum, s) => sum + s.clicks, 0);
  const totalConversions = stats.reduce((sum, s) => sum + s.conversions, 0);
  const totalCommission = stats.reduce((sum, s) => sum + s.commission, 0);
  const totalRevenue = stats.reduce((sum, s) => sum + s.revenue, 0);
  const overallConvRate = total > 0 ? (totalConversions / total) * 100 : 0;
  const max = Math.max(1, ...stats.map((s) => s.clicks));
  const topStore = stats.slice().sort((a, b) => b.clicks - a.clicks)[0];

  return (
    <View style={styles.root} testID="stats-screen">
      <ScrollView
        contentContainerStyle={{
          paddingHorizontal: theme.space.lg,
          paddingBottom: insets.bottom + theme.space.xxl,
          paddingTop: insets.top + theme.space.md,
        }}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={theme.color.brand} />
        }
      >
        <View style={styles.header}>
          <View>
            <Text style={styles.title}>Partner Stats</Text>
            <Text style={styles.subtitle}>Affiliate click-through analytics</Text>
          </View>
          <View style={styles.livePill}>
            <View style={styles.liveDot} />
            <Text style={styles.liveText}>LIVE</Text>
          </View>
        </View>

        {/* Export CSV row */}
        <View style={styles.exportRow}>
          <Text style={styles.exportLabel}>EXPORT CSV</Text>
          <View style={styles.exportChips}>
            {(['7d', '30d', '90d', 'all'] as const).map((r) => (
              <Pressable
                key={r}
                testID={`export-${r}`}
                onPress={() => {
                  const base = process.env.EXPO_PUBLIC_BACKEND_URL;
                  const url = `${base}/api/affiliate/export?range=${r}`;
                  Linking.openURL(url).catch(() => {});
                }}
                style={({ pressed }) => [styles.exportChip, pressed && { opacity: 0.7 }]}
              >
                <Ionicons name="download-outline" size={12} color={theme.color.brand} />
                <Text style={styles.exportChipText}>{r.toUpperCase()}</Text>
              </Pressable>
            ))}
          </View>
        </View>

        {/* Summary metrics */}
        <View style={styles.metricsRow}>
          <View style={styles.metricCard} testID="metric-total-clicks">
            <Text style={styles.metricLabel}>TOTAL CLICKS</Text>
            <Text style={styles.metricValue}>{total}</Text>
            <View style={styles.metricFooter}>
              <Ionicons name="trending-up" size={12} color={theme.color.brand} />
              <Text style={styles.metricFooterText}>All time</Text>
            </View>
          </View>
          <View style={styles.metricCard} testID="metric-top-store">
            <Text style={styles.metricLabel}>TOP STORE</Text>
            <Text style={styles.metricValueSm} numberOfLines={1}>
              {topStore && topStore.clicks > 0 ? topStore.store_name : '—'}
            </Text>
            <View style={styles.metricFooter}>
              <Ionicons name="trophy-outline" size={12} color={theme.color.warning} />
              <Text style={styles.metricFooterText}>
                {topStore && topStore.clicks > 0 ? `${topStore.clicks} click${topStore.clicks > 1 ? 's' : ''}` : 'No data yet'}
              </Text>
            </View>
          </View>
        </View>

        <View style={styles.metricsRow}>
          <View style={[styles.metricCard, styles.commissionCard]} testID="metric-commission">
            <Text style={styles.metricLabel}>COMMISSION</Text>
            <View style={styles.commissionRow}>
              <Text style={styles.commissionCurrency}>€</Text>
              <Text style={styles.commissionValue}>{totalCommission.toFixed(2)}</Text>
            </View>
            <View style={styles.metricFooter}>
              <Ionicons name="cash-outline" size={12} color={theme.color.brand} />
              <Text style={styles.metricFooterText}>on €{totalRevenue.toFixed(2)} revenue</Text>
            </View>
          </View>
          <View style={styles.metricCard} testID="metric-conv-rate">
            <Text style={styles.metricLabel}>CONV. RATE</Text>
            <Text style={styles.metricValue}>{overallConvRate.toFixed(1)}%</Text>
            <View style={styles.metricFooter}>
              <Ionicons name="checkmark-circle-outline" size={12} color={theme.color.brand} />
              <Text style={styles.metricFooterText}>
                {totalConversions} conversion{totalConversions === 1 ? '' : 's'}
              </Text>
            </View>
          </View>
        </View>

        {/* Bar chart */}
        <View style={styles.chartCard}>
          <View style={styles.chartHead}>
            <Text style={styles.chartTitle}>Clicks per Supermarket</Text>
            <Text style={styles.chartHint}>{stats.length} stores</Text>
          </View>

          {total === 0 ? (
            <View style={styles.empty}>
              <View style={styles.emptyIcon}>
                <Ionicons name="stats-chart-outline" size={32} color={theme.color.onSurface3} />
              </View>
              <Text style={styles.emptyTitle}>No clicks yet</Text>
              <Text style={styles.emptyText}>
                Once users tap “Shop this cart” on the Winner Dashboard, their click-throughs will show up here.
              </Text>
            </View>
          ) : (
            <View style={styles.bars}>
              {stats.map((s, i) => (
                <Bar
                  key={s.store_id}
                  index={i}
                  stat={s}
                  max={max}
                  total={total}
                />
              ))}
            </View>
          )}
        </View>

        <View style={styles.legendCard}>
          <View style={styles.legendRow}>
            <Ionicons name="information-circle-outline" size={16} color={theme.color.onSurface3} />
            <Text style={styles.legendText}>
              Data is aggregated from `POST /api/affiliate/click` events. Pull to refresh.
            </Text>
          </View>
        </View>

        {/* Partner Webhooks */}
        <View style={styles.partnerSection}>
          <View style={styles.chartHead}>
            <Text style={styles.chartTitle}>Partner Webhooks</Text>
            <Pressable
              testID="open-partner-docs"
              onPress={() => {
                const url = `${process.env.EXPO_PUBLIC_BACKEND_URL}/api/partners/docs`;
                Linking.openURL(url).catch(() => {});
              }}
              hitSlop={8}
              style={({ pressed }) => [styles.docsLink, pressed && { opacity: 0.6 }]}
            >
              <Ionicons name="document-text-outline" size={12} color={theme.color.brand} />
              <Text style={styles.docsLinkText}>Partner Docs</Text>
              <Ionicons name="arrow-forward" size={12} color={theme.color.brand} />
            </Pressable>
          </View>
          {partners.map((p) => {
            const webhookUrl = `${process.env.EXPO_PUBLIC_BACKEND_URL}/api/affiliate/conversion`;
            const isRotating = rotatingId === p.store_id;
            return (
              <View key={p.store_id} style={styles.partnerCard} testID={`partner-${p.store_id}`}>
                <View style={styles.partnerHead}>
                  <View style={[styles.barAvatar, {
                    borderColor: STORE_ACCENT[p.store_id] || theme.color.brand,
                    backgroundColor: (STORE_ACCENT[p.store_id] || theme.color.brand) + '22',
                  }]}>
                    <Text style={[styles.barAvatarText, { color: STORE_ACCENT[p.store_id] || theme.color.brand }]}>
                      {p.store_name.charAt(0)}
                    </Text>
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.partnerName}>{p.store_name}</Text>
                    <View style={styles.partnerStatusRow}>
                      <View style={[styles.statusDot, { backgroundColor: p.has_secret ? theme.color.brand : theme.color.warning }]} />
                      <Text style={styles.partnerStatus}>
                        {p.has_secret ? `Active · rotated ${timeAgo(p.rotated_at)}` : 'No key set — using global'}
                      </Text>
                    </View>
                  </View>
                </View>

                <View style={styles.kvRow}>
                  <Text style={styles.kvLabel}>URL</Text>
                  <Text style={styles.kvValue} numberOfLines={1}>{webhookUrl}</Text>
                  <Pressable
                    testID={`copy-url-${p.store_id}`}
                    onPress={() => copyToClipboard(webhookUrl, 'URL')}
                    style={({ pressed }) => [styles.iconChip, pressed && { opacity: 0.6 }]}
                    hitSlop={8}
                  >
                    <Ionicons name="copy-outline" size={13} color={theme.color.brand} />
                  </Pressable>
                </View>

                <View style={styles.kvRow}>
                  <Text style={styles.kvLabel}>Secret</Text>
                  <Text style={[styles.kvValue, !p.has_secret && { color: theme.color.onSurface3, fontStyle: 'italic' }]}>
                    {p.has_secret ? p.secret_preview : 'not configured'}
                  </Text>
                  {p.has_secret && p.secret_preview && (
                    <Pressable
                      testID={`copy-preview-${p.store_id}`}
                      onPress={() => copyToClipboard(p.secret_preview!, 'Preview')}
                      style={({ pressed }) => [styles.iconChip, pressed && { opacity: 0.6 }]}
                      hitSlop={8}
                    >
                      <Ionicons name="copy-outline" size={13} color={theme.color.onSurface3} />
                    </Pressable>
                  )}
                </View>

                {revealed?.storeId === p.store_id && (
                  <View style={styles.revealCard} testID={`reveal-${p.store_id}`}>
                    <View style={styles.revealHead}>
                      <Ionicons name="warning-outline" size={13} color={theme.color.warning} />
                      <Text style={styles.revealTitle}>Save this now — shown once</Text>
                    </View>
                    <Text style={styles.revealSecret} selectable>{revealed.secret}</Text>
                    <View style={styles.revealActions}>
                      <Pressable
                        testID={`copy-secret-${p.store_id}`}
                        onPress={() => copyToClipboard(revealed.secret, 'Secret')}
                        style={({ pressed }) => [styles.copySecretBtn, pressed && { opacity: 0.85 }]}
                      >
                        <Ionicons name="copy" size={14} color={theme.color.brandOn} />
                        <Text style={styles.copySecretText}>Copy Secret</Text>
                      </Pressable>
                      <Pressable
                        onPress={() => setRevealed(null)}
                        style={({ pressed }) => [styles.dismissBtn, pressed && { opacity: 0.7 }]}
                      >
                        <Text style={styles.dismissText}>Dismiss</Text>
                      </Pressable>
                    </View>
                  </View>
                )}

                <Pressable
                  testID={`rotate-${p.store_id}`}
                  onPress={() => rotateSecret(p.store_id)}
                  disabled={isRotating}
                  style={({ pressed }) => [styles.rotateBtn, pressed && { opacity: 0.7 }, isRotating && { opacity: 0.5 }]}
                >
                  {isRotating ? (
                    <ActivityIndicator size="small" color={theme.color.brand} />
                  ) : (
                    <>
                      <Ionicons name="refresh" size={14} color={theme.color.brand} />
                      <Text style={styles.rotateText}>{p.has_secret ? 'Rotate key' : 'Generate key'}</Text>
                    </>
                  )}
                </Pressable>
              </View>
            );
          })}
        </View>

        {/* Webhook Failures / Replay log */}
        <View style={styles.partnerSection}>
          <View style={styles.chartHead}>
            <Text style={styles.chartTitle}>Webhook Failures</Text>
            {failures.length > 0 ? (
              <Pressable
                testID="clear-failures"
                onPress={clearFailures}
                hitSlop={8}
                style={({ pressed }) => [styles.docsLink, pressed && { opacity: 0.6 }]}
              >
                <Ionicons name="trash-outline" size={12} color={theme.color.warning} />
                <Text style={[styles.docsLinkText, { color: theme.color.warning }]}>Clear</Text>
              </Pressable>
            ) : (
              <Text style={styles.chartHint}>last {failures.length ? '50' : ''}</Text>
            )}
          </View>

          {failures.length === 0 ? (
            <View style={[styles.empty, { paddingVertical: theme.space.md }]} testID="failures-empty">
              <View style={styles.emptyIcon}>
                <Ionicons name="shield-checkmark-outline" size={26} color={theme.color.brand} />
              </View>
              <Text style={styles.emptyTitle}>No auth failures</Text>
              <Text style={styles.emptyText}>All webhook requests in the last 50 have verified cleanly.</Text>
            </View>
          ) : (
            <View style={{ marginTop: theme.space.sm }}>
              {failures.map((f) => (
                <View key={f.id} style={styles.failRow} testID={`failure-${f.id}`}>
                  <View style={[styles.failReasonPill, failureStyle(f.reason).chip]}>
                    <Ionicons name={failureStyle(f.reason).icon as any} size={11} color={failureStyle(f.reason).color} />
                    <Text style={[styles.failReasonText, { color: failureStyle(f.reason).color }]}>
                      {failureLabel(f.reason)}
                    </Text>
                  </View>
                  <View style={{ flex: 1 }}>
                    <Text style={styles.failMeta}>
                      {(f.store_id_hint || 'no store hint').toUpperCase()} · {f.source_ip || 'unknown ip'}
                    </Text>
                    <Text style={styles.failTime}>{timeAgo(f.timestamp)}</Text>
                  </View>
                </View>
              ))}
            </View>
          )}
        </View>

        {error && (
          <View style={styles.errorBox}>
            <Ionicons name="alert-circle" size={14} color={theme.color.error} />
            <Text style={styles.errorText}>{error}</Text>
          </View>
        )}
      </ScrollView>

      {toast && (
        <View style={[styles.toast, { bottom: insets.bottom + 90 }]} pointerEvents="none" testID="stats-toast">
          <Ionicons name="checkmark-circle" size={14} color={theme.color.brand} />
          <Text style={styles.toastText}>{toast}</Text>
        </View>
      )}
    </View>
  );
}

function Bar({
  index, stat, total, max,
}: {
  index: number; stat: AffiliateStat; total: number; max: number;
}) {
  const { store_id: storeId, store_name: storeName, clicks } = stat;
  const width = useRef(new Animated.Value(0)).current;
  const targetPct = clicks / max;

  useEffect(() => {
    width.setValue(0);
    Animated.timing(width, {
      toValue: targetPct,
      duration: 700,
      delay: index * 90,
      easing: Easing.out(Easing.cubic),
      useNativeDriver: false,
    }).start();
  }, [targetPct, index, width]);

  const accent = STORE_ACCENT[storeId] || theme.color.brand;
  const share = total > 0 ? Math.round((clicks / total) * 100) : 0;

  return (
    <View style={styles.barRow} testID={`bar-${storeId}`}>
      <View style={styles.barTop}>
        <View style={styles.barLeft}>
          <View style={[styles.barAvatar, { borderColor: accent, backgroundColor: accent + '22' }]}>
            <Text style={[styles.barAvatarText, { color: accent }]}>{storeName.charAt(0)}</Text>
          </View>
          <View style={{ flex: 1 }}>
            <Text style={styles.barStore}>{storeName}</Text>
            <Text style={styles.barShare}>{share}% share · {stat.commission_rate}% rate</Text>
          </View>
        </View>
        <Text style={[styles.barClicks, { color: accent }]}>{clicks}</Text>
      </View>
      <View style={styles.track}>
        <Animated.View
          style={[
            styles.fill,
            {
              backgroundColor: accent,
              width: width.interpolate({ inputRange: [0, 1], outputRange: ['0%', '100%'] }),
              shadowColor: accent,
            },
          ]}
        />
      </View>
      <View style={styles.chipRow}>
        <View style={styles.chip}>
          <Ionicons name="checkmark-circle-outline" size={11} color={theme.color.onSurface2} />
          <Text style={styles.chipText}>
            {stat.conversions} conv · {stat.conversion_rate.toFixed(1)}%
          </Text>
        </View>
        <View style={[styles.chip, styles.chipRevenue]}>
          <Ionicons name="cash-outline" size={11} color={theme.color.brand} />
          <Text style={[styles.chipText, { color: theme.color.brand }]}>
            €{stat.commission.toFixed(2)} · rev €{stat.revenue.toFixed(2)}
          </Text>
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, backgroundColor: theme.color.surface },
  center: { alignItems: 'center', justifyContent: 'center' },
  header: {
    flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center',
    marginBottom: theme.space.xl,
  },
  title: { color: theme.color.onSurface, fontSize: 30, fontWeight: '800', letterSpacing: -0.5 },
  subtitle: { color: theme.color.onSurface3, fontSize: 13, marginTop: 4 },
  livePill: {
    flexDirection: 'row', alignItems: 'center', gap: 6,
    paddingHorizontal: 10, paddingVertical: 4,
    borderRadius: theme.radius.pill,
    backgroundColor: 'rgba(0,230,118,0.08)',
    borderWidth: 1, borderColor: 'rgba(0,230,118,0.25)',
  },
  liveDot: { width: 6, height: 6, borderRadius: 3, backgroundColor: theme.color.brand },
  liveText: { color: theme.color.brand, fontSize: 10, fontWeight: '800', letterSpacing: 1 },

  exportRow: {
    marginBottom: theme.space.lg,
    padding: theme.space.md,
    backgroundColor: 'rgba(255,255,255,0.03)',
    borderRadius: theme.radius.md,
    borderWidth: 1,
    borderColor: theme.color.border,
  },
  exportLabel: {
    color: theme.color.onSurface3,
    fontSize: 10,
    fontWeight: '700',
    letterSpacing: 1.2,
    marginBottom: 8,
  },
  exportChips: {
    flexDirection: 'row',
    gap: theme.space.sm,
    flexWrap: 'wrap',
  },
  exportChip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    paddingHorizontal: 10,
    paddingVertical: 6,
    borderRadius: theme.radius.pill,
    backgroundColor: 'rgba(0,230,118,0.06)',
    borderWidth: 1,
    borderColor: 'rgba(0,230,118,0.25)',
    flexShrink: 0,
  },
  exportChipText: {
    color: theme.color.brand,
    fontSize: 11,
    fontWeight: '800',
    letterSpacing: 0.5,
  },

  metricsRow: {
    flexDirection: 'row', gap: theme.space.md,
    marginBottom: theme.space.lg,
  },
  metricCard: {
    flex: 1,
    padding: theme.space.lg,
    backgroundColor: theme.color.surface2,
    borderRadius: theme.radius.md,
    borderWidth: 1, borderColor: theme.color.border,
  },
  metricLabel: {
    color: theme.color.onSurface3,
    fontSize: 10, fontWeight: '700', letterSpacing: 1.2,
    marginBottom: 8,
  },
  metricValue: {
    color: theme.color.onSurface,
    fontSize: 32, fontWeight: '800', letterSpacing: -1,
  },
  metricValueSm: {
    color: theme.color.onSurface,
    fontSize: 22, fontWeight: '800', letterSpacing: -0.5,
  },
  metricFooter: {
    flexDirection: 'row', alignItems: 'center', gap: 5,
    marginTop: 8,
  },
  metricFooterText: { color: theme.color.onSurface3, fontSize: 11, fontWeight: '600' },

  chartCard: {
    padding: theme.space.lg,
    backgroundColor: theme.color.surface2,
    borderRadius: theme.radius.md,
    borderWidth: 1, borderColor: theme.color.border,
  },
  chartHead: {
    flexDirection: 'row', justifyContent: 'space-between', alignItems: 'baseline',
    marginBottom: theme.space.lg,
  },
  chartTitle: { color: theme.color.onSurface, fontSize: 15, fontWeight: '700' },
  chartHint: { color: theme.color.onSurface3, fontSize: 11, fontWeight: '600' },
  bars: { gap: theme.space.lg },
  barRow: {},
  barTop: {
    flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between',
    marginBottom: 8,
  },
  barLeft: { flexDirection: 'row', alignItems: 'center', gap: 10, flex: 1 },
  barAvatar: {
    width: 30, height: 30, borderRadius: 15,
    borderWidth: 1,
    alignItems: 'center', justifyContent: 'center',
  },
  barAvatarText: { fontSize: 13, fontWeight: '800' },
  barStore: { color: theme.color.onSurface, fontSize: 14, fontWeight: '700' },
  barShare: { color: theme.color.onSurface3, fontSize: 11, marginTop: 2 },
  barClicks: { fontSize: 20, fontWeight: '800', letterSpacing: -0.3 },
  track: {
    height: 10,
    backgroundColor: 'rgba(255,255,255,0.05)',
    borderRadius: 5,
    overflow: 'hidden',
  },
  fill: {
    height: '100%',
    borderRadius: 5,
    shadowOpacity: 0.5, shadowRadius: 8, shadowOffset: { width: 0, height: 0 },
  },
  chipRow: {
    flexDirection: 'row',
    gap: theme.space.sm,
    marginTop: 8,
    flexWrap: 'wrap',
  },
  chip: {
    flexDirection: 'row', alignItems: 'center', gap: 4,
    paddingHorizontal: 8, paddingVertical: 4,
    borderRadius: theme.radius.pill,
    backgroundColor: 'rgba(255,255,255,0.04)',
    borderWidth: 1, borderColor: theme.color.border,
  },
  chipRevenue: {
    backgroundColor: 'rgba(0,230,118,0.08)',
    borderColor: 'rgba(0,230,118,0.25)',
  },
  chipText: {
    color: theme.color.onSurface2,
    fontSize: 10, fontWeight: '700', letterSpacing: 0.2,
  },
  commissionCard: {
    borderColor: 'rgba(0,230,118,0.25)',
    backgroundColor: 'rgba(0,230,118,0.05)',
  },
  commissionRow: { flexDirection: 'row', alignItems: 'baseline' },
  commissionCurrency: {
    color: theme.color.brand,
    fontSize: 18, fontWeight: '700', marginRight: 2,
  },
  commissionValue: {
    color: theme.color.brand,
    fontSize: 30, fontWeight: '800', letterSpacing: -1,
  },

  empty: {
    paddingVertical: theme.space.xl,
    alignItems: 'center',
  },
  emptyIcon: {
    width: 64, height: 64, borderRadius: 32,
    alignItems: 'center', justifyContent: 'center',
    backgroundColor: theme.color.surface3,
    marginBottom: theme.space.md,
  },
  emptyTitle: { color: theme.color.onSurface, fontSize: 15, fontWeight: '700', marginBottom: 4 },
  emptyText: {
    color: theme.color.onSurface3, fontSize: 12, textAlign: 'center', lineHeight: 18,
    paddingHorizontal: theme.space.lg,
  },

  legendCard: {
    marginTop: theme.space.lg,
    padding: theme.space.md,
    backgroundColor: 'rgba(255,255,255,0.03)',
    borderRadius: theme.radius.md,
    borderWidth: 1, borderColor: theme.color.border,
  },
  legendRow: {
    flexDirection: 'row', alignItems: 'center', gap: 8,
  },
  legendText: {
    flex: 1,
    color: theme.color.onSurface3,
    fontSize: 11, lineHeight: 16,
  },
  errorBox: {
    marginTop: theme.space.lg,
    flexDirection: 'row', alignItems: 'center', gap: 8,
    padding: theme.space.md,
    borderRadius: theme.radius.md,
    borderWidth: 1, borderColor: 'rgba(239,68,68,0.35)',
    backgroundColor: 'rgba(239,68,68,0.06)',
  },
  errorText: { color: theme.color.error, fontSize: 12, flex: 1 },

  partnerSection: {
    marginTop: theme.space.lg,
    padding: theme.space.lg,
    backgroundColor: theme.color.surface2,
    borderRadius: theme.radius.md,
    borderWidth: 1,
    borderColor: theme.color.border,
  },
  partnerCard: {
    marginTop: theme.space.md,
    padding: theme.space.md,
    borderRadius: theme.radius.md,
    backgroundColor: 'rgba(255,255,255,0.02)',
    borderWidth: 1,
    borderColor: theme.color.border,
  },
  partnerHead: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    marginBottom: theme.space.md,
  },
  partnerName: {
    color: theme.color.onSurface,
    fontSize: 14,
    fontWeight: '700',
  },
  partnerStatusRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    marginTop: 2,
  },
  statusDot: { width: 6, height: 6, borderRadius: 3 },
  partnerStatus: { color: theme.color.onSurface3, fontSize: 11 },
  kvRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    paddingVertical: 8,
    borderTopWidth: 1,
    borderTopColor: theme.color.border,
  },
  kvLabel: {
    color: theme.color.onSurface3,
    fontSize: 10,
    fontWeight: '700',
    letterSpacing: 1,
    width: 52,
  },
  kvValue: {
    flex: 1,
    color: theme.color.onSurface2,
    fontSize: 12,
    fontFamily: 'monospace',
  },
  iconChip: {
    width: 28, height: 28, borderRadius: 8,
    alignItems: 'center', justifyContent: 'center',
    backgroundColor: theme.color.surface3,
  },
  revealCard: {
    marginTop: theme.space.md,
    padding: theme.space.md,
    borderRadius: theme.radius.md,
    backgroundColor: 'rgba(245,158,11,0.08)',
    borderWidth: 1,
    borderColor: 'rgba(245,158,11,0.35)',
  },
  revealHead: {
    flexDirection: 'row', alignItems: 'center', gap: 6,
    marginBottom: 6,
  },
  revealTitle: {
    color: theme.color.warning,
    fontSize: 11,
    fontWeight: '800',
    letterSpacing: 0.4,
  },
  revealSecret: {
    color: theme.color.onSurface,
    fontSize: 11,
    fontFamily: 'monospace',
    letterSpacing: 0.3,
    lineHeight: 16,
    marginVertical: 6,
  },
  revealActions: { flexDirection: 'row', gap: 8, marginTop: 4 },
  copySecretBtn: {
    flexDirection: 'row', alignItems: 'center', gap: 6,
    paddingHorizontal: 12, paddingVertical: 8,
    borderRadius: theme.radius.pill,
    backgroundColor: theme.color.brand,
  },
  copySecretText: {
    color: theme.color.brandOn,
    fontSize: 12,
    fontWeight: '800',
  },
  dismissBtn: {
    paddingHorizontal: 12, paddingVertical: 8,
    borderRadius: theme.radius.pill,
    borderWidth: 1,
    borderColor: theme.color.border,
  },
  dismissText: {
    color: theme.color.onSurface3,
    fontSize: 12,
    fontWeight: '700',
  },
  rotateBtn: {
    marginTop: theme.space.md,
    height: 36,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 6,
    borderRadius: theme.radius.pill,
    borderWidth: 1,
    borderColor: 'rgba(0,230,118,0.35)',
    backgroundColor: 'rgba(0,230,118,0.05)',
  },
  rotateText: {
    color: theme.color.brand,
    fontSize: 12,
    fontWeight: '800',
    letterSpacing: 0.3,
  },
  toast: {
    position: 'absolute',
    left: 24, right: 24,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    paddingVertical: 10,
    paddingHorizontal: 14,
    borderRadius: theme.radius.pill,
    backgroundColor: theme.color.surface3,
    borderWidth: 1,
    borderColor: theme.color.border,
  },
  toastText: {
    color: theme.color.onSurface,
    fontSize: 12,
    fontWeight: '700',
  },
  docsLink: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 5,
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: theme.radius.pill,
    backgroundColor: 'rgba(0,230,118,0.06)',
    borderWidth: 1,
    borderColor: 'rgba(0,230,118,0.25)',
  },
  docsLinkText: {
    color: theme.color.brand,
    fontSize: 11,
    fontWeight: '800',
    letterSpacing: 0.3,
  },
  failRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    paddingVertical: 10,
    borderTopWidth: 1,
    borderTopColor: theme.color.border,
  },
  failReasonPill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
    paddingHorizontal: 8,
    paddingVertical: 4,
    borderRadius: theme.radius.pill,
    borderWidth: 1,
    minWidth: 100,
    justifyContent: 'center',
  },
  failReasonText: {
    fontSize: 10,
    fontWeight: '800',
    letterSpacing: 0.5,
  },
  failMeta: {
    color: theme.color.onSurface,
    fontSize: 12,
    fontWeight: '600',
    fontFamily: 'monospace',
  },
  failTime: {
    color: theme.color.onSurface3,
    fontSize: 11,
    marginTop: 2,
  },
});
