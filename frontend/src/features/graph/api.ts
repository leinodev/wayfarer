import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { api, type Schemas } from '@/api/client'

export type Graph = Schemas['GraphOut']
export type GraphNode = Schemas['GraphNode']
export type GraphEdge = Schemas['GraphEdge']

/** Every goal and artefact mutation invalidates ['graph'] (see invalidateGoalViews, invalidateArtefactViews). */
export const graphKey = (includeClosed: boolean, includeArtefacts = false) =>
  ['graph', { includeClosed, includeArtefacts }] as const

export function useGraph(includeClosed: boolean, includeArtefacts = false) {
  const params = new URLSearchParams()
  if (includeClosed) params.set('include_closed', 'true')
  if (includeArtefacts) params.set('include_artefacts', 'true')
  const qs = params.toString()
  return useQuery({
    queryKey: graphKey(includeClosed, includeArtefacts),
    queryFn: () => api<Graph>(`/graph${qs ? `?${qs}` : ''}`),
    placeholderData: keepPreviousData, // toggling "Show completed" or the layer keeps the graph on screen
  })
}
