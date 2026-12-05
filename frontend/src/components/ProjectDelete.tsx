import { useEffect, useState } from 'react'
import { requestJson } from '../api/client'
import { loadProjects, showView } from '../workspace/controller'
import { deleteProjectQuestion } from '../workspace/wording'

type Listed = { project_id: string; name: string; tests?: number }

/* Project settings: delete the project after confirming its name and how many tests go with it. */
export function ProjectDelete({ projectId }: { projectId: string }) {
  const [project, setProject] = useState<Listed | null>(null)
  const [status, setStatus] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    requestJson<{ projects: Listed[] }>('/api/projects', { signal: controller.signal })
      .then(data => setProject(data.projects.find(item => item.project_id === projectId) || null))
      .catch(() => { if (!controller.signal.aborted) setStatus('Project details could not be loaded.') })
    return () => controller.abort()
  }, [projectId])

  async function remove() {
    if (!project || busy) return
    if (!window.confirm(deleteProjectQuestion(project.name, project.tests ?? 0))) return
    setBusy(true)
    setStatus('Deleting ' + project.name + '…')
    try {
      await requestJson('/api/projects/' + encodeURIComponent(projectId), { method: 'DELETE' })
      await loadProjects()
      showView('projects')
      const notice = document.getElementById('appNotice'), text = document.getElementById('appNoticeText')
      if (notice && text) {
        text.textContent = 'Deleted ' + project.name + '.'
        notice.className = 'note ok'
        notice.style.display = 'flex'
        window.setTimeout(() => {
          if (notice.classList.contains('ok')) { notice.style.display = 'none'; notice.className = 'note err' }
        }, 5000)
      }
    } catch (error) {
      setStatus((error as Error).message)
      setBusy(false)
    }
  }

  return (
    <section className="card project-danger" aria-labelledby="projectDeleteTitle">
      <h3 id="projectDeleteTitle">Delete project</h3>
      <p className="hint">Removes the project with its tests, scripts, runs and reports. The activity log keeps a record.</p>
      <button className="btn danger sm" type="button" id="projectDeleteBtn" disabled={!project || busy} onClick={() => void remove()}>
        {project ? 'Delete ' + project.name : 'Delete project'}
      </button>
      <p role="status" id="projectDeleteStatus">{status}</p>
    </section>
  )
}
