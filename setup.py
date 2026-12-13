
"""
One-time login. Run in YOUR terminal, never paste code anywhere else.
"""

import os
import asyncio
from dotenv import load_dotenv

load_dotenv()

try:
    from telethon import TelegramClient
except ImportError:
    raise SystemExit("Run: pip install -r requirements.txt first")


API_ID = int(os.getenv("TG_API_ID", "0") or "0")
API_HASH = os.getenv("TG_API_HASH", "")
PHONE = os.getenv("TG_PHONE", "")

if not API_ID or not API_HASH or not PHONE:
    raise SystemExit(
        "Fill TG_API_ID / TG_API_HASH / TG_PHONE "
        "in .env first (see .env.example)"
    )


os.makedirs("secrets", exist_ok=True)
os.makedirs("workspace", exist_ok=True)
os.makedirs("logs", exist_ok=True)


async def main():
    client = TelegramClient(
        "secrets/tg",
        API_ID,
        API_HASH
    )

    try:
        print("Logging in... check your Telegram app for the code.")

        await client.start(
            phone=PHONE,
            code_callback=lambda: input(
                "Enter Telegram login code: "
            )
        )

        me = await client.get_me()

        print(
            f"Logged in as: "
            f"{getattr(me, 'username', None) or me.first_name} "
            f"id={me.id}"
        )

        print("OK: secrets/tg.session created.")
        print("Never share this file.")

    finally:
        await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
