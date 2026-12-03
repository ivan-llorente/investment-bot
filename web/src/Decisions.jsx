import { Fragment } from 'react'
import { eur, exitReason, market, price, signedEur, when } from './format.js'
import { agentDetail, opinion, sizeReason } from './explain.js'

const KIND = { entry: 'ENTRADA', exit: 'SALIDA', stop: 'STOP', veto: 'VETO' }

export default function Decisions({ items, onSeeChart }) {
  if (!items.length) return <div className="muted small pad">Todavía no hay decisiones.</div>
  return (
    <div className="timeline">
      {items.map((d, i) => (
        <article className={`decision ${d.kind}`} key={`${d.kind}-${d.symbol}-${d.time}-${i}`}>
          <div className="muted tiny">{when(d.time)}</div>
          <div className="row-between">
            <div className="row-gap">
              <span className={`kind ${d.kind}`}>{KIND[d.kind]}</span>
              <strong>{market(d.symbol)} · {d.side === 'long' ? 'largo' : 'corto'} · {d.configuration}</strong>
            </div>
            {d.kind === 'entry' && <span className="muted small">{eur(d.notional_eur)}</span>}
            {(d.kind === 'exit' || d.kind === 'stop') && <strong className={d.pnl_eur >= 0 ? 'up' : 'down'}>{signedEur(d.pnl_eur)}</strong>}
          </div>
          {d.kind === 'veto' && <p className="why">{d.opinions.filter((o) => o.multiplier === 0).map((o) => opinion(o, d.side)).join('. ')}.</p>}
          {d.kind === 'exit' && <p className="why">Salida por {exitReason(d.exit_reason)}.</p>}
          {d.kind === 'entry' && (
            <dl className="facts">
              <dt>Tendencia</dt><dd>{(d.horizons || []).join(', ')} días {d.side === 'long' ? 'alcistas' : 'bajistas'}</dd>
              <dt>Disparador</dt><dd>Retroceso a la zona de valor en velas de {d.trigger_hours} h</dd>
              {d.opinions.map((o, k) => (
                <Fragment key={k}>
                  <dt>{o.specialist === 'agent' ? 'Agente' : 'Especialista'}</dt>
                  <dd>{opinion(o, d.side)}{agentDetail(o) && <div className="muted tiny">{agentDetail(o)}</div>}</dd>
                </Fragment>
              ))}
              <dt>Tamaño fijado por</dt><dd>{sizeReason(d.size_reason)}</dd>
              <dt>Entrada · stop</dt><dd className="mono">{price(d.entry_price)} · {price(d.stop)}</dd>
              {d.below_kraken_minimum && (<Fragment><dt>Mínimo de Kraken</dt><dd className="down">Por debajo: con dinero real no se podría colocar</dd></Fragment>)}
              {d.counterfactual && (<Fragment><dt>{d.counterfactual.without_agent ? `Sin agente (${d.counterfactual.name})` : 'Sin especialistas'}</dt><dd>{d.counterfactual.took_it ? `También entra (${eur(d.counterfactual.notional_eur)})` : 'No entra'}</dd></Fragment>)}
            </dl>
          )}
          {onSeeChart && d.kind !== 'veto' && (
            <button type="button" className="link" onClick={() => onSeeChart(d.symbol)}>Ver en el gráfico →</button>
          )}
        </article>
      ))}
    </div>
  )
}
