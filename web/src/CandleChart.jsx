// A candle chart drawn as SVG: price, the value zone, the BTC regime as a background, and the trades marked.
const W = 350, H = 260, PL = 4, PR = 46, PT = 10, PB = 20

export default function CandleChart({ candles, valueZone, trades, regime }) {
  if (!candles.length) return <div className="muted small">Sin velas todavía.</div>
  const lows = candles.map((c) => c[3]), highs = candles.map((c) => c[2])
  let lo = Math.min(...lows), hi = Math.max(...highs)
  const pad = (hi - lo) * 0.05 || 1
  lo -= pad; hi += pad
  const cw = (W - PL - PR) / candles.length
  const x = (i) => PL + i * cw + cw / 2
  const y = (v) => PT + ((hi - v) / (hi - lo)) * (H - PT - PB)
  const index = new Map(candles.map((c, i) => [c[0], i]))
  const dayIndex = (day) => candles.findIndex((c) => c[0].slice(0, 10) >= day)
  const ticks = [0, 1, 2, 3, 4].map((k) => lo + ((hi - lo) * k) / 4)
  const bands = []
  candles.forEach((c, i) => {
    const r = regime[c[0].slice(0, 10)]
    const last = bands[bands.length - 1]
    if (last && last.r === r) last.to = i
    else bands.push({ r, from: i, to: i })
  })
  const markers = []
  trades.forEach((t, k) => {
    const ei = t.entry_time != null && index.has(t.entry_time) ? index.get(t.entry_time) : dayIndex(t.entry_day)
    if (ei >= 0) markers.push({ kind: 'entry', i: ei, k, long: t.side === 'long' })
    if (!t.in_progress && t.exit_day) {
      const xi = dayIndex(t.exit_day)
      if (xi >= 0) markers.push({ kind: 'exit', i: xi, k, stop: t.exit_reason === 'stop' })
    }
  })
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Gráfico de velas con la zona de valor, el régimen de BTC y las operaciones">
      {bands.filter((b) => b.r).map((b) => (
        <rect key={`b${b.from}`} x={x(b.from) - cw / 2} y={PT} width={(b.to - b.from + 1) * cw} height={H - PT - PB}
          fill={b.r > 0 ? '#0f2a1a' : '#2a1a0f'} opacity="0.6" />
      ))}
      {ticks.map((v) => (
        <g key={v}>
          <line x1={PL} x2={W - PR} y1={y(v)} y2={y(v)} stroke="#1f2430" />
          <text x={W - PR + 6} y={y(v) + 4} fontSize="10" fill="#9aa1ad">{v >= 100 ? v.toFixed(0) : v.toPrecision(4)}</text>
        </g>
      ))}
      {candles.map((c, i) => {
        const up = c[4] >= c[1]
        const col = up ? '#4ade80' : '#fb923c'
        return (
          <g key={c[0]}>
            <line x1={x(i)} x2={x(i)} y1={y(c[2])} y2={y(c[3])} stroke={col} />
            <rect x={x(i) - cw * 0.32} y={y(Math.max(c[1], c[4]))} width={cw * 0.64} height={Math.max(1, Math.abs(y(c[1]) - y(c[4])))} fill={col} />
          </g>
        )
      })}
      <polyline fill="none" stroke="#93c5fd" strokeWidth="1.6" points={valueZone.map((v, i) => `${x(i)},${y(v)}`).join(' ')} />
      {markers.map((m) => {
        const cx = x(m.i)
        if (m.kind === 'entry') {
          const cy = m.long ? y(candles[m.i][3]) + 10 : y(candles[m.i][2]) - 10
          const pts = m.long ? `${cx},${cy - 8} ${cx - 6},${cy + 2} ${cx + 6},${cy + 2}` : `${cx},${cy + 8} ${cx - 6},${cy - 2} ${cx + 6},${cy - 2}`
          return <polygon key={`e${m.k}`} data-marker="entry" points={pts} fill="#e6e8ec" />
        }
        const cy = y(candles[m.i][2]) - 12
        return <circle key={`x${m.k}`} data-marker="exit" cx={cx} cy={cy} r="5" fill={m.stop ? '#fb923c' : '#fbbf24'} />
      })}
    </svg>
  )
}
