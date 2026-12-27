import { useRef, useState } from 'react'
import { ArrowUp, LoaderCircle } from 'lucide-react'

export default function ChatInput({ onSend, pending, disabled }) {
  const [value, setValue] = useState('')
  const area = useRef(null)
  async function submit() {
    if (!value.trim() || pending || disabled) return
    const sent = await onSend(value)
    if (sent) {
      setValue('')
      if (area.current) area.current.style.height = 'auto'
    }
  }
  function onKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      submit()
    }
  }
  function onChange(event) {
    setValue(event.target.value)
    event.target.style.height = 'auto'
    event.target.style.height = `${Math.min(event.target.scrollHeight, 150)}px`
  }
  return <div className="input-wrap"><div className="input-box"><textarea ref={area} value={value} onChange={onChange} onKeyDown={onKeyDown} rows={1} maxLength={4000} aria-label="Ask a financial policy question" placeholder="Ask about a FinBase product or policy…" disabled={pending || disabled} /><button className="send-button" aria-label="Send question" onClick={submit} disabled={!value.trim() || pending || disabled}>{pending ? <LoaderCircle size={18} className="spin" /> : <ArrowUp size={19} />}</button></div><div className="input-hint"><span>Enter to send <span className="hint-dot">·</span> Shift + Enter for a new line</span><span>{value.length}/4000</span></div></div>
}
