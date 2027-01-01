// Load test for the daily loop: open Today, log progress, read insights.
// Run against a staging copy (never production data), from a machine outside the server:
//
//   k6 run -e BASE=https://staging.example.com -e EMAIL=load@example.com \
//          -e PASSWORD=... -e GOAL_ID=<uuid of one of that account's goals> deploy/k6/load.js
//
// Make the account first: python -m app.cli create-user, then one goal in the app. One sign-in
// is shared by every virtual user (the login limiter would rightly block hundreds of sign-ins).
import http from 'k6/http'
import { check, sleep } from 'k6'

const BASE = __ENV.BASE
const JSON_HEADERS = { 'Content-Type': 'application/json' }

export const options = {
  scenarios: {
    daily_loop: {
      executor: 'ramping-vus',
      stages: [
        { duration: '1m', target: 50 },
        { duration: '3m', target: 200 },
        { duration: '1m', target: 0 },
      ],
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.01'],
    'http_req_duration{name:today}': ['p(95)<400'],
    'http_req_duration{name:log}': ['p(95)<400'],
    'http_req_duration{name:insights}': ['p(95)<1500'],
  },
}

export function setup() {
  const r = http.post(`${BASE}/api/auth/login`, JSON.stringify({ email: __ENV.EMAIL, password: __ENV.PASSWORD }), {
    headers: JSON_HEADERS,
  })
  check(r, { 'signed in': (res) => res.status === 200 })
  return { session: r.cookies.wayfarer_session[0].value }
}

export default function (data) {
  const params = (name) => ({
    headers: { ...JSON_HEADERS, Cookie: `wayfarer_session=${data.session}` },
    tags: { name },
  })
  const today = new Date().toISOString().slice(0, 10)

  check(http.get(`${BASE}/api/today`, params('today')), { 'today 200': (r) => r.status === 200 })
  sleep(1)
  const value = JSON.stringify({ value: Math.floor(Math.random() * 50) })
  check(http.put(`${BASE}/api/goals/${__ENV.GOAL_ID}/entries/${today}`, value, params('log')), {
    'logged': (r) => r.status === 200 || r.status === 201,
  })
  sleep(1)
  check(http.get(`${BASE}/api/insights`, params('insights')), { 'insights 200': (r) => r.status === 200 })
  sleep(3)
}
