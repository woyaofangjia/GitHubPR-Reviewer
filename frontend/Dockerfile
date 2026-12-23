FROM node:22-slim

WORKDIR /app

COPY package.json package-lock.json* ./
RUN npm ci

COPY . .
ARG VITE_API_BASE_URL=http://localhost:8000
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
RUN npm run build

ENV FRONTEND_PORT=5173
EXPOSE 5173

CMD ["sh", "-c", "npx vite preview --host 0.0.0.0 --port ${FRONTEND_PORT:-5173}"]