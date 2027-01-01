import { Card } from '@/components/ui/Card'

import { useMeta } from './useMeta'

const AGPL_URL = 'https://www.gnu.org/licenses/agpl-3.0.html'
const CC_BY_URL = 'https://creativecommons.org/licenses/by/4.0/'

const link = 'text-green-400 underline-offset-2 hover:underline'

/** Public: reachable signed in or out. */
export function LicencesPage() {
  const sourceUrl = useMeta().data?.source_url
  return (
    <main className="mx-auto flex w-full max-w-2xl flex-col gap-6 px-4 py-8">
      <h1 className="text-2xl font-semibold tracking-tight">Licences</h1>
      <Card className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold">Wayfarer</h2>
        <p className="text-sm text-fg-muted">
          Wayfarer is free software, licensed under the GNU Affero General Public License, version 3
          (AGPL-3.0). You may use, study, share and change it. If you run a changed version for other
          people over a network, you must offer them its source code too.
        </p>
        <div className="flex flex-wrap gap-x-5 gap-y-1 text-sm">
          <a href={AGPL_URL} target="_blank" rel="noopener noreferrer" className={link}>
            Read the full licence text
          </a>
          {sourceUrl && (
            <a href={sourceUrl} target="_blank" rel="noopener noreferrer" className={link}>
              Get the source code of this version
            </a>
          )}
        </div>
      </Card>
      <Card className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold">City data</h2>
        <p className="text-sm text-fg-muted">
          City names and locations © GeoNames (geonames.org), licensed under{' '}
          <a href={CC_BY_URL} target="_blank" rel="noopener noreferrer" className={link}>
            CC BY 4.0
          </a>
          , modified: filtered to cities with more than 15,000 people.
        </p>
      </Card>
      <Card className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold">Third-party software</h2>
        <p className="text-sm text-fg-muted">
          Wayfarer is built on open-source libraries and fonts (Inter and JetBrains Mono, SIL Open
          Font License). Their licences are listed in NOTICE.md in the source code.
        </p>
      </Card>
    </main>
  )
}
