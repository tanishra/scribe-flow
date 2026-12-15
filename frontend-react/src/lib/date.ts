/** Parse API datetimes that may be naive (`...T09:00:00`) or zoned (`...Z`, `...+00:00`). */
export function parseApiDate(value?: string | null): Date | null {
  if (!value) return null;
  const hasZone = /(?:Z|[+-]\d{2}:?\d{2})$/.test(value);
  const parsed = new Date(hasZone ? value : `${value}Z`);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}

export function formatDate(value?: string | null): string | null {
  return parseApiDate(value)?.toLocaleDateString('en-IN', { dateStyle: 'medium' }) ?? null;
}
