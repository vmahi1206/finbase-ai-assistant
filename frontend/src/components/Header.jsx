import { Menu, ShieldCheck, Sparkles } from 'lucide-react'

export default function Header({ onMenu, connected }) {
  return <header className="topbar">
    <button className="mobile-menu" onClick={onMenu} aria-label="Toggle navigation"><Menu size={20} /></button>
    <div className="topbar-title"><span className="eyebrow">FINBASE CUSTOMER CARE</span><h1>AI Customer Support Assistant</h1></div>
    <div className="topbar-right"><span className={`status-pill ${connected ? 'connected' : ''}`}><span className="connection-dot" />{connected ? 'Service online' : 'Reconnecting'}</span><span className="secure-label"><ShieldCheck size={15} /> Secure support</span></div>
  </header>
}
