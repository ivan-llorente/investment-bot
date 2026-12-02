import { eur, exitReason, market, price, side, signedEur, signedPct, pct, tone, when } from './format.js'

export default function Summary({ data, onOpenDecisions }) {
  const inProgress = data.in_progress || []
  const openResult = inProgress.reduce((sum, t) => sum + (t.pnl_eur || 0), 0)
  const backtest = data.backtest
  return (
    <div className="screen">
      {data.stopped && (
        <div className="alert" role="alert">Parada desde el {data.stopped.from_day} ({data.stopped.policy === 'close' ? 'cierra posiciones' : 'mantiene posiciones'}): {data.stopped.reason.startsWith('loss limit') ? 'límite de pérdida' : 'a mano'}. No abre nada nuevo.</div>
      )}
      {data.stale_markets.length > 0 && (
        <div className="alert" role="alert">Sin datos: {data.stale_markets.map(market).join(', ')}. No se abren posiciones ahí.</div>
      )}
      <section className="hero">
        <div className="label">Balance de la cuenta</div>
        <div className="balance">{eur(data.balance_eur)}</div>
        <div className="row-baseline">
          <span className={`gain ${tone(data.gain_eur)}`}>{signedEur(data.gain_eur)} · {signedPct(data.gain_pct)}</span>
          <span className="muted small">desde el {data.start_day} · {eur(data.capital_eur)} iniciales</span>
        </div>
      </section>
      <section className="stats">
        <div className="stat"><div className="label">Hoy</div><div className={`value ${tone(data.today_eur)}`}>{signedEur(data.today_eur)}</div></div>
        <div className="stat"><div className="label">Caída máx.</div><div className="value">{pct(data.max_drawdown)} <span className="muted small">de {pct(data.loss_limit, 0)}</span></div></div>
        <div className="stat">
          <div className="label">Backtest</div>
          <div className={`value small-value ${backtest && backtest.diverges.length ? 'down' : 'info'}`}>
            {!backtest ? 'Sin datos' : backtest.diverges.length ? 'Se separa' : 'En lo esperado'}
          </div>
        </div>
      </section>
      <div className="section-head">
        <h2>Operaciones en curso ({inProgress.length})</h2>
        {inProgress.length > 0 && <span className="muted small">{signedEur(openResult)} abiertas</span>}
      </div>
      <div className="cards">
        {inProgress.length === 0 && <div className="muted small">Ninguna ahora mismo.</div>}
        {inProgress.map((t) => (
          <button type="button" className="card" key={`${t.symbol}-${t.entry_time}`} onClick={() => onOpenDecisions && onOpenDecisions(t.symbol)}>
            <div className="row-between">
              <div className="row-gap"><strong className="big">{market(t.symbol)}</strong><span className={`pill ${t.side}`}>{side(t.side)}</span></div>
              <strong className={tone(t.pnl_eur)}>{signedEur(t.pnl_eur)} · {signedPct(t.pnl_eur / t.notional_eur)}</strong>
            </div>
            <div className="row-between mono muted small">
              <span>{price(t.entry_price)} → {price((data.prices || {})[t.symbol] ?? t.entry_price)}</span>
              <span>stop {price(t.current_stop ?? t.stop)}</span>
              <span>{eur(t.notional_eur).replace(',00', '')}</span>
            </div>
          </button>
        ))}
      </div>
      <h2 className="section-title">Últimas cerradas</h2>
      <div className="list">
        {(data.recent_closed || []).map((t, i) => (
          <div className="list-row" key={i}>
            <span>{market(t.symbol)} · {t.side === 'long' ? 'largo' : 'corto'} · {exitReason(t.exit_reason)}</span>
            <strong className={tone(t.pnl_eur)}>{signedEur(t.pnl_eur)}</strong>
          </div>
        ))}
      </div>
      <div className="footnote">
        <span className={`dot ${data.stale_markets.length ? 'bad' : 'ok'}`} aria-hidden="true"></span>
        {data.stale_markets.length ? 'Hay mercados sin datos' : 'Datos al día'} · última ejecución {when(data.last_run_utc)}
      </div>
    </div>
  )
}
