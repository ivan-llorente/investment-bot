// Spanish number formats, written by hand so the text is the same in every browser.
function grouped(abs, decimals) {
  const [int, dec] = abs.toFixed(decimals).split('.')
  const withDots = int.length > 4 ? int.replace(/\B(?=(\d{3})+(?!\d))/g, '.') : int
  return dec ? `${withDots},${dec}` : withDots
}

export const num = (x, decimals = 2) => `${x < 0 ? '−' : ''}${grouped(Math.abs(x), decimals)}`
export const eur = (x) => `${num(x)} €`
export const signedEur = (x) => `${x >= 0 ? '+' : '−'}${grouped(Math.abs(x), 2)} €`
export const pct = (x, decimals = 1) => `${num(x * 100, decimals)}%`
export const signedPct = (x, decimals = 1) => `${x >= 0 ? '+' : '−'}${grouped(Math.abs(x * 100), decimals)}%`
export const price = (x) => num(x, x >= 100 ? 2 : x >= 1 ? 3 : 5)

export const market = (symbol) => symbol.replace(/^PF_/, '').replace(/USD$/, '').replace('XBT', 'BTC')
export const side = (s) => (s === 'long' ? 'LARGO' : 'CORTO')
export const tone = (x) => (x >= 0 ? 'up' : 'down')

const REASONS = { signal: 'fin de tendencia', stop: 'stop', time: 'tiempo', liquidation: 'liquidación' }
export const exitReason = (r) => REASONS[r] || r

const MADRID = new Intl.DateTimeFormat('es-ES', { timeZone: 'Europe/Madrid', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
export const when = (iso) => MADRID.format(new Date(iso))
