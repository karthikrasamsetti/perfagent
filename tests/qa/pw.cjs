// Shared browser helper for the QA scripts: launches headless Chrome with playwright-core.
//
// Usage:
//   const { launch, BASE, OUT, need } = require('../pw.cjs');
//   const { page, close, consoleErrors } = await launch('area-a', { width: 1440, colorScheme: 'dark' });
//
// Settings (environment variables):
//   QA_BASE          PerfAgent under test.          Default http://127.0.0.1:8091 (the scratch server, never 8080)
//   QA_CHROME        Chrome executable.             Default the macOS Google Chrome path
//   QA_OUT           Screenshots, profiles, output. Default /tmp/perfagent-qa/out (outside the repo)
//   QA_NODE_MODULES  node_modules folder that holds playwright-core (installed outside the repo).
//                    Without it, normal Node resolution is used.
//   QA_HEADLESS=0    Show the browser window.
//
// Scripts that need ids from your run read them with need('QA_PROJECT') and similar; see tests/qa/README.md.
const path = require('path');
const fs = require('fs');

function loadPlaywright() {
  const dir = process.env.QA_NODE_MODULES;
  if (dir) {
    const direct = path.join(dir, 'playwright-core');
    if (fs.existsSync(direct)) return require(direct);
    return require(require.resolve('playwright-core', { paths: [dir] }));
  }
  return require('playwright-core');
}

const BASE = (process.env.QA_BASE || 'http://127.0.0.1:8091').replace(/\/$/, '');
const CHROME = process.env.QA_CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const OUT = process.env.QA_OUT || '/tmp/perfagent-qa/out';
fs.mkdirSync(OUT, { recursive: true });

// Refuse the owner's own servers: QA never runs against the dev frontend or the main API.
const port = new URL(BASE).port;
if (port === '5173' || port === '8080') {
  throw new Error(`QA_BASE points at port ${port}, which belongs to the owner's servers. Use the scratch server (8091).`);
}

function need(name) {
  const value = process.env[name];
  if (!value) throw new Error(`Set ${name} first (see tests/qa/README.md).`);
  return value;
}

async function launch(name, { width = 1440, height = 900, colorScheme = 'light' } = {}) {
  const { chromium } = loadPlaywright();
  const profiles = path.join(OUT, 'profiles');
  fs.mkdirSync(profiles, { recursive: true });
  const profile = fs.mkdtempSync(path.join(profiles, 'profile-' + name + '-'));
  const context = await chromium.launchPersistentContext(profile, {
    executablePath: CHROME, headless: process.env.QA_HEADLESS !== '0', viewport: { width, height }, colorScheme,
  });
  const page = context.pages()[0] || await context.newPage();
  const consoleErrors = [];
  page.on('console', m => { if (m.type() === 'error') consoleErrors.push(m.text()) });
  page.on('pageerror', e => consoleErrors.push('pageerror: ' + e.message));
  async function close() { await context.close(); fs.rmSync(profile, { recursive: true, force: true }) }
  return { context, page, consoleErrors, close, BASE, OUT };
}

module.exports = { launch, need, BASE, CHROME, OUT };
