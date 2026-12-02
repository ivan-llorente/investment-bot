import { useCallback, useEffect, useState } from 'react'
import Summary from './Summary.jsx'
import Decisions from './Decisions.jsx'
import Market from './Market.jsx'
import { market } from './format.js'

const MARKETS = ['PF_XBTUSD', 'PF_SOLUSD', 'PF_LINKUSD', 'PF_NEARUSD', 'PF_XRPUSD', 'PF_XLMUSD', 'PF_AAVEUSD', 'PF_PAXGUSD']

async function get(path, params) {
  const query = new URLSearchParams(Object.entries(params || {}).filter(([, v]) => v != null && v !== ''))
  const answer = await fetch(`${path}${query.size ? `?${query}` : ''}`)
  if (!answer.ok) throw new Error(`${answer.status}`)
  return answer.json()
}

export default function App() {
  const [tab, setTab] = useState('summary')
  const [configuration, setConfiguration] = useState(null)
  const [summary, setSummary] = useState(null)
  const [decisions, setDecisions] = useState([])
  const [marketFilter, setMarketFilter] = useState('')
  const [withVetoes, setWithVetoes] = useState(true)
  const [symbol, setSymbol] = useState('PF_XBTUSD')
  const [timeframe, setTimeframe] = useState('4h')
  const [chart, setChart] = useState(null)
  const [error, setError] = useState(null)
  const [version, setVersion] = useState(0)

  // The service runs every hour; the page reloads its data when the state changes.
  useEffect(() => {
    const events = new EventSource('/api/events')
    events.addEventListener('update', () => setVersion((v) => v + 1))
    return () => events.close()
  }, [])

  const load = useCallback(async () => {
    try {
      const s = await get('/api/summary', { configuration })
      setSummary(s)
      if (!configuration) setConfiguration(s.configuration)
      setDecisions(await get('/api/decisions', { configuration: s.configuration, market: marketFilter, vetoes: withVetoes }))
      setChart(await get(`/api/market/${symbol}`, { timeframe, configuration: s.configuration }))
      setError(null)
    } catch (e) {
      setError(e.message === '503' ? 'El servicio todavía no ha hecho su primera ejecución.' : 'No se pueden leer los datos del bot.')
    }
  }, [configuration, marketFilter, withVetoes, symbol, timeframe])

  useEffect(() => { load() }, [load, version])

  const seeChart = (s) => { setSymbol(s); setTab('market') }
  const seeDecisions = (s) => { setMarketFilter(s); setTab('decisions') }

  return (
    <div className="app">
      <header className="top">
        <div className="title">Bot de trading</div>
        {summary && <span className={`mode ${summary.mode}`}>{summary.mode === 'simulation' ? 'SIMULACIÓN' : 'REAL'}</span>}
      </header>
      {summary && (
        <div className="configs" role="group" aria-label="Configuración">
          {summary.configurations.map((c) => (
            <button type="button" key={c} aria-pressed={c === configuration} className={c === configuration ? 'on' : ''} onClick={() => setConfiguration(c)}>{c}</button>
          ))}
        </div>
      )}
      <main>
        {error && <div className="alert" role="alert">{error}</div>}
        {summary && tab === 'summary' && <Summary data={summary} onOpenDecisions={seeDecisions} />}
        {summary && tab === 'decisions' && (
          <div className="screen">
            <div className="filters">
              <label className="select small-select">
                <span className="sr-only">Mercado</span>
                <select value={marketFilter} onChange={(e) => setMarketFilter(e.target.value)}>
                  <option value="">Todos los mercados</option>
                  {MARKETS.map((s) => <option key={s} value={s}>{market(s)}</option>)}
                </select>
              </label>
              <button type="button" aria-pressed={withVetoes} className={`chip ${withVetoes ? 'on' : ''}`} onClick={() => setWithVetoes(!withVetoes)}>Incluir vetos</button>
            </div>
            <Decisions items={decisions} onSeeChart={seeChart} />
          </div>
        )}
        {summary && tab === 'market' && (
          <Market symbols={MARKETS} symbol={symbol} onSymbol={setSymbol} timeframe={timeframe} onTimeframe={setTimeframe} chart={chart} />
        )}
      </main>
      <nav className="tabs" aria-label="Secciones">
        {[['summary', 'Resumen'], ['decisions', 'Decisiones'], ['market', 'Mercado']].map(([id, label]) => (
          <button type="button" key={id} aria-current={tab === id ? 'page' : undefined} className={tab === id ? 'on' : ''} onClick={() => setTab(id)}>{label}</button>
        ))}
      </nav>
    </div>
  )
}
