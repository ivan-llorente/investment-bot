import CandleChart from './CandleChart.jsx'
import { market, price, signedEur, exitReason } from './format.js'

const TIMEFRAMES = [['1d', '1D'], ['4h', '4H'], ['1h', '1H']]

export default function Market({ symbols, symbol, onSymbol, timeframe, onTimeframe, chart }) {
  const last = chart && chart.candles.length ? chart.candles[chart.candles.length - 1][4] : null
  return (
    <div className="screen">
      <div className="row-between pad-x">
        <label className="select">
          <span className="sr-only">Mercado</span>
          <select value={symbol} onChange={(e) => onSymbol(e.target.value)}>
            {symbols.map((s) => <option key={s} value={s}>{market(s)}</option>)}
          </select>
        </label>
        <div className="segmented" role="group" aria-label="Temporalidad">
          {TIMEFRAMES.map(([tf, label]) => (
            <button type="button" key={tf} aria-pressed={timeframe === tf} className={timeframe === tf ? 'on' : ''} onClick={() => onTimeframe(tf)}>{label}</button>
          ))}
        </div>
      </div>
      {chart && (
        <>
          <div className="pad-x price-line"><span className="price-big">{last != null ? price(last) : '—'}</span><span className="muted small">config. {chart.configuration}</span></div>
          <div className="pad-x"><CandleChart candles={chart.candles} valueZone={chart.value_zone} trades={chart.trades} regime={chart.btc_regime} /></div>
          <div className="legend pad-x">
            <span><i className="swatch zone"></i>Zona de valor (media 20 velas)</span>
            <span><i className="swatch bull"></i>BTC alcista</span>
            <span><i className="swatch bear"></i>BTC bajista</span>
          </div>
          <h2 className="section-title">Operaciones en este gráfico</h2>
          <div className="list">
            {chart.trades.length === 0 && <div className="muted small">Ninguna todavía.</div>}
            {[...chart.trades].reverse().map((t, i) => (
              <div className="list-row" key={i}>
                <span>{t.entry_day} · {t.side === 'long' ? 'largo' : 'corto'} · {t.in_progress ? 'abierta' : exitReason(t.exit_reason)}</span>
                <strong className={t.pnl_eur >= 0 ? 'up' : 'down'}>{signedEur(t.pnl_eur)}</strong>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  )
}
