import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'

import { SignInPage } from '@/features/auth/pages/SignInPage'
import { authApi } from '@/services/api/auth'
import { ApiError } from '@/services/api/client'
import { tokenStorage } from '@/services/storage/tokenStorage'

function renderSignIn() {
  const queryClient = new QueryClient({ defaultOptions: { mutations: { retry: false } } })
  const router = createMemoryRouter(
    [
      { path: '/signin', element: <SignInPage /> },
      { path: '/', element: <p>Dashboard home</p> },
    ],
    { initialEntries: ['/signin'] },
  )
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
  return { user: userEvent.setup() }
}

describe('SignInPage', () => {
  afterEach(() => vi.restoreAllMocks())

  it('asks for both fields before calling the API', async () => {
    const signIn = vi.spyOn(authApi, 'signIn')
    const { user } = renderSignIn()

    await user.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(screen.getByText('Enter your employee ID')).toBeInTheDocument()
    expect(screen.getByText('Enter your password')).toBeInTheDocument()
    expect(signIn).not.toHaveBeenCalled()
  })

  it('stores the tokens and opens the dashboard', async () => {
    const signIn = vi.spyOn(authApi, 'signIn').mockResolvedValue({
      access_token: 'access',
      refresh_token: 'refresh',
      token_type: 'bearer',
      expires_in: 900,
      refresh_expires_in: 604800,
    })
    const { user } = renderSignIn()

    await user.type(screen.getByLabelText('Employee ID'), ' EMP001 ')
    await user.type(screen.getByLabelText('Password'), 'secret-pass')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByText('Dashboard home')).toBeInTheDocument()
    expect(signIn).toHaveBeenCalledWith({ employee_id: 'EMP001', password: 'secret-pass' })
    expect(tokenStorage.getAccessToken()).toBe('access')
    expect(tokenStorage.getRefreshToken()).toBe('refresh')
  })

  it('shows the message from the API when sign-in fails', async () => {
    vi.spyOn(authApi, 'signIn').mockRejectedValue(new ApiError('Invalid employee ID or password', 401))
    const { user } = renderSignIn()

    await user.type(screen.getByLabelText('Employee ID'), 'EMP001')
    await user.type(screen.getByLabelText('Password'), 'wrong')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid employee ID or password')
    expect(tokenStorage.hasSession()).toBe(false)
  })
})
