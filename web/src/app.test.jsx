import { afterEach, describe, expect, it } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import Summary from './Summary.jsx'
import Decisions from './Decisions.jsx'
import CandleChart from './CandleChart.jsx'
import Results, { periodRange } from './Results.jsx'

afterEach(cleanup)

const summary = {
  mode: 'simulation', last_run_utc: '2026-12-05T14:02:00Z', start_day: '2026-12-04',
  configurations: ['A', 'B'], configuration: 'A', capital_eur: 1000, balance_eur: 1043.2, gain_eur: 43.2,
  gain_pct: 0.0432, today_eur: 8.4, max_drawdown: 0.021, loss_limit: 0.2, backtest: null,
  in_progress: [{ symbol: 'PF_SOLUSD', side: 'long', entry_price: 142.3, current_stop: 136.8, stop: 136.8,
    notional_eur: 460, pnl_eur: 9.2, in_progress: true, entry_time: '2026-12-05T12:00:00Z' }],
  recent_closed: [{ symbol: 'PF_XRPUSD', side: 'long', exit_reason: 'signal', pnl_eur: 14.1, in_progress: false }],
  stale_markets: [], prices: { PF_SOLUSD: 145.15 },
}

describe('the summary', () => {
  it('opens on the balance, the gain and the trades in progress', () => {
    render(<Summary data={summary} />)
    expect(screen.getByText('1043,20 €')).toBeTruthy()
    expect(screen.getByText(/\+43,20 € · \+4,3%/)).toBeTruthy()
    expect(screen.getByText('SOL')).toBeTruthy()
    expect(screen.getByText('Operaciones en curso (1)')).toBeTruthy()
  })

  it('shows a stale market before anything else', () => {
    const { container } = render(<Summary data={{ ...summary, stale_markets: ['PF_SOLUSD'] }} />)
    expect(container.firstChild.textContent.startsWith('Sin datos: SOL')).toBe(true)
  })
})

describe('a stopped configuration', () => {
  it('says so at the top', () => {
    render(<Summary data={{ ...summary, stopped: { from_day: '2026-12-08', policy: 'close', reason: 'loss limit: drawdown 20.4% (limit 20%)' } }} />)
    expect(screen.getByRole('alert').textContent).toMatch(/Parada desde el 2026-12-08 \(cierra posiciones\): límite de pérdida/)
  })
})

describe('the decisions', () => {
  it('shows a veto with its reason', () => {
    render(<Decisions items={[{ kind: 'veto', time: '2026-12-05T00:00:00Z', symbol: 'PF_XRPUSD', side: 'short',
      configuration: 'B', opinions: [{ specialist: 'market_regime', verdict: 'veto', multiplier: 0,
        values: { btc_regime: 'bull', rule: 'follow the regime' } }] }]} />)
    expect(screen.getByText('VETO')).toBeTruthy()
    expect(screen.getByText(/Régimen de BTC alcista/)).toBeTruthy()
  })
})

describe('the market chart', () => {
  it('marks every entry and exit of the configuration', () => {
    const candles = Array.from({ length: 30 }, (_, i) => [`2026-12-0${1 + Math.floor(i / 6)}T${String((i % 6) * 4).padStart(2, '0')}:00:00Z`, 100 + i, 102 + i, 99 + i, 101 + i])
    const trades = [{ entry_time: candles[10][0], entry_day: '2026-12-02', side: 'long', in_progress: false,
      exit_day: '2026-12-04', exit_reason: 'signal', pnl_eur: 3 }]
    const { container } = render(<CandleChart candles={candles} valueZone={candles.map((c) => c[4])} trades={trades} regime={{}} />)
    expect(container.querySelectorAll('[data-marker="entry"]').length).toBe(1)
    expect(container.querySelectorAll('[data-marker="exit"]').length).toBe(1)
  })
})

describe('the results', () => {
  it('give a period its own dates', () => {
    expect(periodRange('month', new Date('2026-12-15T10:00:00Z'))).toEqual(['2026-12-01', '2026-12-15'])
    expect(periodRange('week', new Date('2026-12-15T10:00:00Z'))).toEqual(['2026-12-09', '2026-12-15'])
  })

  it('show the net result, the costs and the download', () => {
    render(<Results data={{ mode: 'simulation', start: '2026-12-01', end: '2026-12-15', result_eur: -12.5, result_pct: -0.0125,
      max_drawdown: 0.03, trades: 4, won_share: 0.25, fees_eur: 2, slippage_eur: 4, funding_eur: 1 }}
      period="month" onPeriod={() => {}} range={['2026-12-01', '2026-12-15']} onRange={() => {}} configuration="A" />)
    expect(screen.getByText('−12,50 €')).toBeTruthy()
    expect(screen.getByText(/Descargar todas las operaciones/).getAttribute('href')).toBe('/api/trades.csv?configuration=A')
    expect(screen.getByText(/Descargar para la declaración de 2026/).getAttribute('href')).toBe('/api/tax/2026.xlsx?configuration=A')
  })
})

describe('the passkey helpers', () => {
  it('turn base64url into bytes and back', async () => {
    const { toBuffer, toB64url } = await import('./passkey.js')
    expect(toB64url(toBuffer('cGhvbmU'))).toBe('cGhvbmU')
  })
})
