export function cleanIdentifier(s: string | number | null | undefined): string {
  const str = String(s ?? '')
  if (str !== '' && !Number.isNaN(Number(str))) {
    return str
  }
  return str.split('.').pop() ?? str
}

export function cleanValue<T>(value: T): T | string {
  return typeof value === 'string' ? cleanIdentifier(value) : value
}

// remove Context.SearchSpace prefix from object keys
export function normalizeConfigKeys(config: Record<string, unknown>): Record<string, unknown> {
  const normalized: Record<string, unknown> = {}
  Object.entries(config ?? {}).forEach(([k, v]) => {
    normalized[cleanIdentifier(k)] = cleanValue(v)
  })
  return normalized
}
