import { useState } from 'react'
import { BookOpen, ChevronDown, FileText } from 'lucide-react'

export default function CitationCard({ citation }) {
  const [open, setOpen] = useState(false)
  return <div className="citation-card">
    <button className="citation-toggle" onClick={() => setOpen((value) => !value)} aria-expanded={open}>
      <span className="citation-id">{citation.source_id}</span><span className="citation-title">{citation.document_title || citation.source_filename || 'Policy source'}</span>
      <ChevronDown className={open ? 'chevron open' : 'chevron'} size={16} />
    </button>
    {open && <div className="citation-body">
      {citation.source_filename && <div className="citation-meta"><FileText size={14} />{citation.source_filename}</div>}
      {citation.section && <div className="citation-meta"><BookOpen size={14} />{citation.section}</div>}
      <div className="citation-meta citation-page">{citation.page_verified === true && citation.page_number != null ? `Verified page ${citation.page_number}` : 'Page not verified'}</div>
      {citation.supporting_excerpt && <blockquote>{citation.supporting_excerpt}</blockquote>}
    </div>}
  </div>
}
