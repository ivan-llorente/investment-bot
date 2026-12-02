"""Story 5: Ivan stops or resumes a configuration from his phone, by Telegram or with a passkey in the app."""

import json

from investment_bot.control import resolve_configuration, telegram_command

NAMES = ["A: pullback 4h + open interest", "B: A + BTC bull/bear regime", "A without specialists"]
NOW = 1796536800


def stops(tmp_path):
    path = tmp_path / "stops.json"
    return json.loads(path.read_text()) if path.exists() else {}


def test_a_configuration_is_named_by_its_letter():
    assert resolve_configuration("a", NAMES) == "A: pullback 4h + open interest"
    assert resolve_configuration("B", NAMES) == "B: A + BTC bull/bear regime"
    assert resolve_configuration("Z", NAMES) is None


def test_stop_from_telegram_closes_by_default_and_can_freeze(tmp_path):
    reply = telegram_command("/parar A", "42", "42", NAMES, tmp_path, NOW)

    assert reply.startswith("A: pullback 4h + open interest parada")
    assert stops(tmp_path)["A: pullback 4h + open interest"]["policy"] == "close"
    telegram_command("/parar B congelar", "42", "42", NAMES, tmp_path, NOW)
    assert stops(tmp_path)["B: A + BTC bull/bear regime"]["policy"] == "freeze"
    assert stops(tmp_path)["B: A + BTC bull/bear regime"]["reason"] == "manual (Telegram)"


def test_stop_everything_and_resume(tmp_path):
    telegram_command("/parar todo", "42", "42", NAMES, tmp_path, NOW)
    assert set(stops(tmp_path)) == set(NAMES)

    reply = telegram_command("/reactivar A", "42", "42", NAMES, tmp_path, NOW)
    assert "reactivada" in reply and "A: pullback 4h + open interest" not in stops(tmp_path)


def test_only_ivans_chat_is_obeyed(tmp_path):
    assert telegram_command("/parar todo", "666", "42", NAMES, tmp_path, NOW) is None
    assert stops(tmp_path) == {}


def test_an_unknown_command_gets_the_help(tmp_path):
    assert "/parar" in telegram_command("hola", "42", "42", NAMES, tmp_path, NOW)


def test_telegram_messages_are_read_once_and_answered(tmp_path):
    from investment_bot.control import poll_telegram

    updates = [{"update_id": 7, "message": {"chat": {"id": 42}, "text": "/parar A"}},
               {"update_id": 8, "message": {"chat": {"id": 666}, "text": "/parar todo"}}]
    asked, replies = [], []

    def get_updates(offset):
        asked.append(offset)
        return [u for u in updates if offset is None or u["update_id"] >= offset]

    poll_telegram(get_updates, replies.append, "42", NAMES, tmp_path, NOW)
    poll_telegram(get_updates, replies.append, "42", NAMES, tmp_path, NOW)

    assert asked == [None, 9]
    assert len(replies) == 1 and set(stops(tmp_path)) == {"A: pullback 4h + open interest"}
