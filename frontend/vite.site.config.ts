/// <reference types="node" />
/**
 * Builds the landing site (../site) into dist-site/: plain HTML, CSS and one small script for
 * the globe. It shares this app's toolchain and dependencies so there's one lockfile.
 *
 *   VITE_APP_URL           where "Start free" and the legal links go (default: the local app)
 *   VITE_UMAMI_SRC         self-hosted Umami script URL; with VITE_UMAMI_WEBSITE_ID adds the tag
 *   VITE_UMAMI_WEBSITE_ID  (both empty: no analytics at all)
 */
import { fileURLToPath, URL } from 'node:url'

import { defineConfig, type Plugin } from 'vite'

const here = (path: string) => fileURLToPath(new URL(path, import.meta.url))

process.env.VITE_APP_URL = (process.env.VITE_APP_URL || 'http://localhost:5173').replace(/\/$/, '')

/** Cookieless page views on the landing page, only when the operator configured Umami. */
function umami(): Plugin {
  return {
    name: 'wayfarer-umami',
    transformIndexHtml() {
      const src = process.env.VITE_UMAMI_SRC
      const id = process.env.VITE_UMAMI_WEBSITE_ID
      if (!src || !id) return []
      return [
        {
          tag: 'script',
          attrs: { defer: true, src, 'data-website-id': id, 'data-do-not-track': 'true' },
          injectTo: 'head',
        },
      ]
    },
  }
}

export default defineConfig({
  root: here('../site'),
  publicDir: here('../site/public'),
  envDir: here('.'),
  // site/ has no node_modules: keep Vite's dev cache out of it.
  cacheDir: here('./node_modules/.vite-site'),
  plugins: [umami()],
  resolve: {
    alias: [
      { find: /^three$/, replacement: here('./node_modules/three/build/three.module.js') },
      { find: /^@fontsource-variable\/inter$/, replacement: here('./node_modules/@fontsource-variable/inter/index.css') },
    ],
  },
  build: {
    outDir: here('./dist-site'),
    emptyOutDir: true,
    // The globe is the only script; keep it one file.
    chunkSizeWarningLimit: 700,
  },
  preview: { port: 4174, strictPort: true },
  server: { fs: { allow: [here('../site'), here('./node_modules')] } },
})
