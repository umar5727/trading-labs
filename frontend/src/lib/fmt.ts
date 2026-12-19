/** Format a number as Indian rupees: ₹1,23,456 */
export function inr(x: number, decimals = 0): string {
  const abs = Math.abs(x)
  const s = abs.toLocaleString('en-IN', {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })
  return (x < 0 ? '−' : '') + '₹' + s
}

/** Format with explicit sign: +₹420 or −₹200 */
export function inrSigned(x: number, decimals = 0): string {
  return (x >= 0 ? '+' : '') + inr(x, decimals)
}

/** Format a percentage with sign: +1.62% */
export function pctSigned(x: number, dp = 2): string {
  return (x >= 0 ? '+' : '') + x.toFixed(dp) + '%'
}

/** Relative time: "3 min ago", "2 hr ago", "yesterday" */
export function relTime(iso: string): string {
  const diff = (Date.now() - new Date(iso).getTime()) / 1000
  if (diff < 60)   return 'just now'
  if (diff < 3600) return `${Math.floor(diff / 60)} min ago`
  if (diff < 86400) return `${Math.floor(diff / 3600)} hr ago`
  if (diff < 172800) return 'yesterday'
  return new Date(iso).toLocaleDateString('en-IN', { day: '2-digit', month: 'short' })
}

/** Short IST time string: "10:32 AM" */
export function istTime(iso: string): string {
  return new Date(iso).toLocaleTimeString('en-IN', {
    hour: '2-digit', minute: '2-digit',
    timeZone: 'Asia/Kolkata',
  })
}

/** Date string: "19 Oct" */
export function shortDate(iso: string): string {
  return new Date(iso).toLocaleDateString('en-IN', {
    day: '2-digit', month: 'short',
    timeZone: 'Asia/Kolkata',
  })
}
