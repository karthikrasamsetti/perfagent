const paths = {
  bell: 'M18 8a6 6 0 0 0-12 0v5l-2 4h16l-2-4z M10 20a2 2 0 0 0 4 0',
  more: 'M3 12h3m4 0h3m4 0h3',
  settings: 'M3 7h6m4 0h8M3 17h10m4 0h4 M9 4v6m8 4v6',
  home: 'M3 10l9-7 9 7v10H4V10 M9 20v-7h6v7',
  projects: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  add: 'M12 5v14M5 12h14',
  workspace: 'M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
  dashboard: 'M3 3v16a2 2 0 0 0 2 2h16 M7 14l4-4 4 2 5-6',
  pulse: 'M2 12h5l3-8 4 16 3-8h5',
  runs: 'M4 5l7 4.5L4 14z M14 7h7 M14 12h7 M4 19h17',
  activity: 'M5 5h14M5 12h14M5 19h14',
  upload: 'M12 16V4M7 9l5-5 5 5M4 16v4h16v-4',
  git: 'M6 7v10m12-9a7 7 0 0 1-7 7H6 M6 3a2 2 0 1 0 0 4 2 2 0 0 0 0-4 M6 17a2 2 0 1 0 0 4 2 2 0 0 0 0-4 M18 4a2 2 0 1 0 0 4 2 2 0 0 0 0-4',
  shield: 'M12 22s7-3 7-9V6l-7-3-7 3v7c0 6 7 9 7 9z M9 12l2 2 4-4',
  collapse: 'M14 6l-6 6 6 6',
  chevronDown: 'M6 9l6 6 6-6',
  sun: 'M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8z M12 2v2 M12 20v2 M4.9 4.9l1.4 1.4 M17.7 17.7l1.4 1.4 M2 12h2 M20 12h2 M4.9 19.1l1.4-1.4 M17.7 6.3l1.4-1.4',
  moon: 'M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z',
  help: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z M9.6 9.2a2.5 2.5 0 1 1 3.4 2.3c-.6.3-1 .8-1 1.5v.6 M12 16.6v.4',
  chevronUp: 'M6 15l6-6 6 6',
  close: 'M6 6l12 12M18 6 6 18',
  refresh: 'M20 7v5h-5m5-1a8 8 0 1 0-2 7',
  download: 'M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4',
  search: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14z M20 20l-4-4',
} as const

export function Icon({ name }: { name: keyof typeof paths }) {
  return <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor"
    strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={paths[name]} />
  </svg>
}
