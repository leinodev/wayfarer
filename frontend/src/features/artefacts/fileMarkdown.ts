import type { ArtefactFile } from './api'

export const isImage = (type: string) => type.startsWith('image/')

/** The markdown that embeds a stored file: images inline, everything else as a link. */
export const fileMarkdown = (file: Pick<ArtefactFile, 'id' | 'filename' | 'content_type'>) =>
  `${isImage(file.content_type) ? '!' : ''}[${file.filename.replace(/[[\]]/g, '')}](file:${file.id})`
