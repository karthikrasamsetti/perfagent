import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router'
import { requestJson } from '../api/client'
import { environmentPresets, loadSlaProfiles, storeEnvironmentPresets } from '../workspace/controller'
import { environmentProblem, passRulesProblem } from '../workspace/wording'
import { outcomeText, ruleLabel, usageSummary, type Rule, type Usage } from './ruleLibraryModel'

type Environment = Record<string, { target: string }>
type Test = { plan_id: string; test_name?: string; goal?: string }
type Threshold = Rule
type PassRules = { id: string; name: string; thresholds: Threshold[] }
type Workload = { workload_id: string; name: string; thresholds: Threshold[] }

export function ProjectPresets({ projectId }: { projectId: string }) {
  const [environments, setEnvironments] = useState<Environment>(environmentPresets)
  const [environmentName, setEnvironmentName] = useState('')
  const [target, setTarget] = useState('')
  const [environmentStatus, setEnvironmentStatus] = useState('')
  const [rules, setRules] = useState<PassRules[]>([])
  const [rulesStatus, setRulesStatus] = useState('Loading pass-rule sets…')
  const [saving, setSaving] = useState(false)
  const [usage, setUsage] = useState<Record<string, Usage>>({})
  const [tests, setTests] = useState<Test[]>([])
  const [testId, setTestId] = useState('')
  const [workloads, setWorkloads] = useState<Workload[]>([])
  const [testStatus, setTestStatus] = useState('Loading project tests…')
  const [workloadStatus, setWorkloadStatus] = useState('')
  const projectPath = '/projects/' + encodeURIComponent(projectId)

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    requestJson<{ profiles: PassRules[] }>('/api/sla', { signal }).then(data => {
      setRules(data.profiles)
      setRulesStatus('')
    }).catch(() => { if (!signal.aborted) setRulesStatus('Pass-rule sets could not be loaded.') })
    requestJson<{ plans: Test[] }>('/api/plans?project_id=' + encodeURIComponent(projectId), { signal }).then(data => {
      setTests(data.plans)
      setTestStatus(data.plans.length ? '' : 'Create a test before saving workload profiles.')
    }).catch(() => { if (!signal.aborted) setTestStatus('Project tests could not be loaded.') })
    return () => controller.abort()
  }, [projectId])

  // Which tests use each set, and whether their latest full run meets it (SCR-3).
  const setIds = rules.map(rule => rule.id).join(',')
  useEffect(() => {
    if (!setIds) return
    const controller = new AbortController()
    requestJson<{ profiles: Usage[] }>('/api/sla/usage', { signal: controller.signal }).then(data => {
      if (!controller.signal.aborted) setUsage(Object.fromEntries(data.profiles.map(item => [item.id, item])))
    }).catch(() => { /* the list still works without usage */ })
    return () => controller.abort()
  }, [setIds])

  useEffect(() => {
    setWorkloads([])
    if (!testId) return
    const controller = new AbortController()
    const { signal } = controller
    setWorkloadStatus('Loading workload profiles…')
    requestJson<{ workloads: Workload[] }>('/api/plans/' + encodeURIComponent(testId) + '/workloads', { signal }).then(data => {
      if (signal.aborted) return
      const list = Array.isArray(data?.workloads) ? data.workloads : []
      setWorkloads(list)
      setWorkloadStatus(list.length ? '' : 'This test has no saved workloads.')
    }).catch(() => { if (!signal.aborted) setWorkloadStatus('Workload profiles could not be loaded.') })
    return () => controller.abort()
  }, [testId])

  function saveEnvironment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const name = environmentName.trim()
    const problem = environmentProblem(name, target)
    if (problem) {
      setEnvironmentStatus(problem)
      document.getElementById(name ? 'settingsPresetTarget' : 'settingsPresetEnvironment')?.focus()
      return
    }
    try {
      const existed = name in environmentPresets()
      const updated = { ...environmentPresets(), [name]: { target: target.trim() } }
      storeEnvironmentPresets(updated)
      setEnvironments(updated)
      setEnvironmentName('')
      setTarget('')
      setEnvironmentStatus(existed ? 'Environment ' + name + ' updated.' : 'Environment ' + name + ' saved.')
    } catch {
      setEnvironmentStatus('The environment could not be saved in this browser.')
    }
  }

  function deleteEnvironment(name: string) {
    if (!window.confirm('Delete the environment preset ' + name + '?')) return
    try {
      const updated = { ...environmentPresets() }
      delete updated[name]
      storeEnvironmentPresets(updated)
      setEnvironments(updated)
      if (environmentName.trim() === name) { setEnvironmentName(''); setTarget('') }
      setEnvironmentStatus('Environment ' + name + ' deleted.')
    } catch {
      setEnvironmentStatus('The environment could not be deleted in this browser.')
    }
  }

  async function deleteRules(rule: PassRules) {
    if (!window.confirm('Delete the pass-rule set ' + rule.name + '?')) return
    try {
      await requestJson('/api/sla/' + encodeURIComponent(rule.id), { method: 'DELETE' })
      setRules(previous => previous.filter(item => item.id !== rule.id))
      setRulesStatus('Pass-rule set ' + rule.name + ' deleted.')
      void loadSlaProfiles()
    } catch (error) {
      setRulesStatus((error as Error).message)
    }
  }

  async function saveRules(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (saving) return
    const form = event.currentTarget
    const data = new FormData(form)
    const name = String(data.get('name') || '').trim()
    const p95 = String(data.get('p95') || '').trim()
    const errors = String(data.get('errors') || '').trim()
    const problem = passRulesProblem(name, p95, errors)
    if (problem) {
      setRulesStatus(problem)
      return
    }
    const thresholds: Threshold[] = []
    if (p95) thresholds.push({ metric: 'p95_ms', op: '<=', value: Number(p95) })
    if (errors) thresholds.push({ metric: 'error_rate', op: '<', value: Number(errors) / 100 })
    setSaving(true)
    setRulesStatus('Saving pass-rule set…')
    try {
      const result = await requestJson<{ id: string; name: string }>('/api/sla', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, thresholds }),
      })
      setRules(previous => [{ ...result, thresholds }, ...previous])
      form.reset()
      setRulesStatus('Pass-rule set ' + name + ' saved.')
      void loadSlaProfiles()
    } catch (error) {
      setRulesStatus((error as Error).message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="card project-presets" aria-labelledby="projectPresetsTitle">
      <h2 id="projectPresetsTitle">Reusable settings</h2>
      <p className="hint">Saved once, applied from a test's Review plan.</p>
      <div className="project-preset-grid">
        <section className="preset-row" aria-labelledby="presetEnvironmentsTitle">
          <div className="preset-info">
            <h3 id="presetEnvironmentsTitle">Environment presets</h3>
            <p className="hint">Saved in this browser. Available in Review across local tests.</p>
            {Object.entries(environments).length ? <ul className="preset-list" aria-label="Saved environments">
              {Object.entries(environments).map(([name, entry]) => <li key={name}>
                <span><strong>{name}</strong><small>{entry.target}</small></span>
                <span className="preset-actions">
                  <button className="btn ghost sm" type="button" aria-label={'Edit ' + name} onClick={() => {
                    setEnvironmentName(name)
                    setTarget(entry.target)
                    setEnvironmentStatus('')
                    document.getElementById('settingsPresetEnvironment')?.focus()
                  }}>Edit</button>
                  <button className="btn ghost sm" type="button" aria-label={'Delete ' + name} onClick={() => deleteEnvironment(name)}>Delete</button>
                </span>
              </li>)}
            </ul> : <p className="preset-empty">No environment presets saved.</p>}
          </div>
          <form className="preset-form" onSubmit={saveEnvironment} noValidate>
            <label htmlFor="settingsPresetEnvironment">Environment name</label>
            <input id="settingsPresetEnvironment" maxLength={100} value={environmentName} onChange={event => setEnvironmentName(event.target.value)} />
            <label htmlFor="settingsPresetTarget">Target base URL</label>
            <input id="settingsPresetTarget" type="url" maxLength={2048} placeholder="https://staging.example.com" value={target} onChange={event => setTarget(event.target.value)} />
            <button className="btn ghost sm" type="submit">Save environment</button>
            <p role="status" className="preset-status">{environmentStatus}</p>
          </form>
        </section>
        <section className="preset-row" aria-labelledby="presetRulesTitle">
          <div className="preset-info">
            <h3 id="presetRulesTitle">Pass-rule sets</h3>
            <p className="hint">Reusable requirements, shared across projects. Add a set to a test in Review; each set shows the tests that use it and whether their latest full run meets it.</p>
            {rules.length ? <ul className="preset-list rule-library" aria-label="Saved pass-rule sets">{rules.map(rule => {
              const used = usage[rule.id]
              return <li key={rule.id}>
                <div className="rule-library-head">
                  <span><strong>{rule.name}</strong><small>{rule.thresholds.map(ruleLabel).join(', ')}</small></span>
                  <span className="preset-actions">
                    <button className="btn ghost sm" type="button" aria-label={'Delete ' + rule.name} onClick={() => void deleteRules(rule)}>Delete</button>
                  </span>
                </div>
                {used && <details className="rule-library-usage">
                  <summary className={used.missed ? 'has-missed' : ''}>{usageSummary(used)}</summary>
                  {!!used.tests.length && <ul>{used.tests.map(test => {
                    const testPath = '/projects/' + encodeURIComponent(test.project_id) + '/tests/' + encodeURIComponent(test.plan_id) + '?step=2'
                    return <li key={test.plan_id} className={'rule-outcome-' + (test.latest?.outcome || 'none')}>
                      <Link to={testPath}>{test.test_name}</Link>
                      <small>{test.project_name}{test.uses === 'some' ? ', has part of the set' : ''}</small>
                      {test.latest
                        ? <Link className="rule-library-outcome" to={'/projects/' + encodeURIComponent(test.project_id) + '/runs/' + encodeURIComponent(test.latest.run_id)}>{outcomeText(test)}</Link>
                        : <span className="rule-library-outcome">{outcomeText(test)}</span>}
                    </li>
                  })}</ul>}
                </details>}
              </li>
            })}</ul>
              : <p className="preset-empty">No pass-rule sets saved.</p>}
          </div>
          <form className="preset-form" onSubmit={saveRules} noValidate>
            <label htmlFor="settingsRuleName">Rule set name</label>
            <input id="settingsRuleName" name="name" maxLength={100} />
            <div className="grid2">
              <div><label htmlFor="settingsRuleP95">Maximum p95 (ms)</label>
              <input id="settingsRuleP95" name="p95" type="number" min="0.01" max="3600000" step="any" /></div>
              <div><label htmlFor="settingsRuleErrors">Error rate under (%)</label>
              <input id="settingsRuleErrors" name="errors" type="number" min="0.01" max="100" step="any" /></div>
            </div>
            <button className="btn ghost sm" type="submit" disabled={saving}>Save pass rules</button>
            <p role="status" className="preset-status">{rulesStatus}</p>
          </form>
        </section>
        <section className="preset-row" aria-labelledby="presetWorkloadsTitle">
          <div className="preset-info">
            <h3 id="presetWorkloadsTitle">Saved workloads</h3>
            <p className="hint">Workloads belong to a test. Save and apply them from its Review plan.</p>
            {testId && !!workloads.length && <ul className="preset-list" aria-label="Saved workloads">{workloads.map(workload => <li key={workload.workload_id}><span><strong>{workload.name}</strong></span></li>)}</ul>}
          </div>
          <div className="preset-form">
            <label htmlFor="settingsWorkloadTest">Test</label>
            <select id="settingsWorkloadTest" value={testId} onChange={event => setTestId(event.target.value)} disabled={!tests.length}>
              <option value="">Select a test</option>
              {tests.map(test => <option key={test.plan_id} value={test.plan_id}>{test.test_name || test.goal || 'Saved test'}</option>)}
            </select>
            <p role="status" className="preset-status">{testStatus || (testId ? workloadStatus : '')}</p>
            {testId && <Link className="btn ghost sm" to={projectPath + '/tests/' + encodeURIComponent(testId) + '?step=2'}>Open Review plan</Link>}
          </div>
        </section>
      </div>
    </section>
  )
}
