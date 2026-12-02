"""Story 6: the Kraken Futures client signs every private call and places the protective stop on the exchange."""

import base64
import hashlib
import hmac
import urllib.parse

import pytest

from investment_bot.kraken_client import KrakenError, KrakenFutures, authent

SECRET = base64.b64encode(b"a secret that is only for this test").decode()


def test_the_signature_follows_krakens_recipe():
    expected = base64.b64encode(hmac.new(base64.b64decode(SECRET),
                                         hashlib.sha256(b"symbol=PF_XBTUSD" + b"1700000000000" + b"/api/v3/sendorder").digest(),
                                         hashlib.sha512).digest()).decode()

    assert authent("symbol=PF_XBTUSD", "1700000000000", "/api/v3/sendorder", SECRET) == expected


class FakeKraken:
    def __init__(self, answers):
        self.answers, self.calls = answers, []

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url, headers, body))
        return self.answers.pop(0)


def test_a_private_call_carries_the_key_a_rising_nonce_and_the_signature():
    fake = FakeKraken([{"result": "success", "openPositions": []}, {"result": "success", "openPositions": []}])
    client = KrakenFutures("public-key", SECRET, fake, clock=lambda: 1700000000.0)

    client.open_positions()
    client.open_positions()

    (_, url, headers, _), (_, _, second, _) = fake.calls
    assert url == "https://futures.kraken.com/derivatives/api/v3/openpositions"
    assert headers["APIKey"] == "public-key" and int(second["Nonce"]) > int(headers["Nonce"])
    assert headers["Authent"] == authent("", headers["Nonce"], "/api/v3/openpositions", SECRET)


def test_the_protective_stop_is_reduce_only_and_triggers_on_the_mark_price():
    fake = FakeKraken([{"result": "success", "sendStatus": {"status": "placed", "order_id": "abc"}}])
    client = KrakenFutures("public-key", SECRET, fake)

    client.stop_order("PF_SOLUSD", "sell", 3.2, 136.8, "bot-sol-1")

    method, url, headers, body = fake.calls[0]
    sent = dict(urllib.parse.parse_qsl(body))
    assert method == "POST" and url.endswith("/api/v3/sendorder")
    assert sent == {"orderType": "stp", "symbol": "PF_SOLUSD", "side": "sell", "size": "3.2", "stopPrice": "136.8",
                    "triggerSignal": "mark", "reduceOnly": "true", "cliOrdId": "bot-sol-1"}
    assert headers["Authent"] == authent(body, headers["Nonce"], "/api/v3/sendorder", SECRET)


def test_an_order_kraken_does_not_place_is_an_error():
    fake = FakeKraken([{"result": "success", "sendStatus": {"status": "insufficientAvailableFunds"}}])

    with pytest.raises(KrakenError):
        KrakenFutures("k", SECRET, fake).market_order("PF_SOLUSD", "buy", 1, "bot-1")
