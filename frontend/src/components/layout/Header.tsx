import { Logo } from '@/components/brand/Logo'
import { Button } from '@/components/common/Button'
import { useCurrentUser, useSignOut } from '@/features/auth/hooks'
import { initials } from '@/lib/utils'

export function Header() {
  const { data: user } = useCurrentUser()
  const signOut = useSignOut()

  return (
    <header className="flex h-16 items-center justify-between gap-4 border-b border-slate-200 bg-white px-4 sm:px-8">
      <Logo className="md:hidden" showText={false} />
      <div className="ml-auto flex items-center gap-3">
        {user && (
          <div className="flex items-center gap-2">
            <span className="flex size-8 items-center justify-center rounded-full bg-brand-100 text-xs font-semibold text-brand-700">
              {initials(user.name)}
            </span>
            <span className="hidden text-sm font-medium text-slate-700 sm:inline">{user.name}</span>
          </div>
        )}
        <Button variant="ghost" isLoading={signOut.isPending} onClick={() => signOut.mutate()}>
          Sign out
        </Button>
      </div>
    </header>
  )
}
