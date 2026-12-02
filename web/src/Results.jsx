import { pct, signedEur, signedPct, eur, tone } from './format.js'

const PERIODS = [['week', 'Semana'], ['month', 'Mes'], ['year', 'Año'], ['custom', 'Libre']]

export function periodRange(kind, today = new Date()) {
  const iso = (d) => d.toISOString().slice(0, 10)
  const end = iso(today)
  if (kind === 'week') { const d = new Date(today); d.setUTCDate(d.getUTCDate() - 6); return [iso(d), end] }
  if (kind === 'month') return [`${end.slice(0, 7)}-01`, end]
  if (kind === 'year') return [`${end.slice(0, 4)}-01-01`, end]
  return null
}

export default function Results({ data, period, onPeriod, range, onRange, configuration }) {
  return (
    <div className="screen">
      <div className="filters">
        {PERIODS.map(([id, label]) => (
          <button type="button" key={id} aria-pressed={period === id} className={`chip ${period === id ? 'on' : ''}`} onClick={() => onPeriod(id)}>{label}</button>
        ))}
      </div>
      {period === 'custom' && (
        <div className="filters">
          <label className="date">Desde <input type="date" value={range[0]} onChange={(e) => onRange([e.target.value, range[1]])} /></label>
          <label className="date">Hasta <input type="date" value={range[1]} onChange={(e) => onRange([range[0], e.target.value])} /></label>
        </div>
      )}
      {data && (
        <>
          <section className="hero">
            <div className="label">Resultado neto · {data.start} a {data.end} · {data.mode === 'simulation' ? 'simulación' : 'real'}</div>
            <div className={`balance ${tone(data.result_eur)}`}>{signedEur(data.result_eur)}</div>
            <div className="row-baseline"><span className={`gain ${tone(data.result_pct)}`}>{signedPct(data.result_pct)}</span></div>
          </section>
          <section className="stats">
            <div className="stat"><div className="label">Caída máx.</div><div className="value">{pct(data.max_drawdown)}</div></div>
            <div className="stat"><div className="label">Operaciones</div><div className="value">{data.trades}</div></div>
            <div className="stat"><div className="label">Ganadoras</div><div className="value">{data.trades ? pct(data.won_share, 0) : '—'}</div></div>
          </section>
          <h2 className="section-title">Costes pagados</h2>
          <div className="list">
            <div className="list-row"><span>Comisiones</span><span>{eur(data.fees_eur)}</span></div>
            <div className="list-row"><span>Deslizamiento</span><span>{eur(data.slippage_eur)}</span></div>
            <div className="list-row"><span>Funding</span><span>{eur(data.funding_eur)}</span></div>
          </div>
          <a className="link pad-x" href={`/api/trades.csv?configuration=${encodeURIComponent(configuration)}`} download>Descargar todas las operaciones (hoja de cálculo) →</a>
          <a className="link pad-x" href={`/api/tax/${data.end.slice(0, 4)}.xlsx?configuration=${encodeURIComponent(configuration)}`} download>Descargar para la declaración de {data.end.slice(0, 4)} →</a>
        </>
      )}
    </div>
  )
}
