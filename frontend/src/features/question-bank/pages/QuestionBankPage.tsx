import { useSearchParams } from 'react-router'

import { PageHeader } from '@/components/common/PageHeader'
import { SecondaryTabs, type SecondaryTab } from '@/components/common/SecondaryTabs'
import { CategoriesTab, CriteriaTab, GroupsTab, QuestionsTab } from '@/features/question-bank/tabs'

// In setup order: categories, then questions in them, then groups of questions.
const tabs: SecondaryTab[] = [
  { id: 'categories', label: 'Categories', content: <CategoriesTab /> },
  { id: 'questions', label: 'Questions', content: <QuestionsTab /> },
  { id: 'groups', label: 'Groups', content: <GroupsTab /> },
  { id: 'criteria', label: 'Selection criteria', content: <CriteriaTab /> },
]

export function QuestionBankPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <PageHeader
        title="Question bank"
        description="Questions jobs answer (grouped and ordered), and the criteria candidates are judged on."
      />
      <SecondaryTabs
        label="Question bank sections"
        tabs={tabs}
        value={searchParams.get('tab') ?? 'categories'}
        onChange={(id) => setSearchParams(id === 'categories' ? {} : { tab: id }, { replace: true })}
      />
    </div>
  )
}
