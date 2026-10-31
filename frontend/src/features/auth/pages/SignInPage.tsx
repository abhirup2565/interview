import { useState, type FormEvent } from 'react'

import { Button } from '@/components/common/Button'
import { Input } from '@/components/common/Input'
import { useSignIn } from '@/features/auth/hooks'

type Errors = Partial<Record<'employeeId' | 'password', string>>

export function SignInPage() {
  const [employeeId, setEmployeeId] = useState('')
  const [password, setPassword] = useState('')
  const [errors, setErrors] = useState<Errors>({})
  const signIn = useSignIn()

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const nextErrors: Errors = {}
    if (!employeeId.trim()) nextErrors.employeeId = 'Enter your employee ID'
    if (!password) nextErrors.password = 'Enter your password'
    setErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0) return

    signIn.mutate({ employee_id: employeeId.trim(), password })
  }

  return (
    <form onSubmit={handleSubmit} noValidate className="space-y-5">
      <div className="space-y-1">
        <h1 className="text-xl font-semibold text-slate-900">Sign in</h1>
        <p className="text-sm text-slate-500">Use your employee ID and password.</p>
      </div>

      {signIn.isError && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          {signIn.error.message}
        </div>
      )}

      <Input
        label="Employee ID"
        name="employee_id"
        autoComplete="username"
        autoFocus
        value={employeeId}
        onChange={(event) => setEmployeeId(event.target.value)}
        error={errors.employeeId}
      />
      <Input
        label="Password"
        name="password"
        type="password"
        autoComplete="current-password"
        value={password}
        onChange={(event) => setPassword(event.target.value)}
        error={errors.password}
      />

      <Button type="submit" className="w-full" isLoading={signIn.isPending}>
        Sign in
      </Button>
    </form>
  )
}
