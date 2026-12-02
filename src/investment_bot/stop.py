"""Stop or resume a configuration by hand (story 5), on the server:

    docker compose exec bot python -m investment_bot.stop "A: pullback 4h + open interest" --policy close
    docker compose exec bot python -m investment_bot.stop "A: pullback 4h + open interest" --resume

The stop takes effect at the next day's open: "close" closes the configuration's positions, "freeze" keeps them with
their stops. Nothing new opens until the configuration is resumed.
"""

import argparse
import os
import time
from pathlib import Path

from investment_bot.simulation_service import resume_configuration, stop_configuration


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("configuration")
    parser.add_argument("--policy", choices=["close", "freeze"], default="close")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    state_dir = Path(os.environ.get("BOT_STATE_DIR", "state"))
    if args.resume:
        resume_configuration(state_dir, args.configuration)
        print(f"{args.configuration} reactivada.")
    else:
        stop = stop_configuration(state_dir, args.configuration, args.policy, "manual", int(time.time()))
        print(f"{args.configuration} parada desde {stop['from_day']} ({args.policy}).")


if __name__ == "__main__":
    main()
