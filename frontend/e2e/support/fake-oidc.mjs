// A stand-in for Google's OpenID Connect endpoints, for E2E only. It never talks to the
// internet: /authorize shows a one-field "choose an account" page, /token checks PKCE and
// returns an RS256 id_token, /jwks publishes the public key.
import { createHash, generateKeyPairSync, randomBytes, sign } from 'node:crypto'
import { createServer } from 'node:http'

const port = Number(process.env.FAKE_OIDC_PORT ?? 8790)
const issuer = `http://localhost:${port}`
const { privateKey, publicKey } = generateKeyPairSync('rsa', { modulusLength: 2048 })
const kid = 'e2e-key'
const jwk = { ...publicKey.export({ format: 'jwk' }), kid, alg: 'RS256', use: 'sig' }
const codes = new Map()

const b64url = (input) => Buffer.from(input).toString('base64url')
const escape = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`)

function idToken(claims) {
  const header = b64url(JSON.stringify({ alg: 'RS256', typ: 'JWT', kid }))
  const body = b64url(JSON.stringify(claims))
  const signature = sign('RSA-SHA256', Buffer.from(`${header}.${body}`), privateKey).toString('base64url')
  return `${header}.${body}.${signature}`
}

async function readForm(req) {
  let raw = ''
  for await (const chunk of req) raw += chunk
  return new URLSearchParams(raw)
}

function send(res, status, body, type = 'application/json') {
  res.writeHead(status, { 'Content-Type': type })
  res.end(typeof body === 'string' ? body : JSON.stringify(body))
}

const page = (params) => `<!doctype html>
<html lang="en"><head><title>Fake Google</title></head><body>
<main><h1>Choose an account</h1>
<form method="post" action="/authorize">
${[...params].map(([k, v]) => `<input type="hidden" name="${escape(k)}" value="${escape(v)}">`).join('\n')}
<label>Google email <input name="login_email" type="email" required></label>
<button type="submit">Continue</button>
</form></main></body></html>`

createServer(async (req, res) => {
  const url = new URL(req.url, issuer)
  if (req.method === 'GET' && url.pathname === '/health') return send(res, 200, { ok: true })
  if (req.method === 'GET' && url.pathname === '/jwks') return send(res, 200, { keys: [jwk] })
  if (req.method === 'GET' && url.pathname === '/authorize') {
    return send(res, 200, page(url.searchParams), 'text/html; charset=utf-8')
  }
  if (req.method === 'POST' && url.pathname === '/authorize') {
    const form = await readForm(req)
    const email = form.get('login_email') ?? ''
    const code = randomBytes(16).toString('hex')
    codes.set(code, {
      email,
      clientId: form.get('client_id'),
      nonce: form.get('nonce'),
      challenge: form.get('code_challenge'),
      redirectUri: form.get('redirect_uri'),
    })
    const back = new URL(form.get('redirect_uri'))
    back.searchParams.set('code', code)
    back.searchParams.set('state', form.get('state') ?? '')
    res.writeHead(302, { Location: back.toString() })
    return res.end()
  }
  if (req.method === 'POST' && url.pathname === '/token') {
    const form = await readForm(req)
    const grant = codes.get(form.get('code') ?? '')
    codes.delete(form.get('code') ?? '')
    const verifier = form.get('code_verifier') ?? ''
    const challenge = createHash('sha256').update(verifier).digest('base64url')
    if (!grant || grant.challenge !== challenge || grant.redirectUri !== form.get('redirect_uri')) {
      return send(res, 400, { error: 'invalid_grant' })
    }
    const now = Math.floor(Date.now() / 1000)
    return send(res, 200, {
      token_type: 'Bearer',
      id_token: idToken({
        iss: issuer,
        aud: grant.clientId,
        sub: `google-${createHash('sha256').update(grant.email).digest('hex').slice(0, 16)}`,
        email: grant.email,
        email_verified: true,
        nonce: grant.nonce,
        iat: now,
        exp: now + 300,
      }),
    })
  }
  send(res, 404, { error: 'not_found' })
}).listen(port, () => console.log(`fake_oidc_listening ${issuer}`))
