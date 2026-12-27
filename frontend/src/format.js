import { STATUS_INFO, statusInfo } from './glossary.js'

// Display helpers only. Every amount arrives from the API already calculated (Decimal, in Python);
// the frontend formats numbers but never adds them up.

const inr = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', minimumFractionDigits: 2 })

export function formatINR(value) {
  if (value === null || value === undefined || value === '') return '—'
  return inr.format(Number(value))
}

export const isZero = (value) => value === null || value === undefined || Number(value) === 0

const dateFmt = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })

// ISO 'YYYY-MM-DD' → '14 Nov 2026' (parsed as a calendar date, so no time-zone shift)
export function formatDate(iso) {
  if (!iso) return '—'
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number)
  return dateFmt.format(new Date(y, m - 1, d))
}

// The API stores times in UTC. Postgres sends them with an offset; SQLite (local dev) sends them without one,
// so a time with no offset is read as UTC instead of the browser's local time.
const toDate = (iso) => new Date(/(?:[zZ]|[+-]\d\d:?\d\d)$/.test(iso) ? iso : `${iso}Z`)

export function formatDateTime(iso) {
  return iso ? toDate(iso).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' }) : '—'
}

const relative = new Intl.RelativeTimeFormat('en', { numeric: 'auto' })
const STEPS = [[60, 'second'], [60, 'minute'], [24, 'hour'], [7, 'day'], [4.35, 'week'], [12, 'month'], [Infinity, 'year']]

// '2026-12-21T20:27:13Z' → '5 minutes ago'
export function timeAgo(iso) {
  if (!iso) return ''
  let amount = (toDate(iso).getTime() - Date.now()) / 1000
  for (const [size, unit] of STEPS) {
    if (Math.abs(amount) < size) return relative.format(Math.round(amount), unit)
    amount /= size
  }
  return ''
}

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September',
  'October', 'November', 'December']

// GSTR-2B return period 'MMYYYY' → 'November 2026'
export function formatPeriod(period) {
  if (!period || period.length !== 6) return period || 'Unknown month'
  const month = Number(period.slice(0, 2))
  return month >= 1 && month <= 12 ? `${MONTHS[month - 1]} ${period.slice(2)}` : period
}

// 'AWAITING_APPROVAL' → 'Needs your approval'
export const humanize = (code) => statusInfo(code).label

// Make code and AI messages easier to read, without changing any value:
// 'AMOUNT_MISMATCH' → 'amount mismatch', 'Rs 12000.00' → '₹12,000.00', '12000 x 18%' → '12000 × 18%'.
export function readable(text) {
  if (!text) return text
  return text
    .replace(/\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b/g, (code) => {
      const label = STATUS_INFO[code]?.label
      return label ? label.charAt(0).toLowerCase() + label.slice(1) : code
    })
    .replace(/\bRs\.?\s?(\d+(?:\.\d{1,2})?)\b/g, (_, amount) => formatINR(amount))
    .replace(/(\d) x (\d)/g, '$1 × $2')
}

export function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export const shortId = (id) => (id ? String(id).slice(0, 8).toUpperCase() : '')

// 'Reddy Wires Ltd' → 'RW'
export function initials(name) {
  const words = (name || '?').replace(/[^A-Za-z0-9 ]/g, ' ').split(/\s+/).filter(Boolean)
  return ((words[0]?.[0] || '?') + (words[1]?.[0] || '')).toUpperCase()
}

export const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`
