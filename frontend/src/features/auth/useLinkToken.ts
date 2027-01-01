import { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router'

function tokenFrom(hash: string): string | null {
  const token = new URLSearchParams(hash.replace(/^#/, '')).get('token')
  return token || null
}

/**
 * The token from an emailed link (`/page#token=...`). Links carry it in the fragment, which
 * browsers never send to servers; once read, it is also taken out of the address bar.
 */
export function useLinkToken(): string | null {
  const location = useLocation()
  const navigate = useNavigate()
  const [token, setToken] = useState(() => tokenFrom(location.hash))
  const fromHash = tokenFrom(location.hash)
  if (fromHash && fromHash !== token) setToken(fromHash)

  useEffect(() => {
    if (fromHash) {
      navigate({ pathname: location.pathname, search: location.search, hash: '' }, { replace: true })
    }
  }, [fromHash, location.pathname, location.search, navigate])

  return token
}
