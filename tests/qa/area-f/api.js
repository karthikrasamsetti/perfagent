import http from 'k6/http';
import { check } from 'k6';
// k6 script: run with  k6 run -e QA_SAMPLE_PROJECT=... -e QA_SAMPLE_PLAN=... -e QA_SAMPLE_RUN=... api.js
const B=__ENV.QA_BASE||'http://127.0.0.1:8091', P=__ENV.QA_SAMPLE_PROJECT, T=__ENV.QA_SAMPLE_PLAN, R=__ENV.QA_SAMPLE_RUN;
const routes = {
 projects:'/api/projects', runs:'/api/runs', home_queue:'/api/home/queue', notifications:'/api/notifications',
 plans:`/api/plans?project_id=${P}`, plan:`/api/plans/${T}`, dashboard:`/api/projects/${P}/dashboard`,
 timeline:`/api/projects/${P}/release-timeline`, report:`/api/runs/${R}/report`, rules:`/api/plans/${T}/rule-suggestions`,
 capacity:`/api/plans/${T}/capacity`, reporting_runs:`/api/reporting/runs?project_id=${P}`, data_files:`/api/projects/${P}/data-files`,
 session:'/api/workspace/session', ai_settings:'/api/ai-settings', health:'/api/health',
};
export const options = { vus: Number(__ENV.VUS||1), duration: '30s', summaryTrendStats:['med','p(95)','max'],
  thresholds: Object.fromEntries(Object.keys(routes).map(k=>[`http_req_duration{name:${k}}`,['p(95)<100000']])) };
export default function () {
  for (const [k,u] of Object.entries(routes)) {
    const r = http.get(B+u, { tags: { name: k } });
    check(r, { ok: x => x.status === 200 });
  }
}
