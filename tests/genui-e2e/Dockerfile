# Playwright runner kept outside the app's dependencies so upstream merges stay clean.
FROM node:24-slim
WORKDIR /e2e
COPY package.json ./
RUN npm install --no-audit --no-fund && npx playwright install --with-deps chromium
COPY . .
ENTRYPOINT ["npx", "playwright", "test"]
