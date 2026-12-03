import { market, num, pct, signedEur, signedPct, eur, tone } from './format.js'

const PERIODS = [['week', 'Semana'], ['month', 'Mes'], ['year', 'Año'], ['custom', 'Libre']]

export function periodRange(kind, today = new Date()) {
  const iso = (d) => d.toISOString().slice(0, 10)
  const end = iso(today)
  if (kind === 'week') { const d = new Date(today); d.setUTCDate(d.getUTCDate() - 6); return [iso(d), end] }
  if (kind === 'month') return [`${end.slice(0, 7)}-01`, end]
  if (kind === 'year') return [`${end.slice(0, 4)}-01-01`, end]
  return null
}

const VERDICT = { agree: 'de acuerdo', reduce: 'recorta', veto: 'veto', 'no answer': 'sin respuesta', anomaly: 'dato imposible' }

// Story 9: since the start, each decision with and without the agent, and the total net of what the AI cost.
function AgentComparison({ agent }) {
  return (
    <>
      <h2 className="section-title">Agente frente a {agent.against}</h2>
      <div className="list">
        <div className="list-row"><span>Diferencia en las operaciones</span><span className={tone(agent.difference_eur)}>{signedEur(agent.difference_eur)}</span></div>
        <div className="list-row"><span>Coste de la IA</span><span>{eur(agent.ai_cost_eur)}</span></div>
        <div className="list-row"><strong>Neto</strong><strong className={tone(agent.net_eur)}>{signedEur(agent.net_eur)}</strong></div>
        <div className="list-row muted small"><span>Presupuesto</span><span>{eur(agent.cost_month_eur)} de {num(agent.monthly_budget_eur, 0)} € este mes</span></div>
      </div>
      <div className="list">
        {agent.decisions.map((d, i) => (
          <div className="list-row" key={i}>
            <span>{market(d.symbol)} · {d.side === 'long' ? 'largo' : 'corto'} · {VERDICT[d.verdict] || d.verdict}{d.verdict === 'reduce' ? ` al ${Math.round(d.multiplier * 100)}%` : ''}{d.confidence != null ? ` · confianza ${Math.round(d.confidence * 100)}%` : ''}<div className="muted tiny">{d.entry_day} · con agente {signedEur(d.pnl_with_eur)} · sin él {signedEur(d.pnl_without_eur)}</div></span>
            <span className={tone(d.difference_eur)}>{signedEur(d.difference_eur)}</span>
          </div>
        ))}
      </div>
    </>
  )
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
          {data.agent && <AgentComparison agent={data.agent} />}
          <a className="link pad-x" href={`/api/trades.csv?configuration=${encodeURIComponent(configuration)}`} download>Descargar todas las operaciones (hoja de cálculo) →</a>
          <a className="link pad-x" href={`/api/tax/${data.end.slice(0, 4)}.xlsx?configuration=${encodeURIComponent(configuration)}`} download>Descargar para la declaración de {data.end.slice(0, 4)} →</a>
        </>
      )}
    </div>
  )
}
