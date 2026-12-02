# Story 5 — Stop the bot at any moment

**Status:** built for simulation (2026-12-02): the automatic stop on the loss limit (it closes), stop and resume from Telegram and from the web app with a passkey, the two policies, and the stop shown in the app. What only applies with real money (rule 5) comes with story 6. Ivan's answers (2026-12-02): both ways to stop from the phone, the button with a passkey and the Telegram command; the automatic stop closes the positions.

As Ivan, I want to stop the bot with one action, cancelling its orders and closing or freezing its positions, and I want it to stop by itself on a maximum drawdown, a mismatch with the exchange's positions or a disconnection, so that I can act immediately when something goes wrong.

The design document: a manual and an automatic stop, triggered by the maximum drawdown, a mismatch in reconciliation, a disconnection or a streak of AI errors. The stop cancels orders and closes or freezes positions, according to the chosen policy. Dangerous actions in the web app ask for confirmation with a passkey.

## Rules and scenarios

### Rule 1 — A configuration that reaches the loss limit stops itself

- **Scenario: the limit is reached.** Given configuration A falls 20.4% from its peak, against a 20% limit, when the service runs, then A stops: it closes its positions at the next day's open, opens nothing more, and Ivan receives "Parada automática de A" with the drawdown.
- **Scenario: it stays stopped.** Given A stopped itself, when the service runs again, then A stays stopped, and Ivan is not told again.

### Rule 2 — A stop closes or freezes, as Ivan chooses

- **Scenario: close.** Given A is stopped with the "close" policy, when the next day opens, then its positions are closed.
- **Scenario: freeze.** Given A is stopped with the "freeze" policy, when the next day opens, then its positions stay open with their stops, and nothing new opens.

### Rule 3 — Ivan can stop and resume a configuration by hand

- **Scenario: stop.** Given Ivan stops A, when the service runs, then A opens nothing more and applies the policy he chose.
- **Scenario: resume.** Given A is stopped, when Ivan resumes it, then it can open positions again from the next run.
- **Scenario: only Ivan.** Given someone who is not Ivan, when they try to stop or resume a configuration, then nothing happens.

### Rule 4 — A stop is always visible

- **Scenario: in the app.** Given A is stopped, when Ivan opens the app, then the first thing he sees on A is that it is stopped, since when, why and with which policy.

### Rule 5 — What only applies with real money (story 6)

- **Scenario: a mismatch with the exchange.** Given the positions Kraken reports differ from the bot's, when the service reconciles, then it stops, cancels its orders and tells Ivan.
- **Scenario: the exchange is unreachable.** Given Kraken does not answer for 10 minutes while positions are open, when the service notices, then it stops opening positions and tells Ivan. The stops are already on the exchange.

## How it was built

- **Automatic stop:** each run compares every configuration's drawdown with the loss limit (20%). Simulation fills orders only at candle opens, so the stop takes effect at the next day's open. With real money, orders will be cancelled and positions closed at once.
- **From the phone:**
  - **Telegram:** `/parar A`, `/parar todo`, `/parar A congelar`, `/reactivar A`. The service reads them every 30 seconds and obeys only Ivan's chat.
  - **Web app:** the stop and resume buttons, confirmed with the passkey. The passkey is registered once with a 15-minute code created on the server, and each confirmation is for that exact action, used once and valid for two minutes.
- **From the server:** `python -m investment_bot.stop "<configuration>" --policy close|freeze` (`--resume` to resume) still works.
- **In simulation, a stop takes effect at the next day's open,** because simulated orders fill at candle opens. With real money, orders are cancelled and positions closed at once.
- **Stops are kept** in `stops.json` in the service's state folder. The app shows them, and the replay applies them, so a restart does not undo a stop.

## Questions for Ivan

1. **How do you want to stop the bot from your phone?**
   - **A button in the web app, confirmed with a passkey.** This is what the design document says. It needs a passkey registered once on your phone.
   - **A Telegram command** (for example `/parar A`), only accepted from your chat. It is quicker to build, and you already use Telegram for the warnings.
2. **Which policy should the automatic stop use?** Close the positions (the default now) or freeze them with their stops?
