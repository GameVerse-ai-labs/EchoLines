FROM node:22-alpine AS build

WORKDIR /src
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web ./
COPY media ../media
RUN npm run build

FROM nginx:1.27-alpine

COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/dist /usr/share/nginx/html
