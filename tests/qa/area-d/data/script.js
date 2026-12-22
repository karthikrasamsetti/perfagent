import http from 'k6/http';
import { check, sleep } from 'k6';
export const options = { vus: 2, duration: '10s', thresholds: { http_req_duration: ['p(95)<500'], http_req_failed: ['rate<0.01'] } };
const BASE = 'http://127.0.0.1:8010';
export default function () {
  const res = http.get(`${BASE}/products`);
  check(res, { 'status is 200': (r) => r.status === 200 });
  const login = http.post(`${BASE}/auth/login`, JSON.stringify({ username: 'alice', password: 'Practice-123' }), { headers: { 'Content-Type': 'application/json' } });
  const token = login.json('access_token');
  http.get(`${BASE}/me`, { headers: { Authorization: `Bearer ${token}` } });
  sleep(1);
}
