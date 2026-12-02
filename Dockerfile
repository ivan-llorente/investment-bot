# The trading service and its web app. The service runs once an hour (story 3, simulation mode only);
# the web app (story 8) reads the service's state and changes nothing.
FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY src ./src
COPY config ./config
COPY data ./data
COPY --from=web /web/dist ./web/dist
ENV PYTHONPATH=src BOT_CONFIG=config/simulation.json BOT_STATE_DIR=/state WEB_STATIC_DIR=web/dist WEB_PORT=8080
CMD ["python", "-m", "investment_bot.simulation_service"]
