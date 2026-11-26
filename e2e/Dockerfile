# The Playwright runner for `make test`. Browsers ship with this image; its version
# must match the @playwright/test version in package.json exactly.
FROM mcr.microsoft.com/playwright:v1.56.1-noble
WORKDIR /e2e
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
CMD ["npx", "playwright", "test"]
