import { AlertTriangle, RefreshCw, WifiOff } from 'lucide-react'

export default function ErrorMessage({ error, onRetry }) {
  if (!error) return null
  const retryable = error.kind !== 'session' && (error.status === 0 || error.status === 429 || error.status === 503)
  const Icon = error.kind === 'network' ? WifiOff : AlertTriangle
  return <div className="error-banner" role="alert"><Icon size={18} /><div><strong>{error.kind === 'session' ? 'Conversation ended' : 'Request could not be completed'}</strong><p>{error.message}</p></div>{retryable && <button onClick={onRetry}><RefreshCw size={14} /> Retry</button>}</div>
}
