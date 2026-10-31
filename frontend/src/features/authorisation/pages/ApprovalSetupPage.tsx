import { useSearchParams } from 'react-router'

import { PageHeader } from '@/components/common/PageHeader'
import { SecondaryTabs, type SecondaryTab } from '@/components/common/SecondaryTabs'
import { AuthorisersTab } from '@/features/authorisation/setup/AuthorisersTab'
import { GroupsTab } from '@/features/authorisation/setup/GroupsTab'
import { TemplatesTab } from '@/features/authorisation/setup/TemplatesTab'

// In setup order: people first, then groups of them, then the chains that use both.
const tabs: SecondaryTab[] = [
  { id: 'authorisers', label: 'Authorisers', content: <AuthorisersTab /> },
  { id: 'groups', label: 'Groups', content: <GroupsTab /> },
  { id: 'templates', label: 'Templates', content: <TemplatesTab /> },
]

export function ApprovalSetupPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <PageHeader
        title="Approval setup"
        description="Decide who approves what: authorisers, groups (any one member approves) and the order of steps in each template."
      />
      <SecondaryTabs
        label="Approval setup sections"
        tabs={tabs}
        value={searchParams.get('tab') ?? 'authorisers'}
        onChange={(id) => setSearchParams(id === 'authorisers' ? {} : { tab: id }, { replace: true })}
      />
    </div>
  )
}
