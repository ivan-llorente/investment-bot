"""Story 5: stopping and resuming configurations from Ivan's phone, by Telegram or with a passkey in the web app.

A stop takes effect at the next day's open ("close" closes the positions, "freeze" keeps them with their stops);
nothing new opens until the configuration is resumed. Only Ivan's Telegram chat is obeyed.
"""

from pathlib import Path

from investment_bot.simulation_service import resume_configuration, stop_configuration

HELP = ("Comandos: /parar <A|B|C|todo> [congelar] · /reactivar <A|B|C|todo>. "
        "Parar cierra las posiciones en la apertura de mañana; con «congelar» las mantiene con sus stops.")


def resolve_configuration(word: str, names: list[str]) -> str | None:
    """A configuration named by its letter ("A") or its full name."""
    word = word.strip()
    for name in names:
        if name.lower() == word.lower() or name.split(":")[0].strip().lower() == word.lower():
            return name
    return None


def _targets(word: str, names: list[str]) -> list[str] | None:
    if word.lower() == "todo":
        return names
    name = resolve_configuration(word, names)
    return [name] if name else None


def stop(state_dir: Path, names: list[str], policy: str, reason: str, now: int) -> str:
    days = {stop_configuration(state_dir, n, policy, reason, now)["from_day"] for n in names}
    how = "cierra posiciones" if policy == "close" else "mantiene posiciones con sus stops"
    return f"{', '.join(names)} parada desde {min(days)} ({how}). No abre nada nuevo hasta que la reactives."


def resume(state_dir: Path, names: list[str]) -> str:
    for n in names:
        resume_configuration(state_dir, n)
    return f"{', '.join(names)} reactivada."


def telegram_command(text: str, chat_id: str, allowed_chat: str, names: list[str], state_dir: Path, now: int) -> str | None:
    """The reply to a message, or None when it does not come from Ivan's chat."""
    if str(chat_id) != str(allowed_chat):
        return None
    words = text.strip().split()
    if len(words) >= 2 and words[0].lower() in ("/parar", "/stop"):
        targets = _targets(words[1], names)
        if not targets:
            return f"No hay ninguna configuración «{words[1]}». {HELP}"
        policy = "freeze" if len(words) > 2 and words[2].lower() in ("congelar", "freeze") else "close"
        return stop(state_dir, targets, policy, "manual (Telegram)", now)
    if len(words) >= 2 and words[0].lower() in ("/reactivar", "/resume"):
        targets = _targets(words[1], names)
        if not targets:
            return f"No hay ninguna configuración «{words[1]}». {HELP}"
        return resume(state_dir, targets)
    return HELP


def poll_telegram(get_updates, reply, allowed_chat: str, names: list[str], state_dir: Path, now: int) -> None:
    """Read the messages that arrived since the last poll, act on Ivan's commands and answer them."""
    import json

    offset_path = Path(state_dir) / "telegram_offset.json"
    offset = json.loads(offset_path.read_text())["offset"] if offset_path.exists() else None
    updates = get_updates(offset)
    for u in updates:
        message = u.get("message") or {}
        answer = telegram_command(message.get("text", ""), str(message.get("chat", {}).get("id")), allowed_chat,
                                  names, state_dir, now)
        if answer:
            reply(answer)
    if updates:
        Path(state_dir).mkdir(parents=True, exist_ok=True)
        offset_path.write_text(json.dumps({"offset": max(u["update_id"] for u in updates) + 1}))
