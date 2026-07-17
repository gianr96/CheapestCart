export const theme = {
  color: {
    surface: '#0B0F19',
    surface2: '#151B2B',
    surface3: '#1F2937',
    onSurface: '#F9FAFB',
    onSurface2: '#D1D5DB',
    onSurface3: '#9CA3AF',
    brand: '#00E676',
    brandDark: '#00C853',
    brandTint: '#064E3B',
    brandOn: '#052E16',
    onBrandTint: '#6EE7B7',
    warning: '#F59E0B',
    error: '#EF4444',
    border: '#1F2937',
    borderStrong: '#374151',
    borderSubtle: 'rgba(255,255,255,0.06)',
  },
  space: {
    xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32, xxxl: 48,
  },
  radius: {
    sm: 6, md: 12, lg: 20, pill: 999,
  },
  font: {
    display: 'System',
    text: 'System',
  },
} as const;

export type Theme = typeof theme;
