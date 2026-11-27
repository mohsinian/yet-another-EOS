# Production image for the web app (Next.js standalone output).
# Build context is this directory (see compose.yaml): `docker build -t yet-another-eos-web .`

# 1. Install exact dependencies from the lockfile.
FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

# 2. Build. Caddy serves /api/* in the stack, so API_PROXY_URL stays unset
#    and no dev rewrite is baked into the build.
FROM node:22-alpine AS build
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

# test: lint, types and unit tests on the same locked dependencies (`make test` runs it).
FROM deps AS test
ENV NEXT_TELEMETRY_DISABLED=1
COPY . .
CMD ["sh", "-c", "npm run lint && npm run typecheck && npm test"]

# 3. Run only what the standalone server needs (it traces its own node_modules).
FROM node:22-alpine AS runtime
WORKDIR /app
ENV NODE_ENV=production \
    PORT=3000 \
    HOSTNAME=0.0.0.0

# `node` is the non-root user that ships with the base image.
COPY --from=build --chown=node:node /app/public ./public
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static

USER node
EXPOSE 3000
CMD ["node", "server.js"]
