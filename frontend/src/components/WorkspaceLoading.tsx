/** The "Opening workspace…" placeholder, shown while the workspace code downloads and while it starts. */
export function WorkspaceLoading() {
  return <div className="spa-loading" role="status">
    <span>Opening workspace…</span>
    <div className="workspace-loading-preview" aria-hidden="true">
      <span className="ui-skeleton skeleton-heading" />
      <div><span className="ui-skeleton" /><span className="ui-skeleton" /><span className="ui-skeleton" /></div>
      <span className="ui-skeleton skeleton-panel" />
    </div>
  </div>
}
