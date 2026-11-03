import { useSearchParams } from 'react-router'

import { PageHeader } from '@/components/common/PageHeader'
import { SecondaryTabs, type SecondaryTab } from '@/components/common/SecondaryTabs'
import { CategoriesTab, CriteriaTab, GroupsTab } from '@/features/resume-criteria/tabs'

// In setup order: categories, then criteria in them, then groups of criteria.
const tabs: SecondaryTab[] = [
  { id: 'categories', label: 'Categories', content: <CategoriesTab /> },
  { id: 'criteria', label: 'Criteria', content: <CriteriaTab /> },
  { id: 'groups', label: 'Groups', content: <GroupsTab /> },
]

export function ResumeCriteriaPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <PageHeader
        title="Resume criteria"
        description="Criteria for shortlisting candidates from their resumes, grouped so a job can pick a set and say what it expects."
      />
      <SecondaryTabs
        label="Resume criteria sections"
        tabs={tabs}
        value={searchParams.get('tab') ?? 'categories'}
        onChange={(id) => setSearchParams(id === 'categories' ? {} : { tab: id }, { replace: true })}
      />
    </div>
  )
}
