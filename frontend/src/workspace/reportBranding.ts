/* Client report branding (F4): the checks the server makes, so the form can say what is wrong
 * before saving. The server checks everything again; these only save a round trip. */

export type BrandingLogo = { type: string; width: number; height: number; data_url: string }
export type ReportBranding = {
  company_name: string
  prepared_by: string
  client_name: string
  footer: string
  accent: string
  logo: BrandingLogo | null
}
export type BrandingText = Omit<ReportBranding, 'logo'>

export const DEFAULT_ACCENT = '#1b2a4a'
export const MAX_LOGO_BYTES = 100_000
export const EMPTY_BRANDING: ReportBranding = {
  company_name: '', prepared_by: '', client_name: '', footer: '', accent: '', logo: null,
}

export function brandingPath(projectId: string) {
  return '/api/projects/' + encodeURIComponent(projectId) + '/report-branding'
}

function channel(value: number) {
  const c = value / 255
  return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
}

function luminance(hex: string) {
  const n = parseInt(hex.slice(1), 16)
  return 0.2126 * channel((n >> 16) & 255) + 0.7152 * channel((n >> 8) & 255) + 0.0722 * channel(n & 255)
}

/** WCAG contrast ratio of a #rrggbb colour against white. */
export function contrastRatio(hex: string, background = '#ffffff') {
  const [a, b] = [luminance(hex), luminance(background)].sort((x, y) => y - x)
  return (a + 0.05) / (b + 0.05)
}

/** Why the accent cannot be used, or '' when it can (empty means the default navy). */
export function accentProblem(value: string) {
  const accent = value.trim().toLowerCase()
  if (!accent) return ''
  if (!/^#[0-9a-f]{6}$/.test(accent)) return 'Use a colour like #1f4e9c.'
  const ratio = contrastRatio(accent)
  return ratio < 4.5
    ? `This colour is too light to read on white (${ratio.toFixed(1)}:1). Pick a darker one, at least 4.5:1.`
    : ''
}

/** Why a picked file cannot be the logo, or '' when it can be sent. */
export function logoProblem(file: { size: number; type: string }) {
  if (file.type && !['image/png', 'image/jpeg'].includes(file.type)) return 'Use a PNG or JPEG file.'
  if (file.size > MAX_LOGO_BYTES) return 'The logo is over 100 KB. Save a smaller PNG or JPEG.'
  return ''
}

export function brandingText(branding: ReportBranding): BrandingText {
  const { company_name, prepared_by, client_name, footer, accent } = branding
  return { company_name, prepared_by, client_name, footer, accent }
}
