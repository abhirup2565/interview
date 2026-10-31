import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { SecondaryTabs, type SecondaryTab } from '@/components/common/SecondaryTabs'

const tabs: SecondaryTab[] = [
  { id: 'one', label: 'One', content: <p>First panel</p> },
  { id: 'two', label: 'Two', badge: 'Read only', content: <p>Second panel</p> },
  { id: 'off', label: 'Off', disabled: true, content: <p>Disabled panel</p> },
  { id: 'three', label: 'Three', content: <p>Third panel</p> },
]

describe('SecondaryTabs', () => {
  it('shows only the active panel, labelled by its tab', async () => {
    const user = userEvent.setup()
    render(<SecondaryTabs label="Sections" tabs={tabs} />)

    expect(screen.getByRole('tablist', { name: 'Sections' })).toBeInTheDocument()
    expect(screen.getByRole('tabpanel', { name: 'One' })).toHaveTextContent('First panel')
    expect(screen.queryByText('Second panel')).toBeNull()

    await user.click(screen.getByRole('tab', { name: 'Two Read only' }))
    expect(screen.getByRole('tab', { name: 'Two Read only' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tabpanel')).toHaveTextContent('Second panel')
  })

  it('moves with arrow keys, Home and End, skipping disabled tabs', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<SecondaryTabs label="Sections" tabs={tabs} onChange={onChange} />)

    await user.click(screen.getByRole('tab', { name: 'One' }))
    await user.keyboard('{ArrowRight}{ArrowRight}')
    expect(screen.getByRole('tab', { name: 'Three' })).toHaveFocus()
    expect(screen.getByRole('tabpanel')).toHaveTextContent('Third panel')

    await user.keyboard('{ArrowRight}') // wraps around
    expect(screen.getByRole('tab', { name: 'One' })).toHaveFocus()
    await user.keyboard('{End}')
    expect(screen.getByRole('tab', { name: 'Three' })).toHaveFocus()
    await user.keyboard('{Home}{ArrowLeft}')
    expect(screen.getByRole('tab', { name: 'Three' })).toHaveFocus()
    expect(onChange.mock.calls.map(([id]) => id)).toEqual(['two', 'three', 'one', 'three', 'one', 'three'])

    // Only the selected tab is in the Tab order.
    expect(screen.getByRole('tab', { name: 'One' })).toHaveAttribute('tabindex', '-1')
  })

  it('follows a controlled value and falls back for unknown ids', () => {
    const { rerender } = render(<SecondaryTabs label="Sections" tabs={tabs} value="three" />)
    expect(screen.getByRole('tabpanel')).toHaveTextContent('Third panel')
    rerender(<SecondaryTabs label="Sections" tabs={tabs} value="missing" />)
    expect(screen.getByRole('tabpanel')).toHaveTextContent('First panel')
    rerender(<SecondaryTabs label="Sections" tabs={tabs} value="off" />)
    expect(screen.getByRole('tabpanel')).toHaveTextContent('First panel')
  })
})
