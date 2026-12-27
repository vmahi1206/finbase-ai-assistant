import { ArrowUpRight, MessageCircle, ShieldAlert, Sparkles } from 'lucide-react'
import { getCategoryMeta } from './Sidebar'

const featured = [
  ['Personal Loans', 'What are the personal loan foreclosure charges?'],
  ['Credit Cards', 'What is the credit card dispute window?'],
  ['Payments, UPI & Refund Settlement', 'What happens when a UPI payment fails?'],
  ['KYC, Compliance & Security', 'What documents are required for KYC?'],
  ['Fixed Deposits & Wealth Products', 'What is the minimum fixed deposit amount?'],
  ['Savings Accounts & Banking Operations', 'What are the savings account requirements?'],
]

export default function WelcomeScreen({ categories, selectedCategory, onSelectCategory, onAsk }) {
  const cards = selectedCategory
    ? getCategoryMeta(selectedCategory).questions.map((question) => [selectedCategory, question])
    : featured.filter(([category]) => categories.some((value) => value === category))
  return <section className="welcome" aria-labelledby="welcome-title">
    <div className="welcome-intro"><div className="welcome-icon"><Sparkles size={23} /></div><div><div className="welcome-kicker">YOUR FINANCIAL POLICY GUIDE</div><h2 id="welcome-title">How can we help today?</h2><p>Ask a question about FinBase products and policies. Answers are grounded in available policy documents.</p></div></div>
    <div className="category-chips" aria-label="Select a category">
      {categories.map((category) => <button key={category} className={`category-chip ${selectedCategory === category ? 'active' : ''}`} onClick={() => onSelectCategory(selectedCategory === category ? null : category)}>{getCategoryMeta(category).label}</button>)}
    </div>
    <div className="suggestions-heading"><span>Suggested questions</span><span className="suggestions-rule" /></div>
    <div className="suggestion-grid">
      {cards.map(([category, question]) => <button className="suggestion-card" key={question} onClick={() => onAsk(question)}>
        <span className="suggestion-category">{getCategoryMeta(category).label}</span><span className="suggestion-question">{question}</span><ArrowUpRight size={17} className="suggestion-arrow" />
      </button>)}
    </div>
    <div className="privacy-notice"><ShieldAlert size={17} /><p><strong>Keep your information safe.</strong> FinBase provides information from available policy documents. Do not share passwords, PINs, OTPs or sensitive account information. Generated summaries may not include every condition; review the cited policy excerpt.</p></div>
    <div className="welcome-foot"><MessageCircle size={15} /> Answers are informational and based on available policy documents.</div>
  </section>
}
