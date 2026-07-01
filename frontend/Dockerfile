FROM node:22-bookworm-slim AS build
WORKDIR /app
ARG VITE_API_URL=/api
ENV VITE_API_URL=$VITE_API_URL

COPY package.json package-lock.json ./

# Make the build portable when a lockfile was generated behind a private npm mirror.
RUN set -eux; \
    sed -i -E 's#https://[^\"]+/artifactory/api/npm/npm-public/#https://registry.npmjs.org/#g' package-lock.json; \
    npm config delete proxy || true; \
    npm config delete https-proxy || true; \
    npm config set registry https://registry.npmjs.org/; \
    npm ci --no-audit --no-fund

COPY . .
RUN npm run build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
