import os
import logging
from dotenv import load_dotenv

load_dotenv()
log = logging.getLogger(__name__)


def send_whatsapp_alert(message):
    try:
        from twilio.rest import Client
        client = Client(
            os.getenv("TWILIO_ACCOUNT_SID"),
            os.getenv("TWILIO_AUTH_TOKEN")
        )
        msg = client.messages.create(
            body=message,
            from_=os.getenv("TWILIO_WHATSAPP_FROM"),
            to=os.getenv("YOUR_WHATSAPP_NUMBER")
        )
        log.info(f"✅ WhatsApp alert sent! SID: {msg.sid}")
        print("✅ WhatsApp alert sent!")
    except Exception as e:
        log.error(f"WhatsApp alert failed: {e}")


def send_email_alert(subject, body):
    # Email disabled — using WhatsApp only
    log.info("📧 Email skipped — WhatsApp only mode")
    pass


def test_alerts():
    test_msg = (
        "🏰 TEST — Disney Deal Hunter\n\n"
        "✅ Agent is set up correctly!\n"
        "Will alert you when a deal is found.\n\n"
        "✈️ Watching: YYC → MCO\n"
        "⏰ Checking every 8 hours"
    )
    print("Sending test WhatsApp...")
    send_whatsapp_alert(test_msg)
    print("Done! Check your phone.")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    test_alerts()
