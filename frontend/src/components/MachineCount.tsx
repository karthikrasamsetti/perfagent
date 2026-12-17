/** How many CI machines share the load. Each runs an even share; the pipeline merges them into one report. */
export function MachineCount({ id, value, onChange, disabled, note, name }: {
  id: string; value?: number; onChange?: (value: number) => void; disabled?: boolean; note?: string; name?: string
}) {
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
