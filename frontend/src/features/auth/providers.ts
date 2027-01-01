export const PROVIDER_LABELS: Record<string, string> = { google: 'Google', apple: 'Apple' }

export const providerLabel = (id: string) => PROVIDER_LABELS[id] ?? id
