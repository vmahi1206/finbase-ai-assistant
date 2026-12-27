import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import ChatInput from './ChatInput'
import ErrorMessage from './ErrorMessage'
import LoadingIndicator from './LoadingIndicator'

describe('chat interaction states', () => {
  it('shows retrieval loading and a retryable network error', () => {
    render(<><LoadingIndicator /><ErrorMessage error={{ kind: 'network', status: 0, message: 'Backend unavailable' }} onRetry={() => {}} /></>)
    expect(screen.getByRole('status')).toHaveTextContent('Reviewing policy sources')
    expect(screen.getByRole('alert')).toHaveTextContent('Backend unavailable')
    expect(screen.getByRole('button', { name: /retry/i })).toBeInTheDocument()
  })

  it('sends on Enter but leaves Shift+Enter for a newline', async () => {
    const onSend = vi.fn().mockResolvedValue(true)
    render(<ChatInput onSend={onSend} pending={false} disabled={false} />)
    const input = screen.getByRole('textbox', { name: /ask a financial policy question/i })
    fireEvent.change(input, { target: { value: 'Policy question' } })
    fireEvent.keyDown(input, { key: 'Enter', shiftKey: true })
    expect(onSend).not.toHaveBeenCalled()
    fireEvent.keyDown(input, { key: 'Enter', shiftKey: false })
    expect(onSend).toHaveBeenCalledWith('Policy question')
  })
})
