import { useCallback, useEffect, useState } from 'react'
import Sidebar, { getCategoryMeta } from './components/Sidebar'
import Header from './components/Header'
import WelcomeScreen from './components/WelcomeScreen'
import ChatWindow from './components/ChatWindow'
import { useChat } from './hooks/useChat'
import { api } from './services/api'

const fallbackCategories = [
  'Fixed Deposits & Wealth Products',
  'Payments, UPI & Refund Settlement',
  'Credit Cards',
  'Savings Accounts & Banking Operations',
  'Personal Loans',
  'KYC, Compliance & Security',
]

export default function App() {
  const chat = useChat()
  const [categories, setCategories] = useState(fallbackCategories)
  const [selectedCategory, setSelectedCategory] = useState(null)
  const [connected, setConnected] = useState(false)
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => window.matchMedia('(max-width: 650px)').matches)
  const isEmpty = chat.messages.length === 0

  const checkHealth = useCallback(async (signal) => {
    try {
      const result = await api.health({ signal, timeoutMs: 6000 })
      setConnected(Boolean(result.ready))
      return Boolean(result.ready)
    } catch {
      setConnected(false)
      return false
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    checkHealth(controller.signal)
    api.categories({ signal: controller.signal, timeoutMs: 6000 })
      .then((result) => {
        if (Array.isArray(result.categories) && result.categories.length) setCategories(result.categories)
      })
      .catch(() => {})
    const interval = window.setInterval(() => checkHealth(), 30000)
    return () => { controller.abort(); window.clearInterval(interval) }
  }, [checkHealth])

  const send = useCallback(async (question) => {
    setSelectedCategory(null)
    return chat.send(question)
  }, [chat.send])

  return <div className={`app-shell ${sidebarCollapsed ? 'nav-collapsed' : ''}`}>
    <Sidebar categories={categories} selectedCategory={selectedCategory} onSelectCategory={(category) => setSelectedCategory((current) => current === category ? null : category)} onNewConversation={() => { chat.newConversation(); setSelectedCategory(null) }} onClear={() => chat.newConversation()} connected={connected} collapsed={sidebarCollapsed} onToggle={() => setSidebarCollapsed((value) => !value)} hasMessages={!isEmpty} />
    <main className="main-panel">
      <Header onMenu={() => setSidebarCollapsed((value) => !value)} connected={connected} />
      {isEmpty ? <div className="welcome-scroll"><WelcomeScreen categories={categories} selectedCategory={selectedCategory} onSelectCategory={setSelectedCategory} onAsk={send} /></div> : <>
        {selectedCategory && <div className="chat-suggestions"><span>Suggested for {getCategoryMeta(selectedCategory).label}</span>{getCategoryMeta(selectedCategory).questions.map((question) => <button key={question} onClick={() => send(question)}>{question}</button>)}</div>}
        <ChatWindow messages={chat.messages} pending={chat.pending} error={chat.error} onSend={send} onRetry={chat.retry} onClearError={() => chat.setError(null)} />
      </>}
    </main>
  </div>
}
