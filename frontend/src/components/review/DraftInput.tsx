import { useState, type InputHTMLAttributes } from 'react'

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, 'value' | 'defaultValue' | 'onChange'> & {
  value: string,
  /** Called with the typed text; the plan may store a converted value (a number, JSON). */
  onCommit: (text: string) => void,
}

/** An input that keeps what the user is typing (e.g. “1.” or a half-written list) while the
    plan stores the parsed value, and still follows changes made elsewhere (AI, raw JSON). */
export function DraftInput({ value, onCommit, ...props }: Props) {
  const [text, setText] = useState(value)
  const [shown, setShown] = useState(value)
  // A new value from elsewhere replaces the typed text (React's "adjust state on prop change").
  if (shown !== value) {
    setShown(value)
    if (text !== value) setText(value)
  }
  return <input {...props} value={text} onChange={event => { setText(event.target.value); onCommit(event.target.value) }} />
}
