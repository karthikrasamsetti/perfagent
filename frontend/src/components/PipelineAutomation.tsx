import { notify } from './Toasts'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { requestJson } from '../api/client'
import { MachineCount } from './MachineCount'
import { runnerProject } from '../workspace/controller'

type Azure = { organization?: string; project?: string; pipelines?: {id:number; name:string}[] }
type Publisher = {id:string; provider:string; plan_id:string; name:string; target:string; environment:string}

export function AzureConnection({projectId,onStatus}: {
  projectId:string
  onStatus?: (status: { state: 'Connected' | 'Not set up' | 'Needs attention'; account?: string }) => void
}) {
  const path = '/api/projects/'+projectId+'/azure-pipelines'
  const [connection, setConnection] = useState<Azure>({})
  const [unavailable, setUnavailable] = useState(false)
  useEffect(() => {
    onStatus?.(connection.organization
      ? { state: 'Connected', account: [connection.organization, connection.project].filter(Boolean).join(' / ') }
      : { state: unavailable ? 'Needs attention' : 'Not set up' })
  }, [connection, unavailable, onStatus])
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    requestJson<Azure>(path,{signal:controller.signal}).then(setConnection).catch(error => {
      if (!controller.signal.aborted) { setUnavailable(true); setMessage(error.message) }
    })
    return () => controller.abort()
  },[path])
  async function save(event:FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    setBusy(true)
    try {
      const result = await requestJson<Azure>(path,{method:'PUT',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({url:String(data.get('url')).trim(),token:data.get('token')})})
      form.reset(); setUnavailable(false); setConnection(result); setMessage('Connected. Choose a pipeline in Verify.')
      notify({ kind: 'success', text: 'Connected to Azure Pipelines' })
      window.dispatchEvent(new Event('perfagent:connection-updated'))
    } catch(error) { setMessage((error as Error).message) }
    finally { setBusy(false) }
  }
  async function disconnect() {
    setBusy(true)
    try { await requestJson(path,{method:'DELETE'}); setConnection({}); setUnavailable(false); setMessage('Disconnected.')
      window.dispatchEvent(new Event('perfagent:connection-updated'))
    } catch(error) { setMessage((error as Error).message) }
    finally { setBusy(false) }
  }
  return <section className="card"><h3>Azure Pipelines</h3>
    {connection.organization && <p><strong className="connected-repository">Connected · {connection.organization} / {connection.project}</strong></p>}
    <details key={connection.organization || 'new'} open={!connection.organization}><summary>{connection.organization ? 'Manage connection' : 'Connect an Azure DevOps project'}</summary>
      <form onSubmit={save} className="integration-github-form"><label>Project URL<input name="url" type="url" required placeholder="https://dev.azure.com/organization/project" /></label>
        <label>Access token<input name="token" type="password" required minLength={10} autoComplete="off" /></label>
        <p className="hint">Use Build read and execute access to list and queue pipelines. Add Code read access to recheck files in Azure Repos.</p>
        <div className="btnrow"><button disabled={busy} className="btn">Verify and save</button></div></form>
      {connection.organization && <button className="btn ghost" disabled={busy} onClick={() => void disconnect()}>Disconnect Azure</button>}
    </details>{connection.organization && !connection.pipelines?.length && <p className="note info">Create a pipeline in Azure from the exported framework’s ci/azure-pipelines.yml, then verify the connection again to refresh the list.</p>}
    <p role="status">{message}</p></section>
}

type Discovery = {items:{name:string;default?:boolean;hosted?:boolean}[];hint?:string}

export function AzureRun({projectId,planId,scriptId}: {projectId:string;planId:string;scriptId?:string | null}) {
  const root='/api/projects/'+projectId
  const navigate = useNavigate()
  const [connection,setConnection] = useState<Azure>({})
  const [publishers,setPublishers] = useState<Publisher[]>([])
  const [message,setMessage] = useState('')
  const [busy,setBusy] = useState(false)
  const [pipeline,setPipeline] = useState('')
  const [checking,setChecking] = useState(false)
  const form = useRef<HTMLFormElement>(null)
  const checkRequest = useRef<AbortController | null>(null)
  useEffect(() => () => checkRequest.current?.abort(), [])
  const [branches,setBranches] = useState<Discovery>({items:[]})
  const [pools,setPools] = useState<Discovery>({items:[]})
  useEffect(()=>{
    const controller=new AbortController()
    const options={signal:controller.signal}
    Promise.all([requestJson<Azure>(root+'/azure-pipelines',options),requestJson<{publishers:Publisher[]}>(root+'/ci-publishers',options)])
      .then(([azure,result])=>{setConnection(azure);setPublishers(result.publishers.filter(p=>p.plan_id===planId && p.provider==='azure'))})
      .catch(error=>{if(!controller.signal.aborted)setMessage(error.message)})
    requestJson<Discovery>(root+'/azure-pipelines/pools',options).then(setPools)
      .catch(()=>{if(!controller.signal.aborted)setPools({items:[],hint:'Agent pools could not be listed. Type the pool name.'})})
    return ()=>controller.abort()
  },[root,planId])
  useEffect(()=>{
    if(!pipeline){setBranches({items:[]});return}
    const controller=new AbortController()
    requestJson<Discovery>(root+'/azure-pipelines/branches?pipeline='+encodeURIComponent(pipeline),{signal:controller.signal}).then(setBranches)
      .catch(()=>{if(!controller.signal.aborted)setBranches({items:[],hint:'Branches could not be listed. Type the branch name.'})})
    return ()=>controller.abort()
  },[root,pipeline])
  const defaultBranch=branches.items.find(item=>item.default)?.name||branches.items[0]?.name
  async function recheck() {
    if (checking || busy || !form.current?.reportValidity()) return
    const fields = new FormData(form.current)
    const controller = new AbortController()
    checkRequest.current = controller
    setChecking(true)
    setMessage('Checking files…')
    try {
      const result = await requestJson<{ matches: boolean; detail: string }>(root+'/azure-pipelines/'+planId+'/recheck', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, signal: controller.signal,
        body: JSON.stringify({
          pipeline: Number(fields.get('pipeline')), ref: fields.get('ref'), test: fields.get('test'),
          publisher: fields.get('publisher'), script_id: scriptId,
        }),
      })
      if (controller.signal.aborted) return
      setMessage(result.detail)
      notify({ kind: result.matches ? 'success' : 'error', text: result.detail })
    } catch (error) {
      if (controller.signal.aborted) return
      const text = (error as Error).message
      setMessage(text)
      notify({ kind: 'error', text })
    } finally {
      if (!controller.signal.aborted) setChecking(false)
    }
  }
  async function launch(event:FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (checking || busy) return
    setBusy(true)
    const values=Object.fromEntries(new FormData(event.currentTarget))
    try {
      const result=await requestJson<{tracking_id:string}>(root+'/azure-pipelines/'+planId+'/dispatch',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...values,pipeline:Number(values.pipeline),parts:Number(values.parts||1)})})
      const path = '/projects/'+projectId+'/external-runs/'+result.tracking_id
      notify({ kind: 'success', text: 'Run started' })   // the run page opens next
      void navigate(path)
    } catch(error){setMessage((error as Error).message)} finally{setBusy(false)}
  }
  return <form className="integration-github-form" onSubmit={launch} ref={form}><h3>{connection.organization} / {connection.project}</h3>
    <label>Pipeline<select name="pipeline" required value={pipeline} onChange={event=>setPipeline(event.target.value)}><option value="">Select a pipeline</option>{connection.pipelines?.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
    <div className="grid2">
      <label>Branch<input key={defaultBranch||'branch'} name="ref" required list="azureBranches" defaultValue={defaultBranch||'main'} autoComplete="off"/>
        <datalist id="azureBranches">{branches.items.map(item=><option key={item.name} value={item.name}/>)}</datalist>
        {branches.hint && <small>{branches.hint}</small>}</label>
      <label>Agent pool<input key={pools.items[0]?.name||'pool'} name="pool" required list="azurePools" defaultValue={pools.items[0]?.name||'Azure Pipelines'} autoComplete="off"/>
        <datalist id="azurePools">{pools.items.map(item=><option key={item.name} value={item.name}>{item.hosted?'Microsoft-hosted':'Self-hosted'}</option>)}</datalist>
        {pools.hint && <small>{pools.hint}</small>}</label>
    </div>
    <label>Committed test folder<input name="test" required /></label>
    <MachineCount id="azureParts" name="parts" regions={(runnerProject() as { load_regions?: { name: string; machines: number }[] } | null)?.load_regions} />
    <label>Result publisher<select required name="publisher" defaultValue=""><option value="">Select publisher</option>{publishers.map(p=><option key={p.id} value={p.id}>{p.name} · {p.environment} · {p.target}</option>)}</select></label>
    {!publishers.length && <Link to={'/projects/'+projectId+'/integrations?setup=azure'}>Set up an Azure result publisher for this test</Link>}
    <p className="hint">Use the PerfAgent Azure pipeline template and configure its publisher URL and token in Azure.</p>
    <div className="btnrow">
      <button type="button" className="btn ghost sm" disabled={busy || checking || !publishers.length} onClick={() => void recheck()}>Recheck files</button>
      <button className="btn" disabled={busy || checking || !publishers.length}>Start on Azure Pipelines</button>
    </div>
    <p role="status">{message}</p></form>
}

type Schedule = {interval_hours:number;next_at:number|null;last_status:string}
export function RegressionSchedule({projectId,planId,commit,scriptId}: {projectId:string;planId:string;commit?:string;scriptId?:string|null}) {
  const path='/api/projects/'+projectId+'/schedules/'+planId
  const [schedule,setSchedule]=useState<Schedule|null>(null)
  const [message,setMessage]=useState('')
  const [busy,setBusy]=useState(false)
  useEffect(()=>{
    const controller=new AbortController()
    requestJson<{schedule:Schedule|null}>(path,{signal:controller.signal}).then(r=>setSchedule(r.schedule)).catch(e=>{if(!controller.signal.aborted)setMessage(e.message)})
    return ()=>controller.abort()
  },[path])
  async function change(hours?:number) {
    setBusy(true)
    try {
      const result=await requestJson<{schedule?:Schedule}>(path,hours?{method:'PUT',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({interval_hours:hours,script_id:scriptId,commit})}:{method:'DELETE'})
      setSchedule(result.schedule || null);setMessage(hours?'Schedule saved.':'Schedule disabled.')
    }catch(error){setMessage((error as Error).message)}finally{setBusy(false)}
  }
  return <details className="integration-simulation"><summary>Scheduled regression tests</summary>
    <p>Runs this committed workload while the PerfAgent backend is online. Budget breaches appear in Activity.</p>
    {schedule && <p>{schedule.last_status} · {schedule.next_at ? 'Next run '+new Date(schedule.next_at*1000).toLocaleString() : 'Paused'}</p>}
    <form key={schedule?.interval_hours ?? 'new'} onSubmit={event=>{event.preventDefault();void change(Number(new FormData(event.currentTarget).get('hours')))}}><label>Repeat every (hours)<input type="number" name="hours" defaultValue={schedule?.interval_hours||24} required min="1" max="168"/></label>
      <button className="btn ghost" disabled={busy || !commit || !scriptId}>Save schedule</button>
      {schedule && <button className="btn ghost" type="button" disabled={busy} onClick={()=>void change()}>Disable schedule</button>}</form>
    <p role="status">{message}</p></details>
}
