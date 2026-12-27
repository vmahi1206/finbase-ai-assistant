import { useState } from 'react'
import { ChevronDown, Wrench } from 'lucide-react'

export default function TechnicalDetails({ message }) {
  const [open, setOpen] = useState(false)
  const usage = message.tokenUsage
  return <div className="technical-details">
    <button onClick={() => setOpen((value) => !value)} aria-expanded={open}><Wrench size={14} /> Technical details <ChevronDown size={14} className={open ? 'chevron open' : 'chevron'} /></button>
    {open && <dl>
      {message.responseLatency != null && <><dt>Response latency</dt><dd>{Number(message.responseLatency).toFixed(2)} s</dd></>}
      {message.retrievalMode && <><dt>Retrieval mode</dt><dd>{message.retrievalMode}</dd></>}
      {message.activeCategory && <><dt>Active category</dt><dd>{message.activeCategory}</dd></>}
      {message.rewrittenQuestion && <><dt>Rewritten question</dt><dd>{message.rewrittenQuestion}</dd></>}
      {usage && <><dt>Token usage</dt><dd>{usage.total_tokens ?? '—'} total{usage.input_tokens != null ? ` · ${usage.input_tokens} in / ${usage.output_tokens ?? '—'} out` : ''}</dd></>}
    </dl>}
  </div>
}
