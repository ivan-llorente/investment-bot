"""Kraken Futures private API (story 6): the orders, stops and positions of the real-money mode.

Written from Kraken's documentation (Derivatives REST, authentication) and NOT yet run against Kraken: the first
use with Ivan's subaccount starts with the read-only calls (`accounts`, `open_positions`) to confirm the signature,
before any order. The key it uses can trade and read, never withdraw, and only works from the server's IP.

Authent, per Kraken: SHA-256 of postData + nonce + endpointPath, then HMAC-SHA-512 with the base64-decoded secret,
then base64. endpointPath is the path after "/derivatives" (for example /api/v3/sendorder), as in Kraken's samples;
this is the first thing the read-only check confirms.
"""

import base64
import hashlib
import hmac
import json
import time
import urllib.parse
from typing import Callable

BASE_URL = "https://futures.kraken.com"
PREFIX = "/derivatives"

# (method, url, headers, body) -> parsed JSON answer
Transport = Callable[[str, str, dict, str | None], dict]


def authent(post_data: str, nonce: str, endpoint_path: str, secret_b64: str) -> str:
    digest = hashlib.sha256((post_data + nonce + endpoint_path).encode()).digest()
    return base64.b64encode(hmac.new(base64.b64decode(secret_b64), digest, hashlib.sha512).digest()).decode()


class KrakenError(Exception):
    pass


class KrakenFutures:
    def __init__(self, api_key: str, secret_b64: str, transport: Transport, clock=time.time):
        self.api_key, self.secret, self.transport, self.clock = api_key, secret_b64, transport, clock
        self._last_nonce = 0

    def _nonce(self) -> str:
        nonce = max(int(self.clock() * 1000), self._last_nonce + 1)  # strictly increasing
        self._last_nonce = nonce
        return str(nonce)

    def _call(self, method: str, path: str, params: dict | None = None) -> dict:
        data = urllib.parse.urlencode({k: v for k, v in (params or {}).items() if v is not None})
        nonce = self._nonce()
        headers = {"APIKey": self.api_key, "Nonce": nonce, "Authent": authent(data, nonce, path, self.secret)}
        url = f"{BASE_URL}{PREFIX}{path}"
        if method == "GET":
            answer = self.transport("GET", f"{url}?{data}" if data else url, headers, None)
        else:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
            answer = self.transport(method, url, headers, data)
        if answer.get("result") != "success":
            raise KrakenError(f"{path}: {answer.get('error') or answer}")
        return answer

    # Read only: the first calls made with a new key
    def accounts(self) -> dict:
        return self._call("GET", "/api/v3/accounts")

    def open_positions(self) -> list[dict]:
        return self._call("GET", "/api/v3/openpositions").get("openPositions", [])

    def open_orders(self) -> list[dict]:
        return self._call("GET", "/api/v3/openorders").get("openOrders", [])

    # Orders
    def market_order(self, symbol: str, side: str, size: float, client_id: str, reduce_only: bool = False) -> dict:
        return self._send({"orderType": "mkt", "symbol": symbol, "side": side, "size": size, "cliOrdId": client_id,
                           "reduceOnly": "true" if reduce_only else None})

    def stop_order(self, symbol: str, side: str, size: float, stop_price: float, client_id: str) -> dict:
        """The protective stop that lives on the exchange: it closes the position even if the service is down."""
        return self._send({"orderType": "stp", "symbol": symbol, "side": side, "size": size, "stopPrice": stop_price,
                           "triggerSignal": "mark", "reduceOnly": "true", "cliOrdId": client_id})

    def move_stop(self, order_id: str, stop_price: float) -> dict:
        return self._call("POST", "/api/v3/editorder", {"orderId": order_id, "stopPrice": stop_price})

    def cancel_all(self, symbol: str | None = None) -> dict:
        return self._call("POST", "/api/v3/cancelallorders", {"symbol": symbol})

    def _send(self, params: dict) -> dict:
        answer = self._call("POST", "/api/v3/sendorder", params)
        status = answer.get("sendStatus", {})
        if status.get("status") not in ("placed", "filled", "partiallyFilled"):
            raise KrakenError(f"order not placed: {status}")
        return status


def http_transport(method: str, url: str, headers: dict, body: str | None) -> dict:
    import urllib.request

    request = urllib.request.Request(url, data=body.encode() if body else None, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=20) as answer:
        return json.loads(answer.read())
