# Recipe source review: permissions, attribution and publication

**Rule:** no recipe is shown publicly unless **all three** hold, checked on every public and signed-in endpoint (search,
detail, nutrition, favorites, meal plans) by `app/recipes/visibility.py`:

1. the source's **permission review is `verified`** (a recorded review, below);
2. the **source** is `approved` (`publication_status`); the database refuses this for a recipe source whose permission
   isn't verified;
3. the **recipe** is `approved`.

New sources start `unreviewed` + `pending_review`; importers never change either. Any later review that isn't
`verified` immediately unpublishes the source. With `ALLOW_UNAPPROVED_RECIPE_SOURCES=true` (local development only;
refused on Render and in staging/production) pending content is visible for evaluation, but **never** a source whose
permission was `rejected`.

## The review record (`source_permission_review`, append-only)

| Field | Meaning | Required for `verified` |
|---|---|---|
| decision | `pending` / `verified` / `rejected` | — |
| permission_basis | `open_licence`, `written_permission`, `public_domain`, `own_content`, `unknown` | not `unknown` |
| licence_name / licence_url | the licence, or the permission granted | name |
| evidence_reference | **where** the evidence is kept (≤ 500 characters), e.g. "Owner's records: email from Archana's Kitchen, 2026-10-20, ref AK-1". **Never the evidence itself** | yes |
| scope | what is covered: which recipes, which fields (instructions? photos?), which uses, how long | yes for `written_permission` |
| attribution_requirements | exactly how content must be credited | yes |
| restrictions | conditions, exclusions, revocation terms | — |
| reviewer, reviewed_on | who decided, and when (not in the future) | yes |

Private correspondence, contracts and screenshots stay **outside** the repository, the database, the frontend and the
logs. Only the reference above is recorded.

## Commands (`backend/`; writes are dry runs unless `--yes`)

```powershell
.\.venv\Scripts\python -m app.sources show
.\.venv\Scripts\python -m app.sources review --source CODE --decision verified --basis written_permission `
    --licence-name "..." --evidence "Owner's records: ..." --scope "..." --attribution "..." `
    --reviewer "Project owner" --reviewed-on YYYY-MM-DD [--licence-url ...] [--restrictions ...] --yes
.\.venv\Scripts\python -m app.sources publish --source CODE --yes          # refused unless verified
.\.venv\Scripts\python -m app.sources approve-recipes --source CODE --yes  # pending recipes -> approved; excluded stay
.\.venv\Scripts\python -m app.sources unpublish --source CODE --yes
```

The tool prints whether it is connected to a LOCAL or REMOTE database (never the URL). On production, run it only from
your own shell with `MIGRATION_DATABASE_URL` set for that session (docs/DEPLOYMENT.md, step 4).

## Current state (local development database, 2026-10-14)

| Source | Permission | Publication | Recipes | Latest review |
|---|---|---|---|---|
| `mendeley_indian_recipes` (Archana's Kitchen via Mendeley) | **pending** | pending_review | 6,871 pending | Owner reports written approval; **evidence not yet provided** |
| `wikibooks_cookbook` | **pending** | pending_review | 25 pending | Licence verified as CC BY-SA 4.0; **owner decision on share-alike pending** |
| `usda_fdc_foundation`, `usda_fdc_sr_legacy` | unreviewed (not used for recipes) | approved | — | Nutrition sources; covered by docs/DATA_SOURCES.md §1, not by this gate |

## Open questions that need the Archana's Kitchen evidence

The approval you reported can only be recorded as `verified` once the evidence answers these. Nothing here assumes
the answers:

1. **Who granted it:** is the sender authorised to license Archana's Kitchen content (e.g. Archana's Online Media &
   Publishing Services LLP)?
2. **What it covers:**
   - the recipes as collected in the Mendeley dataset, or only some recipes or fields?
   - ingredient lists, the **written instructions** (the copyright-sensitive part), titles, descriptions?
   - photos? (none are imported)
3. **Machine-translated text:** does it cover the machine-translated text in the dataset (Hindi → English by the
   dataset author), or only original English recipes?
4. **Which uses:** a public website for a non-commercial academic project; any limit on duration, audience,
   modification (we parse quantities and may reformat steps), or deployment after the course ends?
5. **Attribution:** the exact credit required (wording, link to each original recipe, logo?), and whether the
   dataset's CC BY 4.0 credit to its uploader must also appear.
6. **Revocation:** can permission be withdrawn, and how would we be notified?

When the evidence is reviewed, record it with `--basis written_permission`, a `--scope` that states the answers to
questions 2 to 4, `--attribution` from question 5, and `--restrictions` for anything else. Then `publish` and
`approve-recipes` (or approve a subset) if the scope allows.

## Wikibooks: what remains for the owner

- **The licence is verified:** text is CC BY-SA 4.0 per the Wikibooks copyright page, the Wikimedia Terms of Use
  §7 and the API's `rightsinfo`. See docs/DATA_SOURCES.md §3.
- **Before you record `verified`, decide whether the project accepts the obligations:**
  - **Share-alike:** adapted recipe text (we extract and reformat) must be offered under CC BY-SA 4.0 or later.
  - **Attribution and licence notice:** per-recipe attribution and a licence link on every page (already implemented).
- **Three pages skipped for manual review:**
  - **Sambar I:** its talk page says the text was copied from another Wikibooks page.
  - **Coconut Chutney (South Indian)** and **Uppittu:** their talk pages record text moved from Wikipedia, with
    Wikipedia author histories.

  Wikipedia text is CC BY-SA-compatible, but those pages need the extra author attribution checked by hand. They
  aren't imported.
- **Suggested verified review:**

```powershell
.\.venv\Scripts\python -m app.sources review --source wikibooks_cookbook --decision verified --basis open_licence `
  --licence-name "CC BY-SA 4.0" --licence-url https://creativecommons.org/licenses/by-sa/4.0/ `
  --evidence "Wikibooks:Copyrights, Wikimedia Terms of Use s.7, API rightsinfo, checked 2026-10-14 (docs/DATA_SOURCES.md s.3)" `
  --scope "Text of the 25 Cookbook pages in snapshot indian-v1; media not imported" `
  --attribution "Per recipe: title, revision permalink, page-history link (authors), licence name and link, note of changes" `
  --restrictions "Adapted text offered under CC BY-SA 4.0 or later" --reviewer "Project owner" --reviewed-on YYYY-MM-DD --yes
```
