# Twilio features we use

Checked against the live docs on 31 December 2026. None of this has been tried on a live call yet.

| Feature | Its job here | What the docs say | Source |
|---|---|---|---|
| Conversation Relay | Speech, voice and interruptions for the whole call | Text over a WebSocket. Not available on trial accounts | [TwiML](https://www.twilio.com/docs/voice/twiml/connect/conversationrelay) |
| ElevenLabs v4 audio tags | Ruth hesitates, whispers and grows surer | Tags such as `[whispering]` go inside the text. No closing or reset tag. The effect fades over a long reply | [Voices](https://www.twilio.com/docs/voice/conversationrelay/voice-configuration) |
| Mid-call voice change | The inspector opens the case and delivers the reveal | A `config` message changes the voice for the next text we send. Send it between replies | [Config](https://www.twilio.com/docs/voice/conversationrelay/dynamic-configuration) |
| Turn Detection | Lets the player think | `turnMinSilence` 100 to 2000 ms, `speechTimeout` at least 300 ms longer. Can change mid-call | [Turn detection](https://www.twilio.com/docs/voice/conversationrelay/turn-detection) |
| Interrupt message | Ruth remembers only what she got to say | `utteranceUntilInterrupt` holds the words played | [Messages](https://www.twilio.com/docs/voice/conversationrelay/websocket-messages) |
| Automatic reconnect | The call survives a server restart | Buffers up to 10 s or 500 events, then sends `setup` with `connectionType: reconnect` | [Best practices](https://www.twilio.com/docs/voice/conversationrelay/best-practices) |
| Provider failover | The call survives a speech outage | Set once in TwiML. Name the backup voice ourselves, so Ruth does not become a man | [Failover](https://www.twilio.com/docs/voice/conversationrelay/provider-failover) |
| Call recording | Plays the caller's own question in the reveal | `<Start><Recording>` before `<Connect>`. Ready only after the call | [Recording](https://www.twilio.com/docs/voice/twiml/recording) |
| Voice JavaScript SDK | Play from the browser | Needs an API key and a TwiML app | [Tutorial](https://www.twilio.com/en-us/blog/developers/tutorials/product/voice-ai-conversationrelay-twilio-voice-sdk) |

## Traps we found

- **Recording trims silence by default.** That shifts every timestamp, and the reveal would play the wrong moment. Use `trim="do-not-trim"`.
- **`record: true` is ignored** with Conversation Relay, with no error. Only `<Start><Recording>` works ([Twilio's note](https://github.com/twilio/ai/blob/main/skills/twilio/twilio-call-recordings/SKILL.md)).
- **Audio tags are part of the text.** Strip them before checking, showing or storing what Ruth said.
- **Silence is never reported.** We run our own timer from the moment she stops speaking.
- **Ten bad messages in a row** close the connection.
- **WebSocket signatures** may need a trailing `/` on the URL to validate ([security notes](https://www.twilio.com/docs/usage/security)).
- **Our own close ends the call.** Only an unexpected drop reconnects.

## To confirm on the first live call

1. Whether `utteranceUntilInterrupt` includes audio tags.
2. The exact shape of `tokens-played` and `speaker-events`. The docs name them but show no example.
3. The gap when the voice changes from Ruth to the inspector.
4. How far a caller's sentence in the recording sits from our own timestamps.
5. Whether an individual account from India can buy a US number. The docs say US numbers need [no compliance registration](https://www.twilio.com/docs/numbers-and-senders/phone-number-senders), but one entrant was asked for ID first.
