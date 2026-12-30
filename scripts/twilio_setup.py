"""Point an existing Twilio account and number at this server.

    uv run python scripts/twilio_setup.py

Reads .env. Creates or updates one TwiML app and one usage trigger, and sets the webhooks on
the number in TWILIO_PHONE_NUMBER. It never buys a number or adds money. Safe to run again.
"""

import sys

from twilio.rest import Client

from smashed.config import get_settings

NAME = "You Smashed It"
DAILY_LIMIT = "5"
"""US dollars in one day before the line stops taking calls."""


def main() -> None:
    settings = get_settings()
    origin = settings.public_origin.rstrip("/")
    if not origin.startswith("https://"):
        sys.exit("PUBLIC_ORIGIN must be the https address Twilio can reach.")
    if not (settings.twilio_account_sid and settings.live and settings.twilio_phone_number):
        sys.exit("Set TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN and TWILIO_PHONE_NUMBER in .env.")
    client = Client(settings.twilio_account_sid, settings.twilio_auth_token.get_secret_value())
    voice = f"{origin}/twilio/voice"

    apps = client.applications.list(friendly_name=NAME)
    if apps:
        app = apps[0].update(voice_url=voice, voice_method="POST")
    else:
        app = client.applications.create(friendly_name=NAME, voice_url=voice, voice_method="POST")
    print(f"TwiML app: {app.sid}")
    if settings.twilio_twiml_app_sid != app.sid:
        print(f"  Put this in .env: TWILIO_TWIML_APP_SID={app.sid}")

    numbers = client.incoming_phone_numbers.list(phone_number=settings.twilio_phone_number)
    if not numbers:
        sys.exit(f"{settings.twilio_phone_number} is not on this account.")
    numbers[0].update(voice_url=voice, voice_method="POST")
    print(f"{settings.twilio_phone_number} now rings {voice}")

    triggers = [t for t in client.usage.triggers.list() if t.friendly_name == NAME]
    if triggers:
        triggers[0].update(callback_url=f"{origin}/twilio/usage", callback_method="POST")
    else:
        client.usage.triggers.create(
            friendly_name=NAME,
            callback_url=f"{origin}/twilio/usage",
            callback_method="POST",
            usage_category="totalprice",
            trigger_by="price",
            trigger_value=DAILY_LIMIT,
            recurring="daily",
        )
    print(f"The line stops taking calls after ${DAILY_LIMIT} in a day.")


if __name__ == "__main__":
    main()
