import { chooseOrganization } from '../../workspace/organizationScope'
import { useMe } from './useMe'

/** Shown only to people who belong to more than one organization. Switching reloads the
    workspace so no screen keeps data from the previous organization. */
export function OrganizationSwitcher() {
  const me = useMe()
  if (!me || me.mode !== 'managed' || me.organizations.length < 2) return null
  return (
    <div className="sb-context sb-organization">
      <label className="sb-context-label" htmlFor="organizationPicker">Organization</label>
      <select id="organizationPicker" value={me.organization?.id ?? ''} onChange={event => {
        chooseOrganization(event.currentTarget.value)
        window.location.assign('/workspace')
      }}>
        {me.organizations.map(org => <option key={org.id} value={org.id}>{org.name}</option>)}
      </select>
    </div>
  )
}
