# syntax=docker/dockerfile:1
# Wayfarer web image: the built single-page app served by Caddy, which also proxies /api, and
# the static landing page (built from the "site" context: docker-compose.prod.yml passes ../site).
FROM node:24-alpine AS build
RUN npm install --global pnpm@12.14.0
WORKDIR /web
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY . .
COPY --from=site . /site
ARG GIT_SHA=dev
# Public by design (a DSN only allows sending events); empty turns browser monitoring off.
ARG VITE_SENTRY_DSN=
ENV VITE_APP_VERSION=$GIT_SHA VITE_SENTRY_DSN=$VITE_SENTRY_DSN
RUN pnpm build
# The landing page: where its buttons lead, and the operator's own Umami (both empty: none).
ARG VITE_APP_URL=
ARG VITE_UMAMI_SRC=
ARG VITE_UMAMI_WEBSITE_ID=
RUN VITE_APP_URL=$VITE_APP_URL VITE_UMAMI_SRC=$VITE_UMAMI_SRC VITE_UMAMI_WEBSITE_ID=$VITE_UMAMI_WEBSITE_ID \
    pnpm exec vite build -c vite.site.config.ts

FROM caddy:2-alpine
COPY --from=build /web/dist /srv
COPY --from=build /web/dist-site /srv/site
