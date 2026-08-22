# Pilot Readiness Runbook

This runbook explains how to check whether a company/project is ready for a real pilot.

The goal is simple: before testing with site users, confirm that the basic setup is not broken.

Use this after completing the setup steps in `docs/PILOT_SETUP.md`.

## What the readiness check covers

The checker verifies:

- backend is reachable
- owner/admin login works
- company is active
- project exists and is active
- active admin and field users exist
- users are assigned to the project
- project users have progress, manpower, material, and dashboard permissions
- messaging provider account exists
- Telegram mappings exist if Telegram is configured
- project knowledgebase has basic setup data
- daily summary settings and recipients exist

## How to run

From the repository root:

```bash
python scripts/check_pilot_readiness.py \
  --company-id <company-id> \
  --project-id <project-id> \
  --login-identifier <owner-or-admin-email-or-phone> \
  --password <password>
```

Example using a local demo company:

```bash
python scripts/check_pilot_readiness.py \
  --company-id 1d20e5ca-f5fa-43ce-ab45-f4a6f5d12d51 \
  --project-id b932b582-4438-4dd4-a71d-248d58357abe \
  --login-identifier owner-51848e24@example.com \
  --password Demo12345!
```

## How to read the result

The script prints three types of results:

- `PASS`: ready
- `WARN`: usable, but should be improved before a serious pilot
- `FAIL`: blocking issue that must be fixed before pilot testing

The script exits with:

- `0` if there are no blocking failures
- `1` if there is at least one blocking failure

## Stricter checks

For a stricter pilot gate, use:

```bash
python scripts/check_pilot_readiness.py \
  --company-id <company-id> \
  --project-id <project-id> \
  --login-identifier <owner-or-admin-email-or-phone> \
  --password <password> \
  --require-provider \
  --require-knowledgebase
```

Use strict mode when you want missing messaging provider setup or missing knowledgebase sections to fail the check instead of only warning.

## What warnings usually mean

### Missing knowledgebase rows

The assistant can still use the default construction vocabulary, but validation will be weaker.

Before a serious pilot, upload at least:

- activities
- areas/sub-areas
- BOQ/materials
- schedule
- units

### No production WhatsApp provider

Generic or Telegram providers are acceptable for temporary testing.

For a real WhatsApp pilot, configure the final Meta/WhatsApp provider account.

### No Telegram mappings

This only matters if Telegram is being used as the temporary testing channel.

Map Telegram users in the dashboard before asking them to send site updates.

## Recommended pilot gate

Before sending the system to a real project team:

1. Run the readiness checker.
2. Fix all `FAIL` items.
3. Review all `WARN` items.
4. Run assistant parser regression:

```bash
python scripts/run_assistant_parser_regression.py
```

5. Run assistant workflow smoke:

```bash
python scripts/run_assistant_workflow_smoke.py
```

6. Send a few test messages from the dashboard Assistant Sandbox or Telegram.
7. Confirm that records appear correctly in the dashboard.
