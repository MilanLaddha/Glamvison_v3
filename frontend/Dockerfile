FROM node:22-slim
WORKDIR /app
COPY --chown=node:node package*.json ./
RUN npm ci
COPY --chown=node:node . .
ARG BACKEND_INTERNAL_URL=http://backend:8000
ENV BACKEND_INTERNAL_URL=$BACKEND_INTERNAL_URL NODE_ENV=production
RUN npm run build
USER node
EXPOSE 3000
CMD ["npm", "run", "start"]
