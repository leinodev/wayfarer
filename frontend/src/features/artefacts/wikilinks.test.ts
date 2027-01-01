import { describe, expect, it } from 'vitest'

import { extractWikilinks, normalizeTitle, titleKey } from './wikilinks'

// Same vectors as backend/tests/unit/test_wikilinks.py: the two parsers must agree,
// or the server's refs and the rendered links diverge.
const SHARED_VECTORS: [string, string[]][] = [
  ['[[A]]', ['A']],
  ['[[A|alias]]', ['A']],
  ['[[A#heading]]', ['A']],
  ['[[A#h|alias]]', ['A']],
  ['[[ My   Note ]]', ['My Note']],
  ['[[]] and [[  ]]', []],
  ['`[[code]]` but [[real]]', ['real']],
  ['```\n[[fenced]]\n```\n[[after]]', ['after']],
  ['~~~md\n[[tilde]]\n~~~', []],
  ['[[A]] [[a]] [[B]]', ['A', 'B']],
  ['[[line\nbreak]]', []],
  ['[[A[B]]', []],
  ['see [[Course syllabus]], then [[Week-4 retro|retro]].', ['Course syllabus', 'Week-4 retro']],
]

describe('extractWikilinks', () => {
  it.each(SHARED_VECTORS)('%j → %j', (body, titles) => {
    expect(extractWikilinks(body).map((l) => l.title)).toEqual(titles)
  })

  it('keys links case- and space-insensitively', () => {
    expect(extractWikilinks('[[ My   Note ]]')).toEqual([{ title: 'My Note', key: 'my note' }])
    expect(titleKey('  Course   SYLLABUS ')).toBe('course syllabus')
    expect(normalizeTitle(' a \t b ')).toBe('a b')
  })

  it('can be called repeatedly (no shared regex state)', () => {
    expect(extractWikilinks('[[A]]')).toHaveLength(1)
    expect(extractWikilinks('[[A]]')).toHaveLength(1)
  })
})
