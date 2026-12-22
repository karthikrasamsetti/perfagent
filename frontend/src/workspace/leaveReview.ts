/* Leaving Review through an in-app link (QA B-11): pure check, unit tested. */
export type LinkClick = { href: string, target: string, button: number, modified: boolean }

/** True when a plain click on this link opens another page of the app in this tab. */
export function leavesThisPage(click: LinkClick, here: { origin: string, pathname: string }): boolean {
  if (click.button !== 0 || click.modified || (click.target && click.target !== '_self')) return false
  let url: URL
  try { url = new URL(click.href) } catch { return false }
  return url.origin === here.origin && url.pathname !== here.pathname
}
