import ReactMarkdown from 'react-markdown'
import { Link } from 'react-router'
import remarkGfm from 'remark-gfm'

import { Card } from '@/components/ui/Card'

import legalNotice from './content/legal.md?raw'
import privacy from './content/privacy.md?raw'
import subprocessors from './content/subprocessors.md?raw'
import terms from './content/terms.md?raw'

const remarkPlugins = [remarkGfm]

/** Our own Markdown files: no raw HTML, internal links stay in the app. */
function LegalDocument({ source }: { source: string }) {
  return (
    <main className="mx-auto w-full max-w-2xl px-4 py-8">
      <Card className="prose-legal flex flex-col gap-3 text-sm leading-relaxed text-fg-muted [&_h1]:text-2xl [&_h1]:font-semibold [&_h1]:tracking-tight [&_h1]:text-fg [&_h2]:mt-4 [&_h2]:text-lg [&_h2]:font-semibold [&_h2]:text-fg [&_li]:ml-5 [&_li]:list-disc [&_table]:w-full [&_table]:text-left [&_td]:border-t [&_td]:border-border [&_td]:py-1.5 [&_td]:pr-3 [&_th]:pr-3 [&_th]:pb-1.5 [&_th]:text-fg">
        <ReactMarkdown
          remarkPlugins={remarkPlugins}
          components={{
            a: ({ href = '', children }) =>
              href.startsWith('/') ? (
                <Link to={href} className="text-green-400 hover:underline">
                  {children}
                </Link>
              ) : (
                <a href={href} target="_blank" rel="noopener noreferrer" className="text-green-400 hover:underline">
                  {children}
                </a>
              ),
          }}
        >
          {source}
        </ReactMarkdown>
      </Card>
    </main>
  )
}

export const PrivacyPage = () => <LegalDocument source={privacy} />
export const TermsPage = () => <LegalDocument source={terms} />
export const LegalNoticePage = () => <LegalDocument source={legalNotice} />
export const SubprocessorsPage = () => <LegalDocument source={subprocessors} />
