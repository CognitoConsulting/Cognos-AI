# Cognos AI

AI-assisted construction site reporting SaaS.

## Product summary

Cognos AI helps small contractors and builder-developers capture daily construction site data through WhatsApp and review it through a dashboard.

The MVP focuses on:

- progress reporting
- manpower reporting
- material received and issued tracking
- image/proof capture
- voice and text input
- project knowledgebase-based validation
- dashboard analytics
- Excel workbook export
- automatic daily WhatsApp summaries

## Repository status

This is the clean MVP repository.

The previous intern-built prototype should be treated as an audit/reference source only. Old prototype code should not be copied into this repository without review.

## Documentation

The MVP planning pack is available in:

```text
docs/mvp-planning
```

Start with:

- `01 MVP Product Brief.md`
- `02 MVP Scope.md`
- `11 Implementation Backlog.md`
- `12 GitHub Branching and Repo Setup.md`

Local development setup:

- `docs/LOCAL_DEVELOPMENT.md`

Temporary Telegram assistant testing:

- `docs/TELEGRAM_TESTING.md`

Assistant regression testing:

- `docs/ASSISTANT_REGRESSION_TESTS.md`

Pilot readiness checks:

- `docs/PILOT_READINESS.md`

Pilot setup pack:

- `docs/PILOT_SETUP.md`

GitHub pull request checks:

- backend compile and assistant parser regression
- frontend production build
- Docker-backed assistant workflow smoke test

Current foundation includes:

- backend health check
- PostgreSQL migration setup
- company setup APIs
- user setup APIs
- project setup APIs
- project-user assignment APIs
- project knowledgebase APIs for units, activities, locations, BOQ items, schedule items, and upload tracking
- project knowledgebase Excel template download and import foundation
- provider-neutral WhatsApp webhook intake and message audit storage
- first rule-based assistant parser foundation
- first construction-aware assistant response foundation with cleaner confirmation and missing-detail prompts
- first assistant parser regression test pack for preserving field-language learnings
- assistant parser tuning for master DPR activity labels, concrete count/dimension follow-ups, and labelled wall/column volume calculations
- first assistant workflow smoke test covering message confirmation, saved reporting records, and material stock update
- first GitHub Actions CI workflow for backend, frontend, parser regression, and assistant workflow smoke checks
- assistant confirmation/missing-information conversation state foundation
- provider-neutral outbound WhatsApp reply logging with generic/test simulated delivery
- temporary Telegram provider adapter foundation for pilot chat testing before WhatsApp API access is finalized
- Telegram image/proof and transcript-ready voice-note testing path for pilot chat testing before WhatsApp API access is finalized
- daily WhatsApp summary foundation with configurable 7 PM local default, preview, manual send, and send audit records
- automatic in-app daily summary scheduler that checks local project time and sends each project summary once per day
- reporting record tables for progress, manpower, materials, stock balances, and media/proof files
- first WhatsApp image/proof capture workflow that stores media URLs/provider references for single-project users
- first WhatsApp image/proof project-selection reply workflow for multi-project users
- first WhatsApp image/proof auto-link workflow for recent progress, manpower, and material entries
- first WhatsApp voice-note capture foundation with transcript-ready assistant processing
- first OpenAI transcription adapter for supported downloadable voice/audio files
- first Meta WhatsApp media-ID URL resolution adapter for inbound media
- first local object-storage-style media persistence for WhatsApp images/proofs and voice notes
- first S3-compatible media storage provider interface for AWS S3 / Cloudflare R2-style storage
- permission-checked media access endpoints for stored project proofs and voice notes
- first assistant confirmed-save workflow for WhatsApp replies like “Yes”, “OK”, or “haan”
- first assistant correction workflow for replies like “change quantity to 60” before final save
- first missing-information follow-up workflow for short replies like “50 bags” after the assistant asks for missing details
- project-selection follow-up when a WhatsApp user belongs to multiple active projects
- first live dashboard reporting views for saved progress, manpower, materials, stock, and media records
- first project-manager analytics cards for progress by area, manpower distribution, stock highlights, and attention items
- demo data seed script for quickly populating a realistic company/project dashboard
- pilot readiness checker for validating company/project setup before field testing
- password-based login foundation with signed bearer tokens for the dashboard
- role-aware API access for company, project, reporting, knowledgebase, and WhatsApp admin routes
- role-aware dashboard navigation, reporting sections, and exports
- first dashboard team-management UI for adding users and assigning them to projects
- dashboard team cleanup controls for deactivating/reactivating users and removing project assignments
- first dashboard project-management UI for creating projects and reviewing project setup
- first dashboard project knowledgebase UI for template downloads, template imports, and upload history
- first dashboard daily summary UI for settings, preview, manual send, and send history
- first dashboard WhatsApp audit UI for inbound/outbound message logs and pilot debugging
- dashboard media action buttons for opening/downloading stored proofs and voice notes
- dashboard image/proof gallery card view for browsing project media with context
- first dashboard WhatsApp provider settings UI for adding and reviewing provider accounts
- first dashboard Telegram identity mapping UI for temporary chat testing before WhatsApp API access is finalized
- first dashboard assistant audit UI for reviewing parse results, missing fields, and conversation states
- tabbed dashboard navigation with project-manager analytics separated from reports and admin tools
- first dashboard assistant sandbox for testing real generic-webhook assistant conversations without WhatsApp credentials
- first company AI settings API and dashboard UI for platform-managed vs company-owned AI mode
- dependency-free Excel workbook export with separate sheets for reporting data
- polished reporting workspace with health indicators, row counts, clearer empty states, and role-aware restricted messages
- backend date-range filters for project reporting APIs used by the dashboard
- backend pagination limits for project reporting APIs, with dashboard requests capped for MVP stability
- dashboard notice explaining the current reporting page size
- dashboard Previous/Next controls for paging through reporting sections
- reporting total-count endpoints and exact dashboard pagination totals
- reporting filters for user, progress activity, manpower trade, material, and proof type

## Planned architecture

- Backend: Python/FastAPI
- Database: PostgreSQL
- Dashboard: modern web frontend
- WhatsApp: provider-flexible adapter, ready for Meta WhatsApp Cloud API or another provider
- Temporary testing channel: Telegram bot adapter, so field-style chat testing can start before WhatsApp webhook approval
- AI: platform-managed keys or company-owned keys
- Media: object storage

## Local development

Copy the environment template:

```bash
cp .env.example .env
```

Start the stack:

```bash
docker compose up --build
```

Then open:

```text
http://localhost:3000
```

Seed demo data:

```bash
python scripts/seed_demo_data.py
```

This creates a demo company, project, users, reporting records, stock balances, and proof images through the backend API.

The seed script also prints a demo owner email and password that can be used on the dashboard login screen.

## Branching

Default branch:

```text
main
```

Feature work should happen on branches such as:

```text
feature/backend-foundation
feature/frontend-foundation
feature/project-knowledgebase
feature/whatsapp-provider-adapter
feature/ai-assistant-parser
feature/assistant-confirmation-workflow
```
