"""Cross-market and open interest data for story 2's next families."""

import json

from investment_bot.macro_history import SERIES, download_macro, download_open_interest_raw
from investment_bot.market_history import Market


def test_downloads_each_cross_market_series_as_published_and_records_it(tmp_path):
    published = {url: f"DATE,VALUE\n2024-01-02,{i}\n" for i, (_, url) in enumerate(SERIES.items())}

    download_macro(tmp_path, get_text=published.get)

    for name in SERIES:
        assert (tmp_path / f"{name}.csv").read_text().startswith("DATE,VALUE")
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert set(manifest["files"]) == {f"{n}.csv" for n in SERIES}
    assert {"vix", "vix3m", "sp500"} <= set(SERIES)


def test_keeps_kraken_open_interest_answers_raw_until_their_format_is_known(tmp_path):
    answers = {"PF_XBTUSD": {"timestamp": [1], "more": False}}

    def get_json(url, params):
        symbol = url.split("/analytics/")[1].split("/")[0]
        if symbol not in answers:
            raise RuntimeError("HTTP 404")
        return answers[symbol]

    download_open_interest_raw(
        [Market("PF_XBTUSD", "2022-03-22"), Market("PF_SOLUSD", "2022-03-22")], tmp_path, get_json, now_s=1_700_000_000
    )

    assert json.loads((tmp_path / "PF_XBTUSD_open_interest_raw.json").read_text()) == answers["PF_XBTUSD"]
    assert "HTTP 404" in (tmp_path / "PF_SOLUSD_open_interest_error.txt").read_text()


def test_keeps_kraken_contract_specifications_for_the_universe(tmp_path):
    from investment_bot.macro_history import download_instruments_raw

    answer = {"result": "success", "instruments": [{"symbol": "PF_XBTUSD", "contractValueTradePrecision": 4},
                                                   {"symbol": "PF_DOGEUSD", "contractValueTradePrecision": 0}]}
    download_instruments_raw([Market("PF_XBTUSD", "2022-03-22")], tmp_path, lambda url, params: answer)

    kept = json.loads((tmp_path / "instruments.json").read_text())
    assert [i["symbol"] for i in kept["instruments"]] == ["PF_XBTUSD"]
