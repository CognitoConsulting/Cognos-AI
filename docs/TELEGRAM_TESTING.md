# Telegram Testing Setup

This guide explains how to test the Cognos AI assistant in a real chat interface while WhatsApp API access is still pending.

Telegram is a temporary testing channel. The long-term product channel is still WhatsApp.

## What this testing setup proves

Use Telegram to test:

- natural site-update messages
- assistant follow-up questions
- confirmation before saving
- corrections before saving
- project knowledgebase validation
- progress/manpower/material parsing
- concrete quantity calculations
- image/proof capture
- voice-note audit with transcript-ready assistant processing

Do not treat Telegram as production-ready yet. The current bridge is for pilot testing while WhatsApp access is pending.

## Current limitations

- Telegram file download needs `TELEGRAM_BOT_TOKEN`
- real voice transcription needs transcription settings and supported downloadable audio
- Telegram webhook security hardening is still future work
- WhatsApp remains the main production target

## Step 1: Create a Telegram bot

In Telegram:

1. Open `BotFather`.
2. Create a new bot.
3. Copy the bot token.

Keep the token private. Do not paste it into GitHub or commit it into the repository.

## Step 2: Configure the local environment

Create or update your local `.env` file:

```text
TELEGRAM_BOT_TOKEN=<your-telegram-bot-token>
```

Then restart the local stack:

```bash
docker compose up --build
```

## Step 3: Create a Telegram provider account in the dashboard

Open the dashboard:

```text
http://localhost:3000
```

Go to:

```text
WhatsApp > Add provider account
```

Use:

```text
Provider: Telegram temporary test
Provider account ID: local-telegram-bot
Phone number ID: local-telegram-bot
Webhook URL: http://localhost:8000/webhooks/telegram/local-telegram-bot
Status: Active
```

The provider account tells Cognos AI which company the Telegram bot belongs to.

## Step 4: Start local Telegram polling

For local development, your machine usually does not have a public HTTPS webhook URL.

Instead of configuring Telegram webhooks, run the local polling script:

```bash
python scripts/poll_telegram.py
```

Optional settings:

```text
COGNOS_API_BASE=http://localhost:8000
TELEGRAM_PROVIDER_ACCOUNT_ID=local-telegram-bot
```

Keep this terminal running while testing.

## Step 5: Ask the site user to message the Telegram bot

Ask the tester to open the bot and send any message, for example:

```text
Hi
```

If the Telegram chat is not mapped yet, Cognos AI will reply with:

```text
Telegram user ID
Telegram chat ID
```

The tester should share those IDs with the company admin.

## Step 6: Map the Telegram chat to a Cognos user

In the dashboard, go to:

```text
WhatsApp > Map Telegram chat to user
```

Select the Cognos user and enter:

```text
Telegram user ID
Telegram chat ID
Display name
Status: Active
```

For private Telegram chats, the user ID and chat ID are usually the same.

You can also find the chat ID in:

```text
WhatsApp > Messaging log
```

Telegram messages show the phone/chat field like:

```text
telegram:777001
```

Use the number after `telegram:` as the Telegram chat ID.

## Step 7: Test assistant messages

After mapping, ask the tester to send realistic site messages.

You can also test the Telegram path from the dashboard without sending a real Telegram message:

1. Open the `Assistant` tab.
2. Choose `Telegram temporary test` as the test channel.
3. Select a user who already has an active Telegram mapping.
4. Send a sample site message.

This uses the same Telegram webhook path as the temporary bot bridge, but from inside the dashboard.

Good test messages:

```text
Tower A slab casting 35 cum completed today
```

```text
3 footings casting done at Tower A size 2x2x.5
```

```text
15 masons and 8 helpers at Tower B today
```

```text
Received 50 bags cement from Ultratech
```

```text
Issued 20 bags cement for Tower A blockwork
```

Expected behavior:

- assistant understands the update
- assistant asks only for missing information
- assistant calculates concrete volume when dimensions are available
- assistant asks for confirmation before saving
- user replies `Yes`, `OK`, or `haan` to save

## Step 8: Test image/proof capture

After mapping the Telegram chat, send a project photo/proof to the bot.

If the user has exactly one active project, Cognos AI should:

- store the image/proof against that project
- link it to the most recent progress, manpower, or material entry when possible
- show it in the Reports media/proof gallery

If the user belongs to multiple active projects, Cognos AI should ask for the project name or code before saving the proof.

## Step 9: Test voice notes

Send a Telegram voice note to the bot.

Current behavior:

- the voice note is stored in the voice-note audit trail
- if a transcript is supplied by a test payload or future provider, the transcript is processed like typed text
- if transcription is not configured or the file cannot be downloaded, Cognos AI asks the user to type the update for now

## Step 10: Review results in the dashboard

Use these dashboard areas:

- Dashboard: summary cards and analytics
- Reports: saved progress, manpower, material, stock, and proof records
- WhatsApp: provider setup, Telegram mappings, message log, and voice/media audit
- Assistant: sandbox and assistant interpretation audit

## Troubleshooting

### The bot receives messages but Cognos AI does not respond

Check:

- `TELEGRAM_BOT_TOKEN` is set
- `python scripts/poll_telegram.py` is running
- provider account ID matches `local-telegram-bot`
- backend is running at `http://localhost:8000`

### The assistant says the Telegram chat is not linked

This means the Telegram chat/user has not been mapped to a Cognos user yet.

Create the mapping in:

```text
WhatsApp > Map Telegram chat to user
```

### Assistant replies are logged but not delivered

This usually means `TELEGRAM_BOT_TOKEN` is missing in the backend environment.

Add it to `.env` and restart:

```bash
docker compose up --build
```

### Image or voice file is logged but not downloaded

For real Telegram files, the backend needs the bot token so it can ask Telegram for the temporary file URL.

Check:

```text
TELEGRAM_BOT_TOKEN=<your-telegram-bot-token>
```

Then restart the backend.

### A duplicate mapping error appears

One Telegram user/chat can map to only one Cognos user.

For now, remove or update the duplicate directly in the database during local testing. A dashboard edit/deactivate flow is future work.
