# The finode app's own image (the `web` service in compose.yaml): built with Node, served by nginx, on the same address
# as the API (Traefik sends /api, /mcp and /.well-known to the API and every other path here). Built from the
# repository root, for the icons in shared/ (`docker build -f frontend/Dockerfile .`); Dockerfile.dockerignore lets only
# the two in and keeps local files out. It holds no settings and no secrets, and no address:
# the app calls /api on its own origin. Both images are pinned by digest as well as tag. nginx runs as its own
# unprivileged user on port 8080 (nginxinc/nginx-unprivileged), and compose.yaml runs it read-only.

FROM node:26.15.1-alpine@sha256:5f34ae846dc28d3666d2929d94301a3cf79ca946c36f467525ee869dfb171e33 AS build
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY shared/icons/ ../shared/icons/
COPY frontend/ ./
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.31.7-alpine@sha256:b5047b9b76845eac124358373c6852377c52e4b05834a47647e955dd91cb8f1e
COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
COPY frontend/nginx-headers.conf /etc/nginx/finode-headers.conf
COPY --from=build /src/frontend/dist /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 CMD wget -q --spider http://127.0.0.1:8080/ || exit 1
