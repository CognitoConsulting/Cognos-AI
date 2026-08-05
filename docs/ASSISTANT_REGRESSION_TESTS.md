# Assistant Regression Tests

This document tracks important assistant phrases that should continue working as the product improves.

In simple terms: when the assistant learns a new site phrase, we should not lose that learning later.

These checks are also intended to run in GitHub pull request CI, so broken assistant behavior is caught before merging.

## How to run the automated parser check

From the repository root:

```bash
python scripts/run_assistant_parser_regression.py
```

Expected result:

```text
Assistant parser regression: 12/12 passed
```

This script does not change the database. It only checks the parser logic.

## How to run the end-to-end workflow smoke test

From the repository root, with the local backend running:

```bash
python scripts/run_assistant_workflow_smoke.py
```

Expected result:

```text
Assistant workflow smoke: all checks passed
```

This script creates a fresh smoke-test company, project, owner, and site engineer in the local development database.

It checks the real workflow:

1. inbound site message arrives through the generic WhatsApp-style webhook
2. assistant asks for confirmation
3. user replies `Yes`
4. confirmed record is saved
5. reporting APIs return the saved record

Current workflow smoke coverage:

- progress save with footing count and concrete volume calculation
- manpower save with plural trade terms such as `masons` and `helpers`
- material received save
- material issued save
- stock balance update after material movement
- Telegram image/proof save
- Telegram voice transcript workflow
- admin cleanup controls for project assignment removal and user activation status

## Current test cases

| User message | What the assistant should understand | Expected behavior |
| --- | --- | --- |
| `Tower A slab casting 35 cum completed today` | Progress update for slab casting, 35 cum, Tower A | Ask for confirmation |
| `chajja casting 2x2x.5 done at Tower A` | Non-standard/candidate activity, dimensions 2m x 2m x 0.5m, calculated 2 cum | Ask to resolve/confirm activity through knowledgebase flow |
| `3 footings casting done at Tower A size 2x2x.5` | Progress update, 3 footings, calculated 6 cum | Ask for confirmation |
| `Column casting 4 nos done at Tower A` | Progress update for 4 columns, but dimensions are missing | Ask only for dimensions |
| `4 columns cast at Tower A L=0.3 B=0.45 H=3` | Progress update for 4 columns with calculated concrete volume | Ask for confirmation |
| `2 walls casting done at Tower A length 4m height 3m thickness .15m` | Progress update for 2 walls with calculated concrete volume | Ask for confirmation |
| `Tower A floor tiling 50 sq m completed` | Master DPR activity label and UOM alias | Ask for confirmation |
| `Tower A plaster done 50` | Progress update for plastering, quantity 50, missing unit | Ask only for unit |
| `15 masons and 8 helpers at Tower B today` | Manpower update, 15 masons and 8 helpers, Tower B | Ask for confirmation |
| `Received 50 bags cement from Ultratech` | Material received, cement, 50 bags | Ask for confirmation |
| `Issued 20 bags cement for Tower A blockwork` | Material issued, cement, 20 bags, Tower A | Ask for confirmation |
| `bsdk` | Offensive/irrelevant message | Respond professionally and redirect to site reporting |

## What we learned from this test pack

- Construction users may use compact dimensions like `2x2x.5`.
- “Casting” and “pouring” should be treated as concrete-related work where relevant.
- If a user gives number of footings/columns/walls plus dimensions, the system should calculate concrete volume.
- If a user gives only a count without dimensions for concrete work, the assistant should ask for dimensions.
- Wall-style dimensions may be supplied as length, height, and thickness.
- Column-style dimensions may be supplied as short labels such as `L`, `B`, and `H`.
- Standard activity labels from the DPR master, such as `floor tiling`, should work even if they are not repeated as synonyms.
- Plural manpower words matter. `masons` and `helpers` should work, not only `mason` and `helper`.
- Non-standard project terms such as `chajja` may need project knowledgebase validation before final saving.

## When to add a new test

Add a new test when:

- the assistant misunderstands a real field phrase
- a client uses a local construction term
- a new material/unit/activity synonym is added
- a calculation rule is improved
- a Hindi/Hinglish phrase becomes important for pilots

## Difference between parser tests and full workflow tests

Parser regression tests check:

- intent detection
- extracted fields
- missing fields
- calculated quantity

They do not check:

- project knowledgebase validation
- database save after confirmation
- dashboard display
- WhatsApp or Telegram delivery

The first separate workflow smoke script now exists at:

```text
scripts/run_assistant_workflow_smoke.py
```

Dashboard display and real WhatsApp/Telegram delivery should still be tested through the dashboard Assistant Sandbox and provider-specific pilot testing.
