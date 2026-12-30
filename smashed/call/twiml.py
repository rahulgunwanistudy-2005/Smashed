"""The TwiML that connects a call.

https://www.twilio.com/docs/voice/twiml/connect/conversationrelay
"""

from xml.etree.ElementTree import Element, SubElement, tostring

from smashed.config import Settings
from smashed.core.case import Case


def connect(settings: Settings, case: Case, call_id: str, *, record: bool) -> str:
    origin = settings.public_origin.rstrip("/")
    response = Element("Response")
    if record:
        # do-not-trim keeps the recording in step with our clock. The default would not.
        SubElement(
            SubElement(response, "Start"),
            "Recording",
            channels="dual",
            trim="do-not-trim",
            recordingStatusCallback=f"{origin}/twilio/recording",
            recordingStatusCallbackEvent="completed",
        )
    relay = SubElement(
        SubElement(response, "Connect", action=f"{origin}/twilio/ended"),
        "ConversationRelay",
        url=origin.replace("http", "ws", 1) + "/twilio/relay",
        language="en-US",
        ttsProvider="ElevenLabs",
        voice=settings.inspector_voice,
        transcriptionProvider="Deepgram",
        speechModel="nova-3-general",
        hints=",".join(case.hints),
        interruptible="speech",
        interruptSensitivity="medium",
        ignoreBackchannel="true",
        echoPromptFiltering="true",
        turnDetection="true",
        turnMinSilence="500",
        speechTimeout="2500",
        events="speaker-events tokens-played config-updated",
        applicationReconnect="true",
    )
    backup = SubElement(relay, "Failover")
    SubElement(
        backup,
        "Language",
        code="en-US",
        ttsProvider="Google",
        voice=settings.ruth_backup_voice,
        transcriptionProvider="Google",
        speechModel="telephony",
    )
    SubElement(relay, "Parameter", name="call", value=call_id)
    return _xml(response)


def refuse(reason: str) -> str:
    """Say why, kindly, and hang up. Uses plain speech so it works even when little else does."""
    response = Element("Response")
    SubElement(response, "Say", voice="Google.en-US-Neural2-F").text = reason
    SubElement(response, "Hangup")
    return _xml(response)


def goodbye() -> str:
    response = Element("Response")
    SubElement(response, "Hangup")
    return _xml(response)


def _xml(response: Element) -> str:
    return '<?xml version="1.0" encoding="UTF-8"?>' + tostring(response, encoding="unicode")
