import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router'

import { authApi, type SignInRequest } from '@/services/api/auth'
import { tokenStorage } from '@/services/storage/tokenStorage'

export const authKeys = {
  me: ['auth', 'me'] as const,
}

export function useCurrentUser() {
  return useQuery({ queryKey: authKeys.me, queryFn: () => authApi.me() })
}

export function useSignIn() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()

  return useMutation({
    mutationFn: (body: SignInRequest) => authApi.signIn(body),
    onSuccess: (tokens) => {
      tokenStorage.setTokens(tokens.access_token, tokens.refresh_token)
      queryClient.removeQueries() // nothing cached from a previous user
      navigate('/', { replace: true })
    },
  })
}

export function useSignOut() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()

  return useMutation({
    mutationFn: () => authApi.signOut(),
    // Sign out locally even if the server call fails (e.g. session already expired).
    onSettled: () => {
      tokenStorage.clear()
      queryClient.clear()
      navigate('/signin', { replace: true })
    },
  })
}
