import { Landmark, Plus, MessageCircle, PanelLeftClose, PanelLeftOpen, ShieldCheck, Sparkles, WalletCards, CircleDollarSign, CreditCard, PiggyBank, UserRoundCheck } from 'lucide-react'

const categoryMeta = [
  { test: /fixed deposits|wealth/i, label: 'Fixed Deposits & Wealth', Icon: CircleDollarSign, questions: ['What is the minimum fixed deposit amount?', 'How does a fixed deposit renewal work?'] },
  { test: /payments|upi/i, label: 'Payments & UPI', Icon: WalletCards, questions: ['What happens when a UPI payment fails?', 'How long does a UPI refund take?'] },
  { test: /credit cards/i, label: 'Credit Cards', Icon: CreditCard, questions: ['What is the credit card dispute window?', 'How do I report a lost credit card?'] },
  { test: /savings accounts/i, label: 'Savings Accounts', Icon: PiggyBank, questions: ['What are the savings account requirements?', 'What is the minimum balance requirement?'] },
  { test: /personal loans/i, label: 'Personal Loans', Icon: Landmark, questions: ['What are the personal loan foreclosure charges?', 'What are the part-prepayment rules?'] },
  { test: /kyc|security/i, label: 'KYC & Security', Icon: UserRoundCheck, questions: ['What documents are required for KYC?', 'How can I update my KYC details?'] },
]

export function getCategoryMeta(name) {
  return categoryMeta.find((item) => item.test.test(name)) || { label: name, Icon: MessageCircle, questions: [] }
}

export default function Sidebar({ categories, selectedCategory, onSelectCategory, onNewConversation, onClear, connected, collapsed, onToggle, hasMessages }) {
  return <>
    <aside className={`sidebar ${collapsed ? 'sidebar-collapsed' : ''}`} aria-label="Conversation and categories">
      <div className="brand"><span className="brand-mark"><Landmark size={19} /></span><span>finbase<span className="brand-dot">.</span><small>FINANCIAL SUPPORT</small></span></div>
      <button className="new-chat-button" onClick={onNewConversation}><Plus size={17} /> <span>New conversation</span></button>
      <div className="side-heading">SUPPORT CATEGORIES</div>
      <nav className="category-list" aria-label="Financial support categories">
        {categories.map((category) => {
          const meta = getCategoryMeta(category)
          const Icon = meta.Icon
          return <button key={category} className={`category-button ${selectedCategory === category ? 'selected' : ''}`} onClick={() => onSelectCategory(category)} title={meta.label}>
            <Icon size={17} strokeWidth={1.8} /><span>{meta.label}</span>
          </button>
        })}
      </nav>
      {hasMessages && <><div className="conversation-indicator"><span className="conversation-active-dot" /><span>Current conversation</span></div><button className="clear-button" onClick={onClear}><MessageCircle size={16} /><span>Clear conversation</span></button></>}
      <div className="sidebar-bottom">
        <div className="privacy-mini"><ShieldCheck size={16} /><span>Policy-grounded support<br />Your privacy matters</span></div>
        <div className="connection"><span className={`connection-dot ${connected ? 'online' : ''}`} />{connected ? 'Backend connected' : 'Backend unavailable'}</div>
      </div>
    </aside>
    <button className="sidebar-toggle" onClick={onToggle} aria-label={collapsed ? 'Open navigation' : 'Close navigation'}>
      {collapsed ? <PanelLeftOpen size={18} /> : <PanelLeftClose size={18} />}
    </button>
  </>
}

export { categoryMeta }
