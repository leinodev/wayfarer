// A stand-in for the parts of Stripe that Wayfarer uses, for the billing E2E only. It never
// talks to the internet. The API keeps customers, checkout sessions and subscriptions in memory;
// the hosted pages ("Pay", the billing portal) send signed webhooks to the Wayfarer API before
// redirecting back, the way Stripe does (Stripe sends them asynchronously; here they're sent
// first so the page after the redirect already shows the new plan).
// Test hooks: POST /test/fail-payment {email} fails the next renewal.
import { createHmac } from 'node:crypto'
import { createServer } from 'node:http'

const port = Number(process.env.FAKE_STRIPE_PORT ?? 8791)
const base = `http://localhost:${port}`
const webhookUrl = process.env.WEBHOOK_URL
const secret = process.env.STRIPE_WEBHOOK_SECRET
const DAY = 86_400

const customers = new Map() // id -> { email, userId }
const sessions = new Map() // id -> params
const subscriptions = new Map() // id -> subscription object
const portalReturns = new Map() // customer -> return_url
let seq = 0
let lastCreated = 0

// Unique across runs too: the dev database keeps customer ids from earlier runs.
const run = Date.now().toString(36)
const id = (prefix) => `${prefix}_e2e_${run}_${++seq}`
const now = () => Math.floor(Date.now() / 1000)
const escape = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`)

async function readBody(req) {
  let raw = ''
  for await (const chunk of req) raw += chunk
  return new URLSearchParams(raw)
}

function send(res, status, body, type = 'application/json') {
  res.writeHead(status, { 'Content-Type': type })
  res.end(typeof body === 'string' ? body : JSON.stringify(body))
}

function redirect(res, location) {
  res.writeHead(303, { Location: location })
  res.end()
}

async function emit(type, object) {
  // Strictly increasing `created`, so Wayfarer's out-of-order guard sees the real order.
  lastCreated = Math.max(now(), lastCreated + 1)
  const payload = JSON.stringify({ id: id('evt'), object: 'event', type, created: lastCreated, data: { object } })
  const t = now()
  const signature = createHmac('sha256', secret).update(`${t}.${payload}`).digest('hex')
  const res = await fetch(webhookUrl, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Stripe-Signature': `t=${t},v1=${signature}` },
    body: payload,
  })
  if (!res.ok) throw new Error(`webhook ${type} answered ${res.status}`)
}

const page = (title, body) => `<!doctype html>
<html lang="en"><head><title>${escape(title)}</title></head><body><main><h1>${escape(title)}</h1>${body}</main></body></html>`

function checkoutPage(session) {
  return page(
    'Fake Stripe Checkout',
    `<p>Paying for ${escape(session.plan)} (${escape(session.price)}).</p>
<form method="post"><button type="submit">Pay</button></form>
<p><a href="${escape(session.cancel_url)}">Back to Wayfarer</a></p>`,
  )
}

function portalPage(customer) {
  const sub = [...subscriptions.values()].find((s) => s.customer === customer && s.status !== 'canceled')
  return page(
    'Fake billing portal',
    `${sub ? `<p>Plan: ${escape(sub.items.data[0].price.id)} (${escape(sub.status)})</p><form method="post"><button type="submit">Cancel plan</button></form>` : '<p>No active plan.</p>'}
<p><a href="${escape(portalReturns.get(customer) ?? '/')}">Return to Wayfarer</a></p>`,
  )
}

async function pay(sessionId, res) {
  const session = sessions.get(sessionId)
  if (!session) return send(res, 404, page('Not found', ''), 'text/html')
  let subscriptionId = null
  if (session.mode === 'subscription') {
    subscriptionId = id('sub')
    const trialEnd = Number(session['subscription_data[trial_end]'] ?? 0)
    const sub = {
      id: subscriptionId,
      object: 'subscription',
      customer: session.customer,
      status: trialEnd > now() ? 'trialing' : 'active',
      cancel_at: null,
      cancel_at_period_end: false,
      items: { object: 'list', data: [{ id: id('si'), price: { id: session.price }, current_period_end: (trialEnd || now()) + 30 * DAY }] },
      metadata: { user_id: session['subscription_data[metadata][user_id]'] ?? '' },
    }
    subscriptions.set(subscriptionId, sub)
  }
  await emit('checkout.session.completed', {
    id: sessionId,
    object: 'checkout.session',
    mode: session.mode,
    customer: session.customer,
    subscription: subscriptionId,
    client_reference_id: session.client_reference_id,
    metadata: { plan: session.plan },
    payment_status: 'paid',
    status: 'complete',
  })
  if (subscriptionId) await emit('customer.subscription.created', subscriptions.get(subscriptionId))
  redirect(res, session.success_url)
}

async function cancelSubscription(sub) {
  sub.status = 'canceled'
  await emit('customer.subscription.deleted', sub)
}

const server = createServer(async (req, res) => {
  try {
    const url = new URL(req.url, base)
    const path = url.pathname
    if (path === '/health') return send(res, 200, { ok: true })

    if (req.method === 'POST' && path === '/v1/customers') {
      const form = await readBody(req)
      const customer = id('cus')
      customers.set(customer, { email: form.get('email'), userId: form.get('metadata[user_id]') })
      return send(res, 200, { id: customer, object: 'customer' })
    }
    if (req.method === 'POST' && path === '/v1/checkout/sessions') {
      const form = Object.fromEntries(await readBody(req))
      const session = id('cs')
      sessions.set(session, { ...form, price: form['line_items[0][price]'], plan: form['metadata[plan]'] })
      return send(res, 200, { id: session, url: `${base}/checkout/${session}` })
    }
    if (req.method === 'POST' && path === '/v1/billing_portal/sessions') {
      const form = await readBody(req)
      portalReturns.set(form.get('customer'), form.get('return_url'))
      return send(res, 200, { url: `${base}/portal/${form.get('customer')}` })
    }
    let match = path.match(/^\/v1\/subscriptions\/([\w-]+)$/)
    if (match) {
      const sub = subscriptions.get(match[1])
      if (!sub) return send(res, 404, { error: { type: 'invalid_request_error', code: 'resource_missing' } })
      if (req.method === 'DELETE') await cancelSubscription(sub)
      else {
        const form = await readBody(req)
        sub.cancel_at_period_end = form.get('cancel_at_period_end') === 'true'
      }
      return send(res, 200, sub)
    }
    match = path.match(/^\/v1\/customers\/([\w-]+)$/)
    if (match && req.method === 'DELETE') {
      customers.delete(match[1])
      return send(res, 200, { id: match[1], deleted: true })
    }

    match = path.match(/^\/checkout\/([\w-]+)$/)
    if (match && req.method === 'GET') {
      const session = sessions.get(match[1])
      return session ? send(res, 200, checkoutPage(session), 'text/html') : send(res, 404, page('Not found', ''), 'text/html')
    }
    if (match && req.method === 'POST') return await pay(match[1], res)

    match = path.match(/^\/portal\/([\w-]+)$/)
    if (match && req.method === 'GET') return send(res, 200, portalPage(match[1]), 'text/html')
    if (match && req.method === 'POST') {
      const sub = [...subscriptions.values()].find((s) => s.customer === match[1] && s.status !== 'canceled')
      if (sub) await cancelSubscription(sub)
      return redirect(res, portalReturns.get(match[1]) ?? '/')
    }

    if (req.method === 'POST' && path === '/test/fail-payment') {
      const email = (await readBody(req)).get('email')
      const customer = [...customers.entries()].find(([, c]) => c.email === email)?.[0]
      const sub = [...subscriptions.values()].find((s) => s.customer === customer && s.status !== 'canceled')
      if (!sub) return send(res, 404, { error: 'no subscription for that email' })
      sub.status = 'past_due'
      await emit('invoice.payment_failed', { id: id('in'), object: 'invoice', customer, subscription: sub.id, attempt_count: 1 })
      await emit('customer.subscription.updated', sub)
      return send(res, 200, { ok: true })
    }
    send(res, 404, { error: { type: 'invalid_request_error', code: 'unknown_path' } })
  } catch (error) {
    console.error(error)
    send(res, 500, { error: { type: 'api_error', code: 'fake_failure' } })
  }
})

server.listen(port, () => console.log(`fake stripe on ${base}`))
