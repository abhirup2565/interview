import { useSearchParams } from 'react-router'

import { PageHeader } from '@/components/common/PageHeader'
import { SecondaryTabs, type SecondaryTab } from '@/components/common/SecondaryTabs'
import { ActionsTab, ResourcesTab } from '@/features/role-access/tabs/ReferenceTabs'
import { RoleMembersTab } from '@/features/role-access/tabs/RoleMembersTab'
import { RolePermissionsTab } from '@/features/role-access/tabs/RolePermissionsTab'
import { RolesTab } from '@/features/role-access/tabs/RolesTab'

const tabs: SecondaryTab[] = [
  { id: 'roles', label: 'Roles', content: <RolesTab /> },
  { id: 'members', label: 'Role members', content: <RoleMembersTab /> },
  { id: 'permissions', label: 'Role permissions', content: <RolePermissionsTab /> },
  { id: 'actions', label: 'Actions', badge: 'Read only', content: <ActionsTab /> },
  { id: 'resources', label: 'Resources', badge: 'Read only', content: <ResourcesTab /> },
]

export function RoleAssignmentPage() {
  // The open tab lives in the URL (?tab=members), so it survives reloads and can be linked.
  const [searchParams, setSearchParams] = useSearchParams()

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <PageHeader
        title="Role assignment"
        description="Manage roles, who has them, and what each role is allowed to do."
      />
      <SecondaryTabs
        label="Role assignment sections"
        tabs={tabs}
        value={searchParams.get('tab') ?? 'roles'}
        onChange={(id) => setSearchParams(id === 'roles' ? {} : { tab: id }, { replace: true })}
      />
    </div>
  )
}
