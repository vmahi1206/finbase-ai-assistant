import { useState } from 'react'
import { Check, CircleAlert, Copy, FileSearch, MessageSquareText } from 'lucide-react'
import CitationCard from './CitationCard'
import TechnicalDetails from './TechnicalDetails'

const labels = {
  answered: 'Answered from policy',
  partially_answered: 'Partially answered',
  needs_clarification: 'Clarification needed',
  insufficient_evidence: 'Not available in current policy sources',
  out_of_scope: 'Outside supported topics',
  conflicting_evidence: 'Conflicting policy information',
  error: 'Unable to answer',
}

function inlineText(text, citations, keyPrefix) {
  const parts = text.split(/(\*\*[^*]+\*\*|\[S\d+\])/g)
  return parts.map((part, index) => {
    const key = `${keyPrefix}-${index}`
    if (part.startsWith('**') && part.endsWith('**')) return <strong key={key}>{part.slice(2, -2)}</strong>
    if (/^\[S\d+\]$/.test(part)) {
      const exists = citations.some((citation) => citation.source_id === part.slice(1, -1))
      return exists ? <a className="inline-citation" href={`#source-${part.slice(1, -1)}`} key={key}>{part}</a> : <span key={key}>{part}</span>
    }
    return part
  })
}

function SafeAnswer({ text, citations }) {
  return <div className="answer-copy">{String(text).split('\n').map((line, index) => {
    const key = `line-${index}`
    if (!line.trim()) return <div className="answer-spacer" key={key} />
    const bullet = line.match(/^\s*[*•-]\s+(.*)$/)
    if (bullet) return <div className="answer-list-item" key={key}><span className="answer-bullet">•</span><span>{inlineText(bullet[1], citations, key)}</span></div>
    return <p key={key}>{inlineText(line, citations, key)}</p>
  })}</div>
}

export default function MessageBubble({ message }) {
  const [copied, setCopied] = useState(false)
  const isAssistant = message.role === 'assistant'
  async function copyAnswer() {
    try {
      await navigator.clipboard.writeText(message.content)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1600)
    } catch { /* Clipboard can be unavailable in insecure browser contexts. */ }
  }
  return <article className={`message-row ${isAssistant ? 'assistant-row' : 'user-row'}`}>
    <div className={`message-avatar ${isAssistant ? 'assistant-avatar' : 'user-avatar'}`}>{isAssistant ? <MessageSquareText size={17} /> : 'You'}</div>
    <div className="message-main">
      <div className="message-label">{isAssistant ? 'FinBase Assistant' : 'You'}{isAssistant && message.status && <span className={`answer-status status-${message.status}`}><span />{labels[message.status] || message.status}</span>}</div>
      <div className={`message-card ${isAssistant ? 'assistant-card' : 'user-card'}`}>
        {isAssistant ? <SafeAnswer text={message.content} citations={message.citations || []} /> : <p className="user-question">{message.content}</p>}
        {isAssistant && message.clarificationQuestion && message.clarificationQuestion !== message.content && <div className="clarification"><MessageSquareText size={15} />{message.clarificationQuestion}</div>}
        {isAssistant && message.limitations?.length > 0 && <div className="limitations"><CircleAlert size={15} /><div>{message.limitations.map((item, index) => <p key={`${index}-${item}`}>{item}</p>)}</div></div>}
        {isAssistant && message.citations?.length > 0 && <div className="citations"><div className="citation-heading"><FileSearch size={15} /> Sources from policy documents</div>{message.citations.map((citation, index) => <div id={`source-${citation.source_id}`} key={`${citation.source_id}-${index}`}><CitationCard citation={citation} /></div>)}</div>}
        {isAssistant && <div className="message-actions"><button className="copy-button" onClick={copyAnswer} aria-label="Copy answer">{copied ? <Check size={14} /> : <Copy size={14} />}{copied ? 'Copied' : 'Copy answer'}</button><TechnicalDetails message={message} /></div>}
      </div>
    </div>
  </article>
}
