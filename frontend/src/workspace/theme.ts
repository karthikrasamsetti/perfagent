/* Workspace appearance: System (default), Light or Dark. The choice is kept in this browser and
   applied as data-theme on <html> while the workspace is open; public pages stay light. */
import { useEffect, useLayoutEffect, useState } from 'react'

export type ThemeChoice = 'system' | 'light' | 'dark'
const KEY = 'perfagent:theme'
const darkQuery = () => window.matchMedia?.('(prefers-color-scheme: dark)')

export function themeChoice(): ThemeChoice {
  try {
    const value = localStorage.getItem(KEY)
    return value === 'light' || value === 'dark' ? value : 'system'
  } catch { return 'system' }
}

export function resolvedTheme(choice = themeChoice()): 'light' | 'dark' {
  if (choice !== 'system') return choice
  return darkQuery()?.matches ? 'dark' : 'light'
}

export function applyTheme(choice = themeChoice()) {
  const theme = resolvedTheme(choice)
  const root = document.documentElement
  if (root.dataset.theme === theme) return
  root.dataset.theme = theme
  root.style.colorScheme = theme
  window.dispatchEvent(new Event('perfagent:theme'))
}

export function setThemeChoice(choice: ThemeChoice) {
  try {
    if (choice === 'system') localStorage.removeItem(KEY)
    else localStorage.setItem(KEY, choice)
  } catch { /* storage unavailable: the choice lasts for this page only */ }
  applyTheme(choice)
  window.dispatchEvent(new Event('perfagent:theme-choice'))
}

/** Applies the theme while the workspace is mounted and follows the system setting. */
export function useWorkspaceTheme() {
  useLayoutEffect(() => {
    applyTheme()
    const query = darkQuery()
    const follow = () => { if (themeChoice() === 'system') applyTheme('system') }
    query?.addEventListener('change', follow)
    return () => {
      query?.removeEventListener('change', follow)
      delete document.documentElement.dataset.theme
      document.documentElement.style.colorScheme = ''
    }
  }, [])
}

/** The current choice and resolved theme, updated when either changes. */
export function useThemeChoice() {
  const [state, setState] = useState(() => ({ choice: themeChoice(), theme: resolvedTheme() }))
  useEffect(() => {
    const update = () => setState({ choice: themeChoice(), theme: (document.documentElement.dataset.theme as 'light' | 'dark') || resolvedTheme() })
    window.addEventListener('perfagent:theme', update)
    window.addEventListener('perfagent:theme-choice', update)
    return () => {
      window.removeEventListener('perfagent:theme', update)
      window.removeEventListener('perfagent:theme-choice', update)
    }
  }, [])
  return state
}

/** Reads a colour token for canvas drawing, so charts follow the theme. */
export function themeColor(name: string, fallback: string): string {
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim()
  return value || fallback
}
