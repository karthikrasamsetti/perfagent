"""Bot protection in generated k6 scripts (F6): tell a WAF or CDN challenge from a site failure.

Every HTTP step's response goes through perfagentBotCheck. It looks only at statuses a block
uses (403, 405, 429, 503, and AWS WAF's 202 challenge), headers first, then the first 2 KB of
the body. A hit adds to the counter perfagent_bot_blocked {vendor, name}. When more than a fifth
of a virtual user's first 20 or more requests are blocked, the test stops with
"Blocked by bot protection (<vendor>)": the rest of the run would measure the wall, not the site.

Detection is a hint. Vendors change their pages; an unknown block is still reported as the
plain errors it is.
"""

from __future__ import annotations

# Shown in the run message and the report.
VENDOR_LABELS = {
    "cloudflare": "Cloudflare",
    "akamai": "Akamai",
    "aws_waf": "AWS WAF",
    "azure_front_door": "Azure Front Door",
    "imperva": "Imperva",
    "unknown": "an unknown vendor",
}
BOT_METRIC = "perfagent_bot_blocked"
ABORT_PREFIX = "Blocked by bot protection"
MIN_REQUESTS = 20  # per virtual user, before the early stop is judged
MAX_SHARE = 0.2

BOT_HELPER = f"""import {{ Counter as PerfagentCounter }} from 'k6/metrics';
import perfagentExecution from 'k6/execution';
const perfagentBotBlocked = new PerfagentCounter('{BOT_METRIC}');
const perfagentBotLabels = {{ cloudflare: 'Cloudflare', akamai: 'Akamai', aws_waf: 'AWS WAF',
  azure_front_door: 'Azure Front Door', imperva: 'Imperva', unknown: 'an unknown vendor' }};
const perfagentBotSeen = {{ requests: 0, blocked: 0 }};
function perfagentBotVendor(res) {{
  const headers = res.headers || {{}};
  const header = name => {{
    for (const key in headers) if (key.toLowerCase() === name) return String(headers[key]);
    return '';
  }};
  const status = res.status;
  if (header('x-amzn-waf-action')) return 'aws_waf';
  if (![403, 405, 429, 503].includes(status)) return '';
  if (header('cf-mitigated') === 'challenge') return 'cloudflare';
  const server = header('server').toLowerCase();
  let body = '';
  try {{ body = String(res.body || '').slice(0, 2048); }} catch (e) {{ body = ''; }}
  if (server.includes('cloudflare') && (header('cf-ray') || body.includes('Just a moment'))) return 'cloudflare';
  if (server.includes('akamaighost') || (body.includes('Access Denied') && body.includes('Reference #'))) return 'akamai';
  if (header('x-azure-ref') && body.includes('The request is blocked')) return 'azure_front_door';
  if (header('x-iinfo') || body.includes('Incapsula incident')) return 'imperva';
  if (header('content-type').toLowerCase().includes('text/html') && /challenge-platform|captcha/i.test(body)) return 'unknown';
  return '';
}}
function perfagentBotCheck(res, name) {{
  perfagentBotSeen.requests += 1;
  const vendor = perfagentBotVendor(res);
  if (!vendor) return;
  perfagentBotSeen.blocked += 1;
  perfagentBotBlocked.add(1, {{ vendor: vendor, name: name }});
  if (perfagentBotSeen.requests >= {MIN_REQUESTS} && perfagentBotSeen.blocked / perfagentBotSeen.requests > {MAX_SHARE}) {{
    perfagentExecution.test.abort('{ABORT_PREFIX} (' + perfagentBotLabels[vendor] + ')');
  }}
}}"""


def abort_vendor(logs: list[str]) -> str | None:
    """The vendor label of a bot protection stop found in the run logs, or None."""
    for line in reversed(logs):
        if ABORT_PREFIX in line:
            tail = line.split(ABORT_PREFIX, 1)[1]
            return (
                tail[tail.find("(") + 1 : tail.find(")")] if "(" in tail and ")" in tail else VENDOR_LABELS["unknown"]
            )
    return None
