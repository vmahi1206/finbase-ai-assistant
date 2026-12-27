import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import MessageBubble from './MessageBubble'

describe('assistant message', () => {
  it('renders citations and marks unverified pages without inventing a page number', () => {
    render(<MessageBubble message={{ role: 'assistant', status: 'answered', content: 'Policy answer [S1]', citations: [{ source_id: 'S1', source_filename: 'sample.pdf', document_title: 'Policy document', page_verified: false, page_number: null, supporting_excerpt: 'Source excerpt' }] }} />)
    expect(screen.getByText('Answered from policy')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /S1\s*Policy document/i }))
    expect(screen.getByText('Page not verified')).toBeInTheDocument()
    expect(screen.getByText('Source excerpt')).toBeInTheDocument()
    expect(screen.getByText('[S1]')).toHaveAttribute('href', '#source-S1')
  })

  it('renders backend text safely instead of interpreting HTML', () => {
    render(<MessageBubble message={{ role: 'assistant', status: 'out_of_scope', content: '<img src=x onerror=alert(1)>', citations: [] }} />)
    expect(document.querySelector('img')).not.toBeInTheDocument()
    expect(screen.getByText('<img src=x onerror=alert(1)>')).toBeInTheDocument()
  })
})
