import { useEffect, useRef } from 'react'
import { LockKeyhole } from 'lucide-react'
import MessageBubble from './MessageBubble'
import LoadingIndicator from './LoadingIndicator'
import ErrorMessage from './ErrorMessage'
import ChatInput from './ChatInput'

export default function ChatWindow({ messages, pending, error, onSend, onRetry, onClearError }) {
  const scrollArea = useRef(null)
  useEffect(() => {
    if (scrollArea.current) scrollArea.current.scrollTo({ top: scrollArea.current.scrollHeight, behavior: 'smooth' })
  }, [messages, pending, error])
  return <div className="chat-layout">
    <div className="message-scroll" ref={scrollArea} aria-live="polite">
      <div className="message-list">
        {messages.map((message) => <MessageBubble key={message.id} message={message} />)}
        {pending && <LoadingIndicator />}
        {error && <ErrorMessage error={error} onRetry={() => { onClearError(); onRetry() }} />}
      </div>
    </div>
    <div className="composer-area"><ChatInput onSend={onSend} pending={pending} disabled={error?.kind === 'session'} /><div className="composer-privacy"><LockKeyhole size={13} /> Never share passwords, PINs, OTPs or sensitive account information. Review cited policy conditions and exceptions.</div></div>
  </div>
}
