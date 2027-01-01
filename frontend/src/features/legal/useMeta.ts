import { useQuery } from '@tanstack/react-query'

import { api, type Schemas } from '@/api/client'

/** Server facts: the running version and its AGPL source offer (empty in development). */
export function useMeta() {
  return useQuery({
    queryKey: ['meta'],
    queryFn: () => api<Schemas['MetaOut']>('/meta'),
    staleTime: Infinity,
    retry: false,
  })
}
