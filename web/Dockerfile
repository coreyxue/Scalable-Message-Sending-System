FROM node:20-alpine AS builder
WORKDIR /app
ENV CI=true
RUN npm install -g pnpm
COPY web/ .
RUN pnpm install --frozen-lockfile && pnpm run build

FROM nginx:alpine
COPY --from=builder /app/dist /usr/share/nginx/html
COPY web/nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
