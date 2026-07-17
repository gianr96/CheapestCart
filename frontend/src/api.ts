const BASE = process.env.EXPO_PUBLIC_BACKEND_URL;

export type ItemBreakdown = {
  query: string;
  normalized: string;
  price: number;
  matched: boolean;
};

export type StoreCart = {
  store_id: string;
  store_name: string;
  chain?: string;
  tagline: string;
  total_price: number;
  items: ItemBreakdown[];
  affiliate_url: string;
};

export type CompareResponse = {
  id: string;
  status: string;
  items_requested: string[];
  winner_store: string;
  winner_store_id: string;
  total_price: number;
  is_complete: boolean;
  stores: StoreCart[];
  savings_vs_worst: number;
  created_at: string;
};

export type HistoryItem = CompareResponse;

export type AffiliateStat = {
  store_id: string;
  store_name: string;
  clicks: number;
  conversions: number;
  conversion_rate: number;
  revenue: number;
  commission: number;
  commission_rate: number;
};

export type PartnerInfo = {
  store_id: string;
  store_name: string;
  has_secret: boolean;
  secret_preview: string | null;
  rotated_at: string | null;
  created_at: string | null;
};

export type PartnerRotateResponse = {
  store_id: string;
  store_name: string;
  secret: string;
  secret_preview: string;
  rotated_at: string;
};

export type WebhookFailure = {
  id: string;
  reason: string;
  store_id_hint: string | null;
  source_ip: string | null;
  user_agent: string | null;
  path: string | null;
  timestamp: string;
};

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}/api${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    const text = await res.text().catch(() => '');
    throw new Error(`HTTP ${res.status}: ${text || res.statusText}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  compare: (items: string[]) =>
    req<CompareResponse>('/compare', {
      method: 'POST',
      body: JSON.stringify({ items }),
    }),
  history: () => req<HistoryItem[]>('/history'),
  deleteHistory: (id: string) => req<{ ok: boolean }>(`/history/${id}`, { method: 'DELETE' }),
  clearHistory: () => req<{ ok: boolean }>('/history', { method: 'DELETE' }),
  trackClick: (cart_id: string, store_id: string) =>
    req<{ ok: boolean; id: string }>('/affiliate/click', {
      method: 'POST',
      body: JSON.stringify({ cart_id, store_id }),
    }),
  affiliateStats: () => req<AffiliateStat[]>('/affiliate/stats'),
  listPartners: () => req<PartnerInfo[]>('/partners'),
  rotatePartner: (store_id: string) =>
    req<PartnerRotateResponse>(`/partners/${store_id}/rotate`, { method: 'POST' }),
  webhookFailures: (limit = 50) =>
    req<WebhookFailure[]>(`/webhook/failures?limit=${limit}`),
  clearWebhookFailures: () =>
    req<{ ok: boolean }>('/webhook/failures', { method: 'DELETE' }),
};
