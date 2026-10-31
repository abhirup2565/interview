import { useState } from 'react'
import { useSearchParams } from 'react-router'

import { Button } from '@/components/common/Button'
import { PageHeader } from '@/components/common/PageHeader'
import { SecondaryTabs, type SecondaryTab } from '@/components/common/SecondaryTabs'
import { NewRequestPanel } from '@/features/authorisation/components/NewRequestPanel'
import { RequestsTable } from '@/features/authorisation/components/RequestsTable'
import { useAllRequests, useInbox, useMyRequests } from '@/features/authorisation/hooks'

function InboxTab() {
  return (
    <RequestsTable
      caption="Requests waiting for my decision"
      query={useInbox()}
      viewAction="view your approvals"
      emptyMessage="Nothing is waiting for your decision."
    />
  )
}

function MineTab() {
  return (
    <RequestsTable
      caption="My approval requests"
      query={useMyRequests()}
      viewAction="view your requests"
      emptyMessage="You haven't started any approval requests."
    />
  )
}

function AllTab() {
  return (
    <RequestsTable
      caption="All approval requests"
      query={useAllRequests()}
      viewAction="view all approval requests"
      emptyMessage="No approval requests yet."
    />
  )
}

export function ApprovalsPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const [showNew, setShowNew] = useState(false)
  const inbox = useInbox()
  const waiting = inbox.data?.length ?? 0

  const tabs: SecondaryTab[] = [
    { id: 'inbox', label: 'Waiting for me', badge: waiting > 0 ? waiting : undefined, content: <InboxTab /> },
    { id: 'mine', label: 'My requests', content: <MineTab /> },
    { id: 'all', label: 'All requests', content: <AllTab /> },
  ]

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <PageHeader
        title="Approvals"
        description="Approve what's waiting for you and follow the requests you started."
        actions={
          !showNew && (
            <Button onClick={() => setShowNew(true)}>
              New request
            </Button>
          )
        }
      />
      {showNew && <NewRequestPanel onClose={() => setShowNew(false)} />}
      <SecondaryTabs
        label="Approval lists"
        tabs={tabs}
        value={searchParams.get('tab') ?? 'inbox'}
        onChange={(id) => setSearchParams(id === 'inbox' ? {} : { tab: id }, { replace: true })}
      />
    </div>
  )
}
