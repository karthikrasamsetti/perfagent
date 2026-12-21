import { loadFromLine } from '../workspace/loadRegions'

type Region = { name: string; machines: number }

/** How many CI machines share the load. Each runs an even share; the pipeline merges them into one report.
 *  A project with load regions sets machines per region in Project settings, so this shows where the load comes from. */
export function MachineCount({ id, value, onChange, disabled, note, name, regions }: {
  id: string; value?: number; onChange?: (value: number) => void; disabled?: boolean; note?: string; name?: string
  regions?: Region[] | null
}) {
  if (regions?.length) {
    return (
      <div className="field machine-count" id={id}>
        <p><strong>Load from</strong> {loadFromLine(regions)}</p>
        {name && <input type="hidden" name={name} value={1} />}
        <small>Set in Project settings. Each region runs its share on its own runners; PerfAgent merges them into one report.</small>
      </div>
    )
  }
  return (
    <div className="field machine-count">
      <label htmlFor={id}>Machines</label>
      <input id={id} name={name} type="number" min={1} max={20} step={1} required disabled={disabled}
        {...(value === undefined ? { defaultValue: 1 } : { value })}
        onChange={event => onChange?.(Math.min(20, Math.max(1, Math.round(Number(event.target.value) || 1))))} />
      <small>{note || 'Each machine runs an even share of the users and requests. PerfAgent merges them into one report.'}</small>
    </div>
  )
}
