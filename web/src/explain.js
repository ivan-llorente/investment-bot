// What each specialist said, in plain Spanish, from the values it recorded.
const QUADRANTS = {
  'new longs': 'nuevos largos', 'short squeeze': 'cierre de cortos', 'new shorts': 'nuevos cortos',
  'long liquidation': 'cierre de largos', unknown: 'sin datos',
}
const REGIME = { bull: 'alcista', bear: 'bajista', unknown: 'desconocido' }
const VERDICT = { agree: 'de acuerdo', reduce: 'reduce el tamaño', veto: 'veto' }

const REGIMES = { trend: 'en tendencia', range: 'en rango', stress: 'en estrés', euphoria: 'en euforia' }
const share = (x) => `${Math.round(x * 100)}%`

// What the agent saw and cost, in one line under its opinion.
export function agentDetail(o) {
  const v = o.values || {}
  if (o.specialist !== 'agent' || !v.models) return null
  const parts = []
  if (v.regime && v.regime.regime) parts.push(`Mercado ${REGIMES[v.regime.regime] || v.regime.regime}`)
  parts.push(v.models.strategist, `prompt ${v.prompt_version}`, `${Number(v.cost_eur || 0).toFixed(3).replace('.', ',')} €`)
  return parts.join(' · ')
}

export function opinion(o, side) {
  const v = o.values || {}
  switch (o.specialist) {
    case 'agent':
      if (o.verdict === 'no answer') return `Agente IA sin respuesta (${v.error}): no entra`
      if (o.verdict === 'anomaly') return `Agente IA: dato imposible (${v.anomaly}): no entra`
      if (o.verdict === 'not reviewed') return 'Agente IA: no revisado (antes del inicio)'
      return `Agente IA: ${o.verdict === 'veto' ? 'veto' : `al ${share(o.multiplier)}`}, confianza ${share(v.confidence || 0)}: ${v.reasons}`
    case 'market_regime':
      if (o.verdict === 'veto') {
        return `Régimen de BTC ${REGIME[v.btc_regime]}: no se abren ${side === 'short' ? 'cortos' : 'largos'}`
      }
      return `Régimen de BTC ${REGIME[v.btc_regime] || ''}: de acuerdo`
    case 'open_interest':
      return `Open interest: ${QUADRANTS[v.quadrant] || v.quadrant} (${v.lookback} días), ${o.verdict === 'reduce' ? 'tamaño a la mitad' : VERDICT[o.verdict]}`
    case 'funding':
      return `Funding: z-score ${Number(v.funding_zscore).toFixed(1)} (límite ${v.threshold}), ${VERDICT[o.verdict]}`
    case 'regime':
      return `Eficiencia de la tendencia ${Number(v.efficiency_ratio).toFixed(2)} (mínimo ${v.threshold}), ${VERDICT[o.verdict]}`
    case 'cross_market':
      return `VIX/VIX3M ${v.vix_ratio == null ? 'sin dato' : Number(v.vix_ratio).toFixed(2)} (límite ${v.threshold}), ${VERDICT[o.verdict]}`
    default:
      return `${o.specialist}: ${VERDICT[o.verdict] || o.verdict}`
  }
}

const SIZE = {
  'risk per trade': 'Riesgo por operación (1%)', 'leverage cap': 'Tope de apalancamiento (2×)',
  'volatility target': 'Volatilidad objetivo (10%)', 'BTC exposure limit': 'Límite de exposición a BTC',
}
export const sizeReason = (r) => SIZE[r] || r || '—'
