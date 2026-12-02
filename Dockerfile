# The trading service (story 3: simulation mode only). Runs once an hour, two minutes after each hourly close.
FROM python:3.12-slim
WORKDIR /app
COPY src ./src
COPY config ./config
COPY data ./data
ENV PYTHONPATH=src BOT_CONFIG=config/simulation.json BOT_STATE_DIR=/state
CMD ["python", "-m", "investment_bot.simulation_service"]
