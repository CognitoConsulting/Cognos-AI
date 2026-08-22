# Pilot Setup Pack

This is the practical setup pack for preparing one real Cognos AI pilot.

The goal is to avoid a messy ground test. Before site users start sending updates, the company, project, team, knowledgebase, chat channel, dashboard, and daily summary should all be ready.

## Recommended pilot shape

Start small:

- 1 company
- 1 live project
- 1 owner or company admin
- 1 project manager
- 1 site engineer or supervisor
- 1 storekeeper if material tracking is part of the test
- 5 to 7 days of controlled usage

Do not start with every project and every team member. The first pilot should prove the workflow, not stress the whole organization.

## Step 1: Create the company

Create the company from the platform/admin setup path.

Minimum company data:

- company name
- active status
- AI mode: platform-managed for the first pilot unless there is a strong reason to use company-owned keys
- AI insights subscription: enabled only if AI insight cards are being tested

## Step 2: Create the first project

Minimum project data:

- project name
- project code
- location
- active status
- start date
- planned end date
- timezone

Use a short project code that site users can type easily, for example `TOWER-A` or `SITE-01`.

## Step 3: Add users

Minimum users:

- owner/admin: can manage setup and view dashboard
- project manager: can view dashboard and review reports
- site engineer/supervisor: can enter progress and manpower
- storekeeper: can enter material received and issued

Recommended permissions:

| Role | Progress | Manpower | Materials | Dashboard |
|---|---:|---:|---:|---:|
| Owner/Admin | Yes | Yes | Yes | Yes |
| Project Manager | Optional | Optional | Optional | Yes |
| Site Engineer | Yes | Yes | Optional | Optional |
| Supervisor | Yes | Yes | Optional | Optional |
| Storekeeper | No | No | Yes | Optional |

Use the Team tab to deactivate wrong users or remove wrong project assignments. This keeps historical records safe while cleaning up pilot setup mistakes.

## Step 4: Upload project knowledgebase

Upload as much real project data as possible before testing.

Minimum recommended uploads:

- units
- activities
- areas and sub-areas
- BOQ/material list
- schedule

Useful activity synonyms to include:

- casting, concreting, concrete pour, RCC pour
- footing casting, foundation casting
- column casting, column concreting
- wall casting, RCC wall, shear wall, retaining wall
- slab casting, slab pour
- shuttering, centering, formwork
- steel fixing, rebar fixing, TMT placement
- plastering, wall plaster
- floor tiling, vitrified tiles
- DB fixing, panel board installation

This knowledgebase helps the assistant validate whether a user’s activity, location, unit, or material exists for the project.

## Step 5: Configure the temporary chat channel

Until WhatsApp API access is final, use Telegram for field-style testing.

Minimum Telegram setup:

- Telegram bot token configured in the backend environment
- Telegram provider account created in the dashboard
- Telegram chat/user IDs mapped to Cognos users
- polling script running locally, or Telegram webhook configured in a hosted environment

Telegram currently supports:

- text updates
- image/proof capture
- voice-note audit
- transcript-ready voice processing

WhatsApp remains the target production channel.

## Step 6: Configure daily summary

For the first pilot:

- keep daily summary enabled
- default send time: 7:00 PM local project time
- recipients: project users with dashboard access

Send one manual preview before the pilot starts so the owner/project manager understands what will arrive.

## Step 7: Run readiness checks

Run:

```bash
python scripts/check_pilot_readiness.py \
  --company-id <company-id> \
  --project-id <project-id> \
  --login-identifier <owner-or-admin-email-or-phone> \
  --password <password> \
  --require-provider \
  --require-knowledgebase
```

Fix all `FAIL` items before the pilot.

Review all `WARN` items before involving site users.

## Step 8: Run controlled assistant tests

Before real site users test, send these messages through the Assistant Sandbox or Telegram:

```text
Tower A slab casting 35 cum completed today
```

```text
3 footings casting done at Tower A size 2x2x.5
```

```text
Column casting 4 nos done at Tower A
```

Expected: assistant asks for dimensions.

```text
4 columns cast at Tower A L=0.3 B=0.45 H=3
```

Expected: assistant calculates concrete volume.

```text
2 walls casting done at Tower A length 4m height 3m thickness .15m
```

Expected: assistant calculates concrete volume.

```text
15 masons and 8 helpers at Tower B today
```

```text
Received 50 bags cement from Ultratech
```

```text
Issued 20 bags cement for Tower A blockwork
```

After each valid interpretation, reply:

```text
Yes
```

Then confirm the records appear in the dashboard.

## Step 9: Confirm dashboard review

The owner/project manager should confirm:

- dashboard loads
- project can be selected
- date range filters work
- progress entries are visible
- manpower entries are visible
- material received/issued entries are visible
- material stock is visible
- image/proof gallery is visible
- Excel export works
- daily summary preview is understandable

## Step 10: Run the first ground test

Recommended first-day test:

- one site engineer sends progress
- one site engineer sends manpower
- one storekeeper sends material received or issued
- one user sends a proof image
- one user sends a voice note or transcript test
- owner/project manager reviews dashboard
- daily summary is sent or manually triggered

## Success criteria

The pilot is ready to expand only if:

- site users can send updates without special commands
- assistant asks only for missing information
- concrete counts and dimensions are handled correctly
- records save only after confirmation
- dashboard data matches what users submitted
- Excel export is usable
- project manager understands daily summary
- setup mistakes can be corrected without database access
