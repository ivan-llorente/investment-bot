// The browser side of passkeys: turn the server's options into what navigator.credentials expects, and back.
const toBuffer = (b64url) => Uint8Array.from(atob(b64url.replace(/-/g, '+').replace(/_/g, '/').padEnd(Math.ceil(b64url.length / 4) * 4, '=')), (c) => c.charCodeAt(0)).buffer
const toB64url = (buffer) => btoa(String.fromCharCode(...new Uint8Array(buffer))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')

async function post(path, body) {
  const answer = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  const data = await answer.json().catch(() => ({}))
  if (!answer.ok) throw new Error(data.detail || 'No se pudo completar.')
  return data
}

export async function registerPasskey(code) {
  const { request_id, options } = await post('/api/passkey/register/options', { code })
  const created = await navigator.credentials.create({ publicKey: {
    ...options, challenge: toBuffer(options.challenge), user: { ...options.user, id: toBuffer(options.user.id) },
    excludeCredentials: (options.excludeCredentials || []).map((c) => ({ ...c, id: toBuffer(c.id) })),
  } })
  const credential = { id: created.id, rawId: toB64url(created.rawId), type: created.type, response: {
    clientDataJSON: toB64url(created.response.clientDataJSON), attestationObject: toB64url(created.response.attestationObject),
  } }
  return post('/api/passkey/register/verify', { request_id, code, credential })
}

// Stop or resume, confirmed with the passkey: the server only acts after the signature checks out.
export async function confirmAction(action, configuration, policy) {
  const { request_id, options } = await post('/api/control/options', { action, configuration, policy })
  const got = await navigator.credentials.get({ publicKey: {
    ...options, challenge: toBuffer(options.challenge),
    allowCredentials: (options.allowCredentials || []).map((c) => ({ ...c, id: toBuffer(c.id) })),
  } })
  const credential = { id: got.id, rawId: toB64url(got.rawId), type: got.type, response: {
    clientDataJSON: toB64url(got.response.clientDataJSON), authenticatorData: toB64url(got.response.authenticatorData),
    signature: toB64url(got.response.signature), userHandle: got.response.userHandle ? toB64url(got.response.userHandle) : null,
  } }
  return post('/api/control/verify', { request_id, credential })
}

export { toBuffer, toB64url }
