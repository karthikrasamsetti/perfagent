/* Monitoring dashboard links are saved in the browser and shown as plain links, so they must
   carry no credentials: no user:password@ part and no access token in the query or fragment. */

// Parameter names that hold a credential. A name counts when any of its words is one of these
// ("auth_token", "apiKey", "X-Amz-Signature"), or when it is one of the bare names below.
const SECRET_WORDS = new Set([
  'token', 'auth', 'authorization', 'apikey', 'secret', 'password', 'passwd', 'pwd', 'signature',
  'sig', 'session', 'sessionid', 'jwt', 'credential', 'credentials', 'bearer', 'otp',
])
const SECRET_PAIRS = [['api', 'key'], ['access', 'key'], ['private', 'key'], ['client', 'secret']]
const SECRET_NAMES = new Set(['key', 'code'])

function words(name: string): string[] {
  return name.split(/[_\-.\s]+|(?<=[a-z0-9])(?=[A-Z])/).filter(Boolean).map(word => word.toLowerCase())
}

export function isSecretParameter(name: string): boolean {
  const parts = words(name)
  if (SECRET_NAMES.has(name.toLowerCase())) return true
  if (parts.some(word => SECRET_WORDS.has(word))) return true
  return parts.some((word, index) => SECRET_PAIRS.some(([a, b]) => word === a && parts[index + 1] === b))
}

/** The names of credential-looking parameters in the query string and fragment. */
export function secretParameters(url: URL): string[] {
  const hash = url.hash.replace(/^#\/?/, '')
  const fragment = hash.includes('=') ? new URLSearchParams(hash.includes('?') ? hash.split('?')[1] : hash) : null
  const names = [...url.searchParams.keys(), ...(fragment ? [...fragment.keys()] : [])]
  return [...new Set(names.filter(isSecretParameter))]
}

export type MonitoringCheck = { url: URL } | { error: string }

export function checkMonitoringUrl(value: string): MonitoringCheck {
  let url: URL
  try {
    url = new URL(value)
  } catch {
    return { error: 'Enter a full HTTP or HTTPS URL without embedded credentials.' }
  }
  if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password) {
    return { error: 'Enter a full HTTP or HTTPS URL without embedded credentials.' }
  }
  const secrets = secretParameters(url)
  if (secrets.length) {
    return {
      error: 'Remove the access token from the link (' + secrets.join(', ') + '). ' +
        'Links are saved in this browser as plain text; sign in to the dashboard instead.',
    }
  }
  return { url }
}
