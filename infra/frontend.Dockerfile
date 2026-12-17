# Production frontend build. Amplify can use the same npm scripts.
# This image only compiles the static site. It does not publish it.
FROM node:22-bookworm-slim

WORKDIR /work/frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend ./
COPY contracts/openapi.yaml /work/contracts/openapi.yaml
COPY contracts/fixtures /work/contracts/fixtures

ARG VITE_API_BASE_URL=http://localhost:8000/api/v1
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL

RUN npm run build

CMD ["sh", "-c", "echo frontend build is in /work/frontend/dist && ls dist"]
