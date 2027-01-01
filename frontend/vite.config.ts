/// <reference types="vitest/config" />
import { fileURLToPath, URL } from 'node:url'

import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

const THEME = '#0a0f0d'

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    // Installable app: manifest + a Workbox service worker that precaches the app shell only.
    // API responses are never cached (personal data must not linger on the device, and a stale
    // answer is worse than "you're offline"). Off in dev and tests.
    VitePWA({
      registerType: 'autoUpdate',
      injectRegister: 'script-defer',
      includeAssets: ['favicon.svg', 'icons/apple-touch-icon.png'],
      manifest: {
        name: 'Wayfarer',
        short_name: 'Wayfarer',
        description: 'Goals, habits and honest statistics on what moves them.',
        id: '/',
        start_url: '/today',
        scope: '/',
        display: 'standalone',
        background_color: THEME,
        theme_color: THEME,
        icons: [
          { src: '/icons/icon-192.png', sizes: '192x192', type: 'image/png' },
          { src: '/icons/icon-512.png', sizes: '512x512', type: 'image/png' },
          { src: '/icons/maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
        shortcuts: [
          { name: 'Log progress', short_name: 'Log', url: '/log', icons: [{ src: '/icons/icon-192.png', sizes: '192x192' }] },
          { name: 'Check in', short_name: 'Check in', url: '/checkin', icons: [{ src: '/icons/icon-192.png', sizes: '192x192' }] },
        ],
      },
      workbox: {
        // Push and notification-click handlers (public/push-sw.js).
        importScripts: ['push-sw.js'],
        globPatterns: ['**/*.{js,css,html,svg,png,woff2}'],
        navigateFallback: 'index.html',
        navigateFallbackDenylist: [/^\/api\//],
        runtimeCaching: [],
        cleanupOutdatedCaches: true,
        // Take over the page that installed it, so the shell works offline from the first visit.
        clientsClaim: true,
        skipWaiting: true,
      },
      devOptions: { enabled: false },
    }),
  ],
  resolve: {
    alias: [
      { find: '@', replacement: fileURLToPath(new URL('./src', import.meta.url)) },
      // The landing site's tests (../site) import three without a node_modules of their own.
      // Exact match only: the app's three/addons/... imports resolve normally.
      { find: /^three$/, replacement: fileURLToPath(new URL('./node_modules/three/build/three.module.js', import.meta.url)) },
    ],
  },
  server: {
    // Same-origin API in dev so the httpOnly session cookie works without CORS.
    proxy: { '/api': process.env.API_PROXY_TARGET ?? 'http://localhost:8000' },
    // The landing site's sources (../site) share this toolchain and its tests.
    fs: { allow: ['.', fileURLToPath(new URL('../site', import.meta.url))] },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}', '../site/src/**/*.test.ts'],
    css: false,
    coverage: {
      provider: 'v8',
      include: ['src/**/*.{ts,tsx}'],
      exclude: ['src/**/*.test.{ts,tsx}', 'src/test/**', 'src/main.tsx', 'src/api/schema.d.ts'],
      thresholds: { lines: 80, functions: 80, branches: 80, statements: 80 },
    },
  },
})
