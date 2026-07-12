"""Register or inspect the Telegram webhook without changing app startup behavior."""

import argparse
import asyncio

from fitwhiz.config import get_settings
from fitwhiz.telegram.client import TelegramClient


async def run(command: str) -> None:
    settings = get_settings()
    token, _, secret, base_url = settings.require_telegram(require_base_url=command == "set-webhook")
    client = TelegramClient(token)
    if command == "set-webhook":
        assert base_url is not None
        result = await client.set_webhook(f"{base_url.rstrip('/')}/telegram/webhook", secret)
    else:
        result = await client.webhook_info()
    print(result.get("result", result))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("set-webhook", "info"))
    args = parser.parse_args()
    asyncio.run(run(args.command))


if __name__ == "__main__":
    main()
