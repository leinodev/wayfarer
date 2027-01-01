#!/usr/bin/env bash
# Rasterise public/icon.svg into the PNGs the web app manifest and iOS need.
# The PNGs are committed, so this only runs when the icon changes. Needs rsvg-convert
# (macOS: `brew install librsvg`; Debian: `apt install librsvg2-bin`).
set -euo pipefail
cd "$(dirname "$0")/../public"
mkdir -p icons
tmp=$(mktemp -d)
trap 'rm -r "$tmp"' EXIT

rsvg-convert -w 192 -h 192 icon.svg -o icons/icon-192.png
rsvg-convert -w 512 -h 512 icon.svg -o icons/icon-512.png
rsvg-convert -w 180 -h 180 icon.svg -o icons/apple-touch-icon.png

# Maskable: launchers crop to a circle or squircle, so the artwork must sit inside the
# central 80% "safe zone" on a full-bleed background.
cat > "$tmp/maskable.svg" <<'SVG'
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
  <rect width="512" height="512" fill="#0a0f0d"/>
  <g transform="translate(136 136) scale(10)" fill="none" stroke="#5adba0" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
    <circle cx="12" cy="12" r="10"/>
    <path d="m16.24 7.76-1.804 5.411a2 2 0 0 1-1.265 1.265L7.76 16.24l1.804-5.411a2 2 0 0 1 1.265-1.265z" fill="#5adba0"/>
  </g>
</svg>
SVG
rsvg-convert -w 512 -h 512 "$tmp/maskable.svg" -o icons/maskable-512.png

cp icon.svg favicon.svg
echo "icons written to public/icons"
