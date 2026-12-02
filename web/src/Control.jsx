import { useEffect, useState } from 'react'
import { confirmAction, registerPasskey } from './passkey.js'

// Story 5: stop or resume the configuration on screen, confirmed with Ivan's passkey.
export default function Control({ configuration, stopped, onDone }) {
  const [registered, setRegistered] = useState(null)
  const [policy, setPolicy] = useState('close')
  const [code, setCode] = useState('')
  const [message, setMessage] = useState(null)

  useEffect(() => { fetch('/api/passkey').then((r) => r.json()).then((d) => setRegistered(d.registered)).catch(() => setRegistered(false)) }, [])

  const run = async (fn) => {
    setMessage(null)
    try { const r = await fn(); setMessage(r.message); onDone && onDone() } catch (e) { setMessage(e.message) }
  }

  if (registered === null) return null
  if (!registered) {
    return (
      <section className="control">
        <h2>Parar el bot</h2>
        <p className="muted small">Registra tu passkey una vez con el código que da el servidor (<code>python -m investment_bot.passkeys</code>).</p>
        <div className="row-gap">
          <label className="sr-only" htmlFor="code">Código</label>
          <input id="code" inputMode="numeric" value={code} onChange={(e) => setCode(e.target.value)} placeholder="Código" />
          <button type="button" className="chip on" onClick={() => run(async () => { const r = await registerPasskey(code); setRegistered(true); return r })}>Registrar passkey</button>
        </div>
        {message && <p className="small">{message}</p>}
      </section>
    )
  }
  return (
    <section className="control">
      <h2>{stopped ? 'Configuración parada' : 'Parar el bot'}</h2>
      {!stopped && (
        <div className="segmented" role="group" aria-label="Qué hacer con las posiciones">
          <button type="button" aria-pressed={policy === 'close'} className={policy === 'close' ? 'on' : ''} onClick={() => setPolicy('close')}>Cerrar posiciones</button>
          <button type="button" aria-pressed={policy === 'freeze'} className={policy === 'freeze' ? 'on' : ''} onClick={() => setPolicy('freeze')}>Congelar</button>
        </div>
      )}
      <div className="row-gap">
        {stopped
          ? <button type="button" className="danger" onClick={() => run(() => confirmAction('resume', configuration, 'close'))}>Reactivar con passkey</button>
          : <>
              <button type="button" className="danger" onClick={() => run(() => confirmAction('stop', configuration, policy))}>Parar esta configuración</button>
              <button type="button" className="danger" onClick={() => run(() => confirmAction('stop', 'todo', policy))}>Parar todo</button>
            </>}
      </div>
      {message && <p className="small">{message}</p>}
    </section>
  )
}
