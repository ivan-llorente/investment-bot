# Running the service on the server

The service of story 3 runs the strategy in simulation mode on Kraken's live public data, once an hour. It needs no Kraken account and holds no key that can trade. The web app of story 8 runs next to it, reads its state and changes nothing. These are the steps Ivan does once; everything else is in the repo.

## 1. The server

- A small VPS (1 vCPU, 2 GB of memory is enough) with Ubuntu, in the region of Kraken's engine, as the design document says. Check first that the provider's IP ranges are not blocked by Kraken.
- Install Docker and Git: `curl -fsSL https://get.docker.com | sh` and `apt install -y git`.

## 2. Tailscale (the web app only opens from Ivan's devices)

- Install Tailscale on the server (`curl -fsSL https://tailscale.com/install.sh | sh`, then `tailscale up`) and on the phone, signing in with the same account.
- Expose the web app inside the private network only: `tailscale serve --bg 8080`. It is then at the server's Tailscale name, from the phone.

## 3. Telegram (messages to the phone)

- In Telegram, talk to `@BotFather`, send `/newbot` and keep the token it gives.
- Send any message to the new bot, then open `https://api.telegram.org/bot<token>/getUpdates` and note `chat.id`.

## 4. Dead man's switch (the "bot is silent" message)

- Create a free check at healthchecks.io with a period of 1 hour and a grace of 1 hour, connect its Telegram integration, and keep its ping URL.

## 4b. The AI agent's key (story 9)

- At console.anthropic.com, create an API key for the bot and set a monthly spend limit on the account (EUR 10 is the bot's own budget; a limit a little above it is a second barrier).
- Without the key the service still runs: "A with agent" opens nothing and the morning messages say the agent did not answer.

## 5. Start

```
git clone https://github.com/ivan-llorente/investment-bot.git && cd investment-bot
git checkout discovery/story-mapping
cat > .env <<EOF
TELEGRAM_BOT_TOKEN=...
TELEGRAM_CHAT_ID=...
HEARTBEAT_URL=https://hc-ping.com/...
ANTHROPIC_API_KEY=sk-ant-...
WEB_RP_ID=<the server's Tailscale name, e.g. bot.tail1234.ts.net>
WEB_ORIGIN=https://<the same name>
EOF
docker compose up -d --build
```

The first start runs the backtest once to know what periods like the live one looked like (a few minutes). After that it runs two minutes after every hourly close. `config/simulation.json` holds the start day, the capital and the configurations; the start day should be the day after the service starts.

## 6. Your passkey (to stop the bot from the web app)

- On the server: `docker compose exec web python -m investment_bot.passkeys`. It prints a code valid for 15 minutes.
- On the phone, open the web app, type the code under "Parar el bot" and register the passkey. From then on, every stop or resume in the app asks for it.
- From Telegram, `/parar A`, `/parar todo`, `/parar A congelar` and `/reactivar A` work from your chat only.
