import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { requestJson } from '../api/client'

type Azure = { organization?: string; project?: string; pipelines?: {id:number; name:string}[] }
type Publisher = {id:string; provider:string; plan_id:string; name:string; target:string; environment:string}

export function AzureConnection({projectId}: {projectId:string}) {
  const path = '/api/projects/'+projectId+'/azure-pipelines'
  const [connection, setConnection] = useState<Azure>({})
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    requestJson<Azure>(path,{signal:controller.signal}).then(setConnection).catch(error => {
      if (!controller.signal.aborted) setMessage(error.message)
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
      form.reset(); setConnection(result); setMessage('Connected. Choose a pipeline in Verify.')
      window.dispatchEvent(new Event('perfagent:connection-updated'))
    } catch(error) { setMessage((error as Error).message) }
    finally { setBusy(false) }
  }
  async function disconnect() {
    setBusy(true)
    try { await requestJson(path,{method:'DELETE'}); setConnection({}); setMessage('Disconnected.')
      window.dispatchEvent(new Event('perfagent:connection-updated'))
    } catch(error) { setMessage((error as Error).message) }
    finally { setBusy(false) }
  }
  return <section className="card"><h3>Azure Pipelines</h3>
    {connection.organization && <p><strong className="connected-repository">Connected · {connection.organization} / {connection.project}</strong></p>}
    <details key={connection.organization || 'new'} open={!connection.organization}><summary>{connection.organization ? 'Manage connection' : 'Connect an Azure DevOps project'}</summary>
      <form onSubmit={save} className="integration-github-form"><label>Project URL<input name="url" type="url" required placeholder="https://dev.azure.com/organization/project" /></label>
        <label>Access token<input name="token" type="password" required minLength={10} autoComplete="off" /></label>
        <small>Use Build read and execute access to list and queue pipelines.</small>
        <button disabled={busy} className="btn">Verify and save</button></form>
      {connection.organization && <button className="btn ghost" disabled={busy} onClick={() => void disconnect()}>Disconnect Azure</button>}
    </details>{connection.organization && !connection.pipelines?.length && <p className="note info">Create a pipeline in Azure from the exported framework’s ci/azure-pipelines.yml, then verify the connection again to refresh the list.</p>}
    <p role="status">{message}</p></section>
}

type Discovery = {items:{name:string;default?:boolean;hosted?:boolean}[];hint?:string}

export function AzureRun({projectId,planId}: {projectId:string;planId:string}) {
  const root='/api/projects/'+projectId
  const navigate = useNavigate()
  const [connection,setConnection] = useState<Azure>({})
  const [publishers,setPublishers] = useState<Publisher[]>([])
  const [message,setMessage] = useState('')
  const [busy,setBusy] = useState(false)
  const [pipeline,setPipeline] = useState('')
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
  async function launch(event:FormEvent<HTMLFormElement>) {
    event.preventDefault();setBusy(true)
    const values=Object.fromEntries(new FormData(event.currentTarget))
    try {
      const result=await requestJson<{tracking_id:string}>(root+'/azure-pipelines/'+planId+'/dispatch',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...values,pipeline:Number(values.pipeline)})})
      void navigate('/projects/'+projectId+'/external-runs/'+result.tracking_id)
    } catch(error){setMessage((error as Error).message)} finally{setBusy(false)}
  }
  return <form className="integration-github-form" onSubmit={launch}><h3>{connection.organization} / {connection.project}</h3>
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
    <label>Result publisher<select required name="publisher" defaultValue=""><option value="">Select publisher</option>{publishers.map(p=><option key={p.id} value={p.id}>{p.name} · {p.environment} · {p.target}</option>)}</select></label>
    {!publishers.length && <Link to={'/projects/'+projectId+'/integrations?setup=azure'}>Set up an Azure result publisher for this test</Link>}
    <p className="hint">Use the PerfAgent Azure pipeline template and configure its publisher URL and token in Azure.</p>
    <button className="btn" disabled={busy || !publishers.length}>Start on Azure Pipelines</button><p role="status">{message}</p></form>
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
