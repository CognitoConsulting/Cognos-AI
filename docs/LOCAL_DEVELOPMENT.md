# Local Development

## Prerequisites

- Git
- Docker Desktop
- Node.js if running the frontend outside Docker
- Python 3.12 if running the backend outside Docker

## First-time setup

Copy the example environment file:

```bash
cp .env.example .env
```

Start the local stack:

```bash
docker compose up --build
```

## Local URLs

Backend:

```text
http://localhost:8000
```

Backend health check:

```text
http://localhost:8000/health
```

Backend API docs:

```text
http://localhost:8000/docs
```

Frontend dashboard:

```text
http://localhost:3000
```

The dashboard now starts with a local login screen.

After seeding demo data, use the demo owner email printed by the seed script with this password:

```text
Demo12345!
```

After login, the dashboard stores a signed bearer token in the browser and can load:

- companies
- projects
- progress entries
- manpower entries
- material transactions
- material stock balances
- media/proof files

It includes company/project selection, date range filters, summary cards, project-manager analytics cards, reporting health indicators, reporting tables, and Excel workbook export.
The dashboard uses tabs so the main Dashboard stays focused on project-manager/owner summary analytics while detailed reports, admin setup, WhatsApp audit, assistant testing, and settings live in separate areas.
Owner/admin users can also manage daily WhatsApp summary settings, preview the summary text, send it manually, and review send history from the dashboard.
They can also review company-level inbound and outbound WhatsApp message logs for pilot debugging.
The WhatsApp panel also lets owner/admin users add and review provider accounts for local/generic testing or future Meta Cloud API setup.
Owner/admin users can also use the Assistant tab as a temporary sandbox chat tester. The sandbox sends local test messages through the real generic WhatsApp webhook, then shows the assistant reply and audit status.
Owner/admin users can also review assistant parse results, missing fields, and conversation states to debug natural-language WhatsApp workflows.
Owner/admin users can configure company AI mode as platform-managed or company-owned from the Settings section.

This is still a development dashboard. The backend enforces role-aware API access, and the frontend now adapts the visible navigation, analytics, reporting tables, export buttons, empty states, and restricted messages to the signed-in user's role.

Owner/admin users can also use the first team-management panel to:

- create projects
- view selected-project setup details
- download project knowledgebase templates
- upload completed project knowledgebase templates
- view selected-project knowledgebase upload history
- configure daily WhatsApp summary settings
- preview and manually send the selected project's daily summary
- view daily summary send history
- review inbound/outbound WhatsApp message logs
- add and review WhatsApp provider accounts
- test assistant conversations in the dashboard sandbox without real WhatsApp credentials
- review assistant parse results and conversation states
- configure company AI mode and AI insights subscription status
- view company users
- create company users
- deactivate/reactivate company users
- view selected-project assignments
- assign users to the selected project with progress, manpower, material, and dashboard permissions
- remove users from the selected project
- export the selected reporting view as one `.xlsx` workbook with separate accessible sheets

Editing imported knowledgebase records, editing projects, archiving projects, editing user profile details, editing project-assignment permissions, and storing real company-owned AI keys are not implemented yet.

## Seed demo data

After the backend is running, create a realistic demo dataset:

```bash
python scripts/seed_demo_data.py
```

The seed script creates:

- one demo company
- one active project
- owner, project manager, site engineer, and storekeeper users
- project assignments with realistic permissions
- progress entries
- manpower entries
- material received/issued transactions
- material stock balances, including low/negative stock examples
- proof/media file records
- demo passwords for seeded users

The script talks to the backend API at:

```text
http://localhost:8000
```

Override the API URL if needed:

```bash
python scripts/seed_demo_data.py --api-base http://localhost:8000
```

Then open:

```text
http://localhost:3000
```

Use the printed owner email and password `Demo12345!` to sign in.

PostgreSQL:

```text
localhost:5433
```

## Local admin API token

During early development, platform-admin setup APIs still support a simple local token.

Header:

```text
X-Platform-Admin-Token: local-dev-platform-admin-token
```

This is not the final production login system.

It exists so platform admins can safely create companies and initial owner/admin users during pilot setup.

The dashboard login uses:

```text
Authorization: Bearer <signed-login-token>
```

Current backend API permission rules:

- platform admin token can create companies and perform pilot setup
- owner/admin users can manage their company, users, projects, project assignments, and knowledgebase data
- project managers, site engineers, and supervisors can access only assigned projects
- progress APIs require progress permission on the project
- manpower APIs require manpower permission on the project
- material APIs require material permission on the project
- storekeepers can access material records for assigned projects, but not progress or manpower records
- users cannot access another company's data

## Example API calls

Create a company:

```bash
curl -X POST http://localhost:8000/companies \
  -H "Content-Type: application/json" \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token" \
  -d "{\"name\":\"Demo Construction\"}"
```

Create a user:

```bash
curl -X POST http://localhost:8000/companies/<company_id>/users \
  -H "Content-Type: application/json" \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token" \
  -d "{\"name\":\"Site Engineer\",\"phone\":\"+919999999999\",\"email\":\"site@example.com\",\"role\":\"site_engineer\"}"
```

Create a project:

```bash
curl -X POST http://localhost:8000/companies/<company_id>/projects \
  -H "Content-Type: application/json" \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token" \
  -d "{\"name\":\"Green Residency\",\"code\":\"GR-001\",\"location\":\"Pune\"}"
```

Assign a user to a project:

```bash
curl -X POST http://localhost:8000/companies/<company_id>/projects/<project_id>/users \
  -H "Content-Type: application/json" \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token" \
  -d "{\"user_id\":\"<user_id>\",\"role_on_project\":\"site_engineer\",\"can_enter_progress\":true,\"can_enter_manpower\":true,\"can_view_dashboard\":true}"
```

Create a unit:

```bash
curl -X POST http://localhost:8000/companies/<company_id>/units \
  -H "Content-Type: application/json" \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token" \
  -d "{\"name\":\"Square Meter\",\"symbol\":\"sqm\",\"unit_type\":\"area\"}"
```

Create an activity:

```bash
curl -X POST http://localhost:8000/companies/<company_id>/activities \
  -H "Content-Type: application/json" \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token" \
  -d "{\"name\":\"Plastering\",\"category\":\"Finishing\",\"default_unit_id\":\"<unit_id>\"}"
```

Create an activity synonym:

```bash
curl -X POST http://localhost:8000/companies/<company_id>/activities/<activity_id>/synonyms \
  -H "Content-Type: application/json" \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token" \
  -d "{\"synonym\":\"plaster complete hua\",\"language\":\"hinglish\"}"
```

Create a project area:

```bash
curl -X POST http://localhost:8000/companies/<company_id>/projects/<project_id>/locations \
  -H "Content-Type: application/json" \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token" \
  -d "{\"name\":\"Tower A\",\"location_type\":\"tower\"}"
```

Create a project sub-area:

```bash
curl -X POST http://localhost:8000/companies/<company_id>/projects/<project_id>/locations \
  -H "Content-Type: application/json" \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token" \
  -d "{\"name\":\"Floor 2\",\"location_type\":\"floor\",\"parent_location_id\":\"<area_id>\"}"
```

Create a BOQ/material item:

```bash
curl -X POST http://localhost:8000/companies/<company_id>/projects/<project_id>/boq-items \
  -H "Content-Type: application/json" \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token" \
  -d "{\"item_code\":\"PL-001\",\"item_description\":\"Internal plastering\",\"planned_quantity\":500,\"unit_id\":\"<unit_id>\",\"material_name\":\"Cement\",\"activity_id\":\"<activity_id>\"}"
```

Create a schedule item:

```bash
curl -X POST http://localhost:8000/companies/<company_id>/projects/<project_id>/schedule-items \
  -H "Content-Type: application/json" \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token" \
  -d "{\"activity_id\":\"<activity_id>\",\"activity_name\":\"Plastering\",\"planned_start_date\":\"2026-07-20\",\"planned_end_date\":\"2026-07-25\",\"area_id\":\"<area_id>\",\"sub_area_id\":\"<sub_area_id>\",\"planned_quantity\":100,\"unit_id\":\"<unit_id>\"}"
```

Create a knowledge upload tracking record:

```bash
curl -X POST http://localhost:8000/companies/<company_id>/projects/<project_id>/knowledge-uploads \
  -H "Content-Type: application/json" \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token" \
  -d "{\"upload_type\":\"boq\",\"file_name\":\"boq-template.xlsx\",\"uploaded_by\":\"<user_id>\",\"status\":\"imported\"}"
```

Download a sample template:

```bash
curl -L http://localhost:8000/companies/<company_id>/knowledgebase/templates/boq \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token" \
  -o boq_template.xlsx
```

Supported template types:

- `units`
- `activities`
- `locations`
- `boq`
- `schedule`

Upload and import a completed template:

```bash
curl -X POST http://localhost:8000/companies/<company_id>/projects/<project_id>/knowledge-uploads/import \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token" \
  -F "upload_type=boq" \
  -F "uploaded_by=<user_id>" \
  -F "file=@boq_template.xlsx"
```

Import behavior:

- validates required columns
- imports valid rows
- skips duplicate known records where possible
- records failed uploads with readable errors
- stores upload history in `project_knowledge_uploads`

## WhatsApp provider adapter examples

Create a WhatsApp provider account:

```bash
curl -X POST http://localhost:8000/companies/<company_id>/whatsapp/provider-accounts \
  -H "Content-Type: application/json" \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token" \
  -d "{\"provider_name\":\"generic\",\"provider_account_id\":\"local-test-account\",\"phone_number_id\":\"local-test-number\"}"
```

Send a generic test webhook:

```bash
curl -X POST http://localhost:8000/webhooks/whatsapp/generic \
  -H "Content-Type: application/json" \
  -d @docs/examples/whatsapp-generic-message.json
```

Send a generic image/proof webhook:

```bash
curl -X POST http://localhost:8000/webhooks/whatsapp/generic \
  -H "Content-Type: application/json" \
  -d @docs/examples/whatsapp-generic-image.json
```

If the sender belongs to exactly one active project, the image/proof payload is stored in `media_files` and appears in the dashboard media/proof table.

If the sender recently saved a progress, manpower, or material entry in that project, the image/proof is automatically linked to the latest entry from the same user within 30 minutes. Material entries also move to `attached` proof status.

If the sender has multiple active projects, the system records the WhatsApp message but asks for project context instead of guessing. The user can then reply with the project name or code:

```bash
curl -X POST http://localhost:8000/webhooks/whatsapp/generic \
  -H "Content-Type: application/json" \
  -d "{\"message_id\":\"image-proof-project-001\",\"phone\":\"+919999999999\",\"message_text\":\"GR-001\",\"provider_account_id\":\"local-test-account\"}"
```

If the project reply matches one active project available to that user, the pending image/proof is stored in `media_files` and can also auto-link to that user's latest recent saved entry in the selected project.

If you run the same webhook test repeatedly, change the `message_id` in the sample file.

The system treats repeated provider message IDs as duplicates, which is intentional.

Send a generic voice-note webhook with a test transcript:

```bash
curl -X POST http://localhost:8000/webhooks/whatsapp/generic \
  -H "Content-Type: application/json" \
  -d @docs/examples/whatsapp-generic-voice-with-transcript.json
```

This stores a `voice_notes` audit record. Because the sample includes a transcript, the assistant processes the transcript exactly like typed text.

If a voice/audio payload does not include a transcript, the backend still stores the voice note. When OpenAI transcription is enabled and the audio file is downloadable in a supported format, the backend can transcribe it and process the transcript like typed text.

Local OpenAI transcription settings:

```bash
VOICE_TRANSCRIPTION_ENABLED=true
VOICE_TRANSCRIPTION_PROVIDER=openai
OPENAI_API_KEY=<platform-managed-openai-key>
OPENAI_TRANSCRIPTION_MODEL=gpt-4o-mini-transcribe
```

For Meta WhatsApp Cloud API media-ID lookup:

```bash
META_WHATSAPP_ACCESS_TOKEN=<meta-whatsapp-cloud-api-token>
META_GRAPH_API_VERSION=v23.0
```

For account-specific local testing, you can also set:

```bash
META_WHATSAPP_ACCESS_TOKEN_<PHONE_NUMBER_ID_OR_PROVIDER_ACCOUNT_ID>=<meta-whatsapp-cloud-api-token>
```

For company-owned AI mode, do not store raw keys in the database. For local/pilot testing, set:

```bash
COGNOS_COMPANY_OPENAI_API_KEY_<COMPANY_ID_WITH_HYPHENS_REPLACED_BY_UNDERSCORES>=<company-owned-openai-key>
```

The adapter supports OpenAI file-transcription formats such as flac, mp3, mp4, mpeg, mpga, m4a, ogg, wav, and webm.

For Meta payloads that include only a media ID, the backend can resolve the media ID into a short-lived URL before transcription. The resolved URL is treated as runtime-only and is not stored permanently in the audit payload.

Local media storage settings:

```bash
MEDIA_STORAGE_PROVIDER=local_filesystem
MEDIA_STORAGE_LOCAL_ROOT=media
MEDIA_STORAGE_MAX_BYTES=104857600
```

The local Docker setup mounts `./media` into the backend container so downloaded WhatsApp images/proofs and voice files survive backend restarts during development. The database stores `storage://local/...` references, not temporary Meta URLs.

S3-compatible storage settings for AWS S3, Cloudflare R2, or similar providers:

```bash
MEDIA_STORAGE_PROVIDER=s3_compatible
MEDIA_STORAGE_S3_BUCKET=<bucket-name>
MEDIA_STORAGE_S3_REGION=<region>
MEDIA_STORAGE_S3_ENDPOINT_URL=<optional-r2-or-custom-endpoint>
MEDIA_STORAGE_S3_PUBLIC_BASE_URL=<optional-public-cdn-base-url>
MEDIA_STORAGE_S3_PREFIX=<optional-key-prefix>
MEDIA_STORAGE_S3_ACCESS_KEY_ID=<access-key-id>
MEDIA_STORAGE_S3_SECRET_ACCESS_KEY=<secret-access-key>
MEDIA_STORAGE_S3_PRESIGNED_URL_TTL_SECONDS=600
```

Use `MEDIA_STORAGE_S3_ENDPOINT_URL` for Cloudflare R2 or any non-AWS S3-compatible provider. Leave it empty for standard AWS S3.

Open a stored project image/proof through the permission-checked backend endpoint:

```bash
curl -L http://localhost:8000/companies/<company_id>/projects/<project_id>/reporting/media-files/<media_file_id>/access \
  -H "Authorization: Bearer <user_token>" \
  --output proof-file
```

List stored voice notes:

```bash
curl http://localhost:8000/companies/<company_id>/whatsapp/voice-notes \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token"
```

Open a stored voice note:

```bash
curl -L http://localhost:8000/companies/<company_id>/whatsapp/voice-notes/<voice_note_id>/access \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token" \
  --output voice-note
```

Send a Meta-style test webhook:

```bash
curl -X POST http://localhost:8000/webhooks/whatsapp/meta_cloud_api \
  -H "Content-Type: application/json" \
  -d @docs/examples/whatsapp-meta-text-message.json
```

List stored WhatsApp messages:

```bash
curl http://localhost:8000/companies/<company_id>/whatsapp/messages \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token"
```

Send a manual outbound test reply:

```bash
curl -X POST http://localhost:8000/companies/<company_id>/whatsapp/outbound-messages \
  -H "Content-Type: application/json" \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token" \
  -d @docs/examples/whatsapp-outbound-message.json
```

Current behavior:

- normalizes provider payloads
- identifies active users by phone number if already created
- requires WhatsApp phone numbers to be unique across the platform
- stores inbound messages for audit
- stores inbound voice/audio submissions in `voice_notes`
- processes provider-supplied voice transcripts through the same assistant workflow as typed messages
- marks messages from unknown numbers as `unknown_user`
- creates a first assistant parser result
- creates an assistant conversation state for confirmation, missing information, or professional redirect
- logs outbound assistant replies in `whatsapp_messages`
- simulates outbound delivery for `generic` and `test` providers
- queues outbound messages for real providers until Meta/provider credentials are configured

Send a manpower test webhook:

```bash
curl -X POST http://localhost:8000/webhooks/whatsapp/generic \
  -H "Content-Type: application/json" \
  -d @docs/examples/whatsapp-manpower.json
```

Send a material received test webhook:

```bash
curl -X POST http://localhost:8000/webhooks/whatsapp/generic \
  -H "Content-Type: application/json" \
  -d @docs/examples/whatsapp-material-received.json
```

List assistant parse results:

```bash
curl http://localhost:8000/companies/<company_id>/assistant/parse-results \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token"
```

List assistant conversation states:

```bash
curl http://localhost:8000/companies/<company_id>/assistant/conversation-states \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token"
```

Conversation states show what the assistant would do next:

- `awaiting_confirmation`: the entry looks complete and should be confirmed before saving
- `awaiting_missing_information`: the assistant needs missing details
- `redirected`: the message was irrelevant/offensive and should be handled professionally

## Reporting record API examples

Create a progress entry:

```bash
curl -X POST http://localhost:8000/companies/<company_id>/projects/<project_id>/reporting/progress-entries \
  -H "Content-Type: application/json" \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token" \
  -d "{\"activity_name\":\"Plastering\",\"quantity\":50,\"unit_symbol\":\"sqm\",\"location_text\":\"Tower A Floor 2\",\"work_date\":\"2026-07-17\",\"status\":\"confirmed\"}"
```

Create a manpower entry:

```bash
curl -X POST http://localhost:8000/companies/<company_id>/projects/<project_id>/reporting/manpower-entries \
  -H "Content-Type: application/json" \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token" \
  -d "{\"trade_name\":\"mason\",\"worker_count\":10,\"location_text\":\"Tower A\",\"work_date\":\"2026-07-17\",\"status\":\"confirmed\"}"
```

Create a material transaction:

```bash
curl -X POST http://localhost:8000/companies/<company_id>/projects/<project_id>/reporting/material-transactions \
  -H "Content-Type: application/json" \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token" \
  -d "{\"transaction_type\":\"received\",\"material_name\":\"cement\",\"quantity\":100,\"unit_symbol\":\"bags\",\"transaction_date\":\"2026-07-17\",\"proof_status\":\"not_attached\"}"
```

List records:

```bash
curl http://localhost:8000/companies/<company_id>/projects/<project_id>/reporting/progress-entries \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token"
```

List records for a date range:

```bash
curl "http://localhost:8000/companies/<company_id>/projects/<project_id>/reporting/progress-entries?from_date=2026-07-01&to_date=2026-07-31&limit=100&offset=0" \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token"
```

The same `from_date` and `to_date` query parameters are supported by progress, manpower, material transaction, and media/proof list endpoints. Reporting list endpoints also support `limit` and `offset`; the default page size is 500 records and the maximum page size is 1,000 records. Material stock balances are not date-filtered because they represent the current stock position, but they still support `limit`, `offset`, and `material_name`.

Extra reporting filters are available where they make business sense:

- progress entries: `entered_by`, `activity_name`
- manpower entries: `entered_by`, `trade_name`
- material transactions: `entered_by`, `material_name`
- material stock balances: `material_name`
- media/proof files: `uploaded_by`, `media_type`

Get the total count for a paged reporting section:

```bash
curl "http://localhost:8000/companies/<company_id>/projects/<project_id>/reporting/progress-entries/count?from_date=2026-07-01&to_date=2026-07-31" \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token"
```

The reporting APIs are still foundation APIs.
They are now connected to the first assistant confirmation-save workflow.
Dashboard reporting tables, analytics, pagination totals, and Excel export use the selected dashboard filters.

## Assistant confirmation-save example

For a WhatsApp user assigned to exactly one active project:

1. Send a normal update:

```bash
curl -X POST http://localhost:8000/webhooks/whatsapp/generic \
  -H "Content-Type: application/json" \
  -d "{\"message_id\":\"progress-test-001\",\"phone\":\"+919999999999\",\"message_text\":\"Aaj Tower A Floor 2 me 50 sqm plaster complete hua\",\"provider_account_id\":\"local-test-account\"}"
```

2. Optionally send a correction before saving:

```bash
curl -X POST http://localhost:8000/webhooks/whatsapp/generic \
  -H "Content-Type: application/json" \
  -d "{\"message_id\":\"progress-correct-001\",\"phone\":\"+919999999999\",\"message_text\":\"change quantity to 60 sqm\",\"provider_account_id\":\"local-test-account\"}"
```

The assistant should update the pending confirmation and ask the user to confirm again.

3. Send a confirmation reply:

```bash
curl -X POST http://localhost:8000/webhooks/whatsapp/generic \
  -H "Content-Type: application/json" \
  -d "{\"message_id\":\"progress-confirm-001\",\"phone\":\"+919999999999\",\"message_text\":\"Yes\",\"provider_account_id\":\"local-test-account\"}"
```

The second message should save the pending update into the correct reporting table.
It also logs an outbound assistant reply such as "Saved. I have recorded this update."

Supported simple confirmation replies include:

- `Yes`
- `OK`
- `haan`
- `sahi hai`

Supported early correction replies include simple quantity, unit, location, activity, material, and manpower-trade changes such as `change quantity to 60`, `unit is bags`, or `mason to 5`.

## Assistant concrete quantity example

The assistant can treat casting/pouring as concrete work and calculate volume when dimensions are provided.

Example complete message:

```bash
curl -X POST http://localhost:8000/webhooks/whatsapp/generic \
  -H "Content-Type: application/json" \
  -d "{\"message_id\":\"concrete-volume-001\",\"phone\":\"+919999999999\",\"message_text\":\"3 footings casting done at Tower A size 2m x 2m x 0.45m\",\"provider_account_id\":\"local-test-account\"}"
```

Expected assistant interpretation:

- progress activity: footing casting
- recorded quantity: 3 nos
- calculated concrete volume: 5.4 cum
- calculation: 3 x 2m x 2m x 0.45m

Example missing-dimensions flow:

```bash
curl -X POST http://localhost:8000/webhooks/whatsapp/generic \
  -H "Content-Type: application/json" \
  -d "{\"message_id\":\"concrete-missing-001\",\"phone\":\"+919999999999\",\"message_text\":\"3 footings casting done at Tower A\",\"provider_account_id\":\"local-test-account\"}"
```

The assistant should ask for dimensions. Then reply:

```bash
curl -X POST http://localhost:8000/webhooks/whatsapp/generic \
  -H "Content-Type: application/json" \
  -d "{\"message_id\":\"concrete-missing-002\",\"phone\":\"+919999999999\",\"message_text\":\"2m x 2m x 0.45m\",\"provider_account_id\":\"local-test-account\"}"
```

The assistant should complete the pending draft, calculate the volume, and ask for confirmation.

## Assistant missing-information follow-up example

If the first WhatsApp update is incomplete, the assistant asks only for what is missing.

1. Send an incomplete update:

```bash
curl -X POST http://localhost:8000/webhooks/whatsapp/generic \
  -H "Content-Type: application/json" \
  -d "{\"message_id\":\"material-missing-001\",\"phone\":\"+919999999999\",\"message_text\":\"cement received\",\"provider_account_id\":\"local-test-account\"}"
```

2. Reply with only the missing quantity and unit:

```bash
curl -X POST http://localhost:8000/webhooks/whatsapp/generic \
  -H "Content-Type: application/json" \
  -d "{\"message_id\":\"material-missing-002\",\"phone\":\"+919999999999\",\"message_text\":\"50 bags\",\"provider_account_id\":\"local-test-account\"}"
```

The assistant should complete the pending material received draft and ask for confirmation.

3. Confirm:

```bash
curl -X POST http://localhost:8000/webhooks/whatsapp/generic \
  -H "Content-Type: application/json" \
  -d "{\"message_id\":\"material-missing-003\",\"phone\":\"+919999999999\",\"message_text\":\"Yes\",\"provider_account_id\":\"local-test-account\"}"
```

Supported missing-information replies include simple quantity/unit, location, material, activity, manpower-trade details, and concrete dimensions such as `2m x 2m x 0.45m`.

If the user belongs to multiple possible projects, the system will not guess.
It marks the conversation as needing project selection.
The next message from the same user can be the project name or project code, for example:

```bash
curl -X POST http://localhost:8000/webhooks/whatsapp/generic \
  -H "Content-Type: application/json" \
  -d "{\"message_id\":\"project-select-001\",\"phone\":\"+919999999999\",\"message_text\":\"GR-001\",\"provider_account_id\":\"local-test-account\"}"
```

If the project matches one active project available to that user, the pending update is saved.
If it matches none or more than one, the system keeps waiting for a clearer project selection.

The save step also checks project permissions:

- progress requires `can_enter_progress`
- manpower requires `can_enter_manpower`
- material received/issued requires `can_enter_materials`

## Daily WhatsApp summary examples

Daily summaries are configured per project.
The default foundation setting is enabled at 7:00 PM in the project's local timezone.

Get or create daily summary settings:

```bash
curl http://localhost:8000/companies/<company_id>/projects/<project_id>/daily-summary/settings \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token"
```

Update daily summary settings:

```bash
curl -X PUT http://localhost:8000/companies/<company_id>/projects/<project_id>/daily-summary/settings \
  -H "Content-Type: application/json" \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token" \
  -d @docs/examples/daily-summary-settings.json
```

Preview a summary before sending:

```bash
curl "http://localhost:8000/companies/<company_id>/projects/<project_id>/daily-summary/preview?summary_date=2026-07-17" \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token"
```

Send the summary now:

```bash
curl -X POST http://localhost:8000/companies/<company_id>/projects/<project_id>/daily-summary/send-now \
  -H "Content-Type: application/json" \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token" \
  -d @docs/examples/daily-summary-send-now.json
```

List summary send history:

```bash
curl http://localhost:8000/companies/<company_id>/projects/<project_id>/daily-summary/messages \
  -H "X-Platform-Admin-Token: local-dev-platform-admin-token"
```

Current foundation behavior:

- builds summary text from progress, manpower, materials, proof/images, and low-stock records
- sends to active project users with dashboard access and WhatsApp phone numbers
- logs one `daily_summary_messages` row per recipient
- logs the underlying outbound WhatsApp message through the provider-neutral outbound foundation
- simulates delivery for `generic` and `test` providers
- includes an automatic in-app scheduler when `DAILY_SUMMARY_SCHEDULER_ENABLED=true`
- checks due summaries every `DAILY_SUMMARY_SCHEDULER_INTERVAL_SECONDS`
- creates default 7:00 PM local settings for active projects that do not have settings yet
- avoids sending the same project summary more than once for the same local project date

## Database migrations

Migrations run automatically when the backend container starts.

To run migrations manually inside the backend container:

```bash
docker compose exec backend alembic upgrade head
```

## Important safety rule

Never commit real credentials.

Use `.env` locally and keep `.env.example` as the safe template.
