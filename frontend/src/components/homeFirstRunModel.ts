export type FirstRunProject = { project_id: string, name: string, is_sample?: boolean, tests?: number, last_run?: unknown }

/** Which first-run steps are done. Project, test and run count only the tester's own projects. */
export function firstRunSteps(projects: FirstRunProject[], hosted: boolean): { key: string, done: boolean }[] {
  const own = projects.filter(project => !project.is_sample)
  return [
    ...(hosted ? [] : [{ key: 'sample', done: projects.some(project => project.is_sample) || own.some(project => project.last_run) }]),
    { key: 'project', done: own.length > 0 },
    { key: 'test', done: own.some(project => (project.tests || 0) > 0) },
    { key: 'run', done: own.some(project => Boolean(project.last_run)) },
  ]
}
