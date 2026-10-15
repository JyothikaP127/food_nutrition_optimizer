# Data Sources: Food Intelligence

Every food, nutrient value and recipe in the database points to a `data_source` row (licence, attribution,
publication status) and a `data_source_release` row (version, file, size, SHA-256). This document records
what each source is, what we verified about its rights, and how it's imported.

Last verified: **2026-10-13**.

## Publication rule

| `publication_status` | Meaning | Shown on the public site? |
|---|---|---|
| `approved` | Rights verified for public redistribution | Yes, if the recipe itself is also `approved` **and** the source's permission review is `verified` |
| `pending_review` | Rights not yet verified | **No.** Visible locally only with `ALLOW_UNAPPROVED_RECIPE_SOURCES=true` |
| `excluded` | Must not be shown | Never |

Since C6, recipe sources also carry a recorded **permission review** (`permission_status`: unreviewed / pending /
verified / rejected, with an append-only `source_permission_review` history). A recipe source can't be `approved`
unless its permission is `verified`, and a non-verified review unpublishes it. The workflow, review fields and the
open questions are in [SOURCE_REVIEW.md](SOURCE_REVIEW.md).

`app/recipes/visibility.py` implements this. `ALLOW_UNAPPROVED_RECIPE_SOURCES=true` is rejected outside development
and test, and always on Render; even then, a source whose permission was `rejected` stays hidden. Importers never
change a publication or permission status.

---

## 1. USDA FoodData Central (nutrition): `approved`

- **Licence:** public domain, **CC0 1.0 Universal**. "No permission is needed for their use."
- **Required citation:** "U.S. Department of Agriculture, Agricultural Research Service. FoodData Central, 2019. fdc.nal.usda.gov."
- **Downloads** (official page: https://fdc.nal.usda.gov/download-datasets/). USDA publishes no checksums, so we computed them:

| Dataset | File | Bytes | SHA-256 | Source URL |
|---|---|---|---|---|
| Foundation Foods, release 2026-04-30 | `FoodData_Central_foundation_food_csv_2026-04-30.zip` | 3,825,741 | `70457ee9d9342f43bda2010318c85f04210c689fdeb9cd2da4c513b0e8dbc655` | https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_foundation_food_csv_2026-04-30.zip |
| SR Legacy, release 2018-04 (final) | `FoodData_Central_sr_legacy_food_csv_2018-04.zip` | 6,074,592 | `b80817294b8850530aaedf2e515c02593b1824f763a0ff356e5c2081643e6fd0` | https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_sr_legacy_food_csv_2018-04.zip |

Both sizes matched the server's `Content-Length`, and both archives passed a zip integrity check.

**Checksum verification:** these two SHA-256 values are pinned in `app/importers/fdc.py` (`DATASETS`). The
importer checks the archive **before parsing or writing anything** and aborts on a mismatch (exit code 4).
This applies to archives given with `--file` as well.

`--allow-unverified-checksum` is an explicit, opt-in exception, meant only for a deliberate and reviewed change
such as evaluating a new USDA release before pinning its hash. **Risk:** a corrupted or unofficial file would be
imported and would overwrite the verified values. Such an import is recorded under release version
`<version>-unverified`, with the file's actual hash, and the importer prints a warning. Never use it for
production data.
Raw files live in `backend/data/raw/usda_fdc/`, which is git-ignored. Branded Foods (~3 GB) is not used.

### What is imported (`python -m app.importers.fdc`)

| | Foundation Foods | SR Legacy |
|---|---|---|
| Foods (only the dataset's own `data_type`) | 469 `foundation_food` (lab sample/acquisition records skipped) | 7,793 `sr_legacy_food` |
| Nutrient values (10 nutrients, per 100 g, as published) | 2,843 | 52,119 |
| Food portions (household measure → grams) | 187, of which 79 with a recognised unit | 14,449, of which 7,769 with a recognised unit |

Nutrients imported, by FDC nutrient id: 1008 Energy (kcal), 2047 Energy (Atwater General), 2048 Energy (Atwater Specific),
1003 Protein, 1004 Total lipid (fat), 1005 Carbohydrate by difference, 1079 Fiber (total dietary), 1093 Sodium,
1063 and 2000 Sugars. kJ energy and all other nutrients are not imported.

Coverage per nutrient (number of foods that have a value):

| Nutrient | Foundation (of 469) | SR Legacy (of 7,793) |
|---|---|---|
| Energy 1008 | 135 | 7,793 |
| Energy, Atwater General 2047 | 347 | 0 |
| Energy, Atwater Specific 2048 | 312 | 0 |
| **Any energy value** | **378** (91 foods have none, e.g. salt, dry beans at 0% moisture) | **7,793** |
| Protein | 425 | 7,793 |
| Total fat | 413 | 7,793 |
| Carbohydrate (by difference) | 377 | 7,793 |
| Fiber | 241 | 7,231 |
| Sodium | 403 | 7,709 |
| Sugars | 185 (id 1063) + 5 (id 2000) | 6,007 (id 2000) |

### Rules for differences between the datasets (`app/nutrition_rules.py`)

- **Energy methods are kept separate and never merged.** In Foundation Foods, 104 foods report both 1008 and 2047.
  The two differ by a median of 2.2% and up to 25.8% (raw broccoli: 31 kcal vs 39 kcal). The single value shown
  to users is chosen in this order: **1008 → 2048 (Atwater Specific) → 2047 (Atwater General)**, and the method used
  is always returned with it. No energy value means "unknown"; it is never estimated.
- **Sugars:** id 1063 is "Sugars, Total" in Foundation but "Sugars, Total NLEA" in SR Legacy. Id 2000 is
  "Sugars, Total" in SR Legacy. Total sugars are therefore read as 1063 for Foundation and 2000 for SR Legacy.
- **Negative values are stored as published.** Carbohydrate by difference is negative (−0.17 to −0.48 g) for
  10 Foundation foods (raw chicken with skin), because it's calculated as 100 − water − protein − fat − ash.
  How recipe totals treat it is decided in Phase 4.
- **Missing values have no row.** Blank amounts are skipped, never stored as 0.
- **Full published precision.** `food_nutrient.amount_per_100g` is unscaled `NUMERIC` (migration `0002`), because
  525 of 2,843 Foundation values have 5–8 decimal places. SR Legacy uses at most 4. Migration `0001` used
  `NUMERIC(14,4)`, which rounded those values. Re-running the importer after `0002` restores them.

### Portion units
- **Foundation:** FDC `measure_unit` names (cup, tablespoon, teaspoon, ml, l, fl oz, oz, lb) map directly.
- **SR Legacy:** every portion has unit "undetermined", so the unit is taken from the **start of the modifier text**
  only when it is exactly `cup(s)`, `tbsp`, `tsp`, `fl oz`, `oz` or `lb` (e.g. "cup, chopped"). Anything else
  (e.g. "serving", "medium") gets no unit. Since C3, `tablespoon(s)` and `teaspoon(s)` are recognised too (101 SR
  portions, e.g. olive oil "1 tablespoon = 13.5 g"). The calculator applies the same rule to portions imported earlier,
  so no re-import was needed.
- Unit factors are exact US customary/SI definitions (`app/reference_data.py`), stored as `NUMERIC(24,15)` so that
  e.g. tbsp = 14.78676478125 ml is kept exactly (tests compare the stored values with the definitions). FDC's "cup" is the US cup
  (236.59 ml). Many Indian recipes may mean a 250 ml metric cup, which is a ~5.7% difference to keep in mind in Phase 4.

---

### Ingredient catalogue (`app/ingredient_catalog.py`, loaded by `python -m app.importers.ingredients`)

`indian-ingredients-v1` holds **82 ingredients with 327 regional aliases** (Hindi, Tamil, Kannada, Telugu, Malayalam
in Latin script). **65 have a verified FDC mapping; 17 are deliberately unresolved.**
- **Mapping rule:** the FDC description must identify the same food in the same state (species/part, raw or dry,
  processing). The exact description is pinned and checked on load, so a wrong id aborts the load. Among
  duplicates, the candidate with all five core nutrients wins, and Foundation is preferred when both are complete.
- **Unresolved, with reasons recorded in the catalogue:**
  - not in FDC: toor, urad, moong and chana **dal** (FDC only has whole seeds, and dehulling changes fibre), curry leaves, jaggery, paneer, asafoetida, garam masala
  - variety or fat content unspecified: generic white rice, basmati, milk, curd
  - species uncertain: mustard seeds (Indian brown/black), cinnamon (cassia?), bay leaf (Indian tej patta is a different plant)
  - variant unspecified: sunflower oil
- **Deliberately avoided:** FDC "Spices, chili powder" is a US blend with cumin and garlic. Indian red chilli powder
  maps to "Spices, pepper, red or cayenne".
- The mappings were prepared with assistant help from searches of the imported FDC data (`verified_by =
  catalog indian-ingredients-v1`). **The project owner should review them**; change an entry to `fdc=None` to
  withdraw it, and the loader then marks the old mapping `rejected`.
- Loaded into local `food_intelligence` on 2026-10-13: dry run first (rolled back), then two runs with identical
  results (82 / 327 / 65 verified).
- **v2 (Phase 3, 2026-10-13): 89 ingredients, 349 aliases, 68 verified, 21 unresolved.**
  - New verified mappings: water ("Beverages, water, tap, drinking"; all five core nutrients published as 0),
    honey ("Honey") and salted butter ("Butter, salted").
  - New unresolved entries: generic butter, generic oil, dry red chillies (FDC only has ground cayenne) and
    ginger-garlic paste (a blend).
  - New aliases: e.g. "black pepper powder", "whole eggs", "garam masala powder".
  - Loaded with a rolled-back dry run first, then two identical runs. The loader now treats every
    `catalog indian-ingredients-*` version as its own, so a newer version can supersede older mappings.
- **v3 (checkpoint C3, reviewed by the owner 2026-10-14): 126 ingredients, 437 aliases, 77 verified, 7 proposed,
  42 unresolved.**
  - 37 new ingredients from the most frequent unlinked recipe names. 9 are verified (bell peppers, vanilla extract,
    baking soda, dried oregano, saffron, parsley, cornstarch); 7 keep a **proposed** match that is not used for
    nutrition; 21 are deliberately unresolved (variant, fat content, hull state, cultivar or meaning not stated).
  - Garlic now maps to SR 169230 "Garlic, raw", which publishes "1 clove = 3 g". This was verified in the pinned
    archive, and the old Foundation mapping is `rejected`.
  - "whole egg" was added to egg. "kashmiri chilli powder" was removed from cayenne and is now unresolved.
    "caster sugar" and "corn flour" stay unresolved and separate from sugar and cornstarch.
  - Full decisions and evidence are in [CATALOG_REVIEW.md](CATALOG_REVIEW.md). The loader now also removes aliases the
    catalogue no longer lists, and `link_ingredients --refresh` re-points links such a removal leaves unsupported.
- Calculation rules, unsupported quantity formats, coverage method and golden tests: [NUTRITION_METHOD.md](NUTRITION_METHOD.md).

## How production is populated

The production database (the dedicated Neon project, not created yet) is built **only** by:
1. `alembic upgrade head` (schema), and
2. the USDA importer with its **pinned, verified checksums** (approved, public-domain data), plus
3. recipe importers for sources whose permission review is `verified` (`python -m app.sources`), followed by the
   explicit `publish` and `approve-recipes` steps. The Wikibooks importer refuses a non-local database without
   `--allow-remote`; use that only after the review.

It must **never** be filled by restoring a dump or copy of a local database. A local database may contain
`pending_review` recipes, such as the Mendeley evaluation import. Even though they're hidden, copying them to
a cloud server would redistribute content whose rights are unresolved. The Mendeley importer also refuses
non-local hosts and non-development environments.

## 2. "6000+ Indian Food Recipes Dataset" (Mendeley Data): `pending_review`, local evaluation only

- **Citation:** Jain, Kanishka (2020), "6000+ Indian Food Recipes Dataset", Mendeley Data, V1, doi:10.17632/xsphgmmh7b.1
- **Label:** CC BY 4.0, applied by the uploader (an individual; no institution listed).
- **Files** (from Mendeley's public API, which publishes SHA-256 hashes):

| File | Bytes | SHA-256 (Mendeley-published) | Downloaded? |
|---|---|---|---|
| `IndianFoodDatasetCSV.csv` | 24,151,935 | `273f8d45f41aca9af0396dda07af137c68c7387a1506992904144b944c4346be` | Yes; hash verified; `backend/data/raw/mendeley_indian_recipes/` (git-ignored) |
| `IndianFoodDatasetXLS.xlsx` | 5,535,790 | `0fa60989b57a7302d8a083b0d1c5605b04621d77b580cb99e0263118d1681c10` | No (same content) |

### Provenance evidence

| Evidence | Source |
|---|---|
| "The dataset has been created using Archana's Kitchen Website" by web crawling; Hindi entries were machine-translated with googletrans | Mendeley dataset page |
| Every row has a `URL` pointing to archanaskitchen.com | The CSV |
| Footer: "© 2007 – 2026 Archana's Online Media & Publishing Services LLP. All rights reserved." | archanaskitchen.com |
| Terms and Conditions (posted 21 Aug 2014): the website "(including all text, photographs …) is protected by copyright"; content is "for Your sole, personal and non-commercial use only"; "no copying, publication, or commercial exploitation of material … will be permitted without Our express written consent" | archanaskitchen.com/article/terms-and-conditions |
| `robots.txt` allows crawling `/recipe/` | archanaskitchen.com/robots.txt. Crawling permission isn't a licence to republish. |
| No statement that Archana's Kitchen permitted the redistribution or relicensing | None found on Mendeley or in the dataset |

**Conclusion:** the uploader's CC BY 4.0 label can't grant rights the uploader didn't hold. The original publisher's
terms forbid publication without written consent. **The dataset must not be published on the public site** unless
that is resolved.

**Unresolved:** whether ingredient lists or recipe facts alone (as opposed to the written instructions, descriptions
and photos) are protected under the applicable law. This needs advice from your professor or institution; it isn't
assumed either way.

**Status (C6, 2026-10-14):** the owner reports having received approval from Archana's Kitchen. The evidence has
not been provided or reviewed yet, so the permission review is recorded as **`pending`** (basis "written permission",
scope unknown) and the data stays `pending_review` and hidden everywhere. The questions the evidence must answer are
listed in [SOURCE_REVIEW.md](SOURCE_REVIEW.md#open-questions-that-need-the-archanas-kitchen-evidence).

**Options (before C6):**
1. **Ask Archana's Kitchen for written permission** (best path to public use). Keep the reply private and record only
   a reference to it in a permission review (`python -m app.sources review`).
2. Use it **only for local evaluation and coursework demos** (current setup), keeping the deployed site free of it.
3. Get institutional or legal advice on using only factual fields (titles, ingredient lists, times), with our own instructions.
4. Use other openly licensed sources (e.g. Wikibooks, below) for the public site.

### Data quality (measured on the full file)
- 6,871 recipes, 15 columns, 0 exact duplicate rows, **136 duplicate titles**. All have servings and times; 6 have no ingredients.
- Cuisines: 82 labels. Largest: Indian 1,157, Continental 1,021, North Indian 938, South Indian 682.
  **South Indian family: 1,473** (South Indian 682, Kerala 163, Tamil Nadu 156, Karnataka 149 + regions 39,
  Andhra 118, Chettinad 74, Mangalorean 49, Hyderabadi 28, Udupi 15). Labels carry inconsistent " Recipes" suffixes and BOM characters.
- Courses include several "breakfast" variants (South Indian Breakfast 260, etc.). Diet: Vegetarian 4,712, High Protein Vegetarian 705, …
- **Translation residue:** 568 "translated" ingredient lists and 516 instruction texts still contain Hindi script.
- Implausible times: max total time 2,925 min; 3 recipes over 24 h (some include soaking or sprouting).
- Instructions are **one paragraph per recipe** (median 7 sentences); there are no step boundaries.
- Ingredient lines (`app/recipes/parsing.py`): 83,600 lines, **86.3% parsed**, 5.2% partial, 8.5% unparsed
  (mostly Hindi). Only 2,484 lines (3.0%) are in mass units with exact grams. Volume and count units need verified portions (Phase 4).
  Parser fixes on 2026-10-13: "2 Cloves (Laung)" (424 lines) is now read as the spice, not the unit "clove";
  "Salt to taste" without a dash is recognised; an unreadable fraction such as "1/0" no longer crashes an import.
  C3 fixes: a spaced fraction "1 / 2 cup" (115 lines) was read as 1 and is now ½; "(Optional)" in parentheses
  (296 lines) is now recognised. After C3: 72,094 parsed, 4,393 partial, 7,113 unparsed.

### Local evaluation in `food_intelligence` (Phase 3, 2026-10-13)
- Imported into the **local** development database only, as `pending_review` (6,871 recipes, 83,600 lines; 145 s).
  Public settings show **0** recipes, and its search, detail and nutrition endpoints return 404 / empty results (verified).
- Exact-match linking to catalogue v2: **53,873 of 76,487** named lines (70.4%) link to a catalogue ingredient.
  The most common unlinked names are extra virgin olive oil, green bell pepper (capsicum), vanilla extract,
  red chilli flakes, baking powder, fresh cream, ajwain, chaat masala and sesame seeds.
- Nutrition on 400 random recipes (evaluation settings): energy is **partial for 338, unavailable for 61, complete for 1**.
  Main reasons a line isn't counted: unrecognised ingredient (1,594 lines), unit not convertible to grams, e.g. counts
  like "2 onions" (977), no verified food, e.g. dals (770), "to taste" (274). The values are honest lower bounds, not totals.
  (An ad-hoc sample; from C3 on, use the fixed, repeatable method below.)

### C3 re-measurement (2026-10-13; `python -m app.evaluation`, 500 recipes, seed 20261013)
- To apply the C3 parser fixes, the Mendeley import was re-run once on the same pinned file (checksum verified; it
  replaces each recipe's lines and keeps `pending_review`), then lines were re-linked. Still **0** public recipes.
- Linked named lines: **70.4% → 80.5%** (53,873 → 61,591 of 76,487), after the owner's catalogue decisions.
- Sampled recipes with complete energy: **0 before and 0 after.** The line-level gains don't yet make whole
  recipes complete. Full table and causes: [NUTRITION_METHOD.md](NUTRITION_METHOD.md#3-measuring-coverage-python--m-appevaluation-local-only).

### Evaluation import (`python -m app.importers.mendeley_recipes`)
Refuses to run unless `ENVIRONMENT` is development/test **and** the database host is local. Verifies the SHA-256.
Stores the source and every recipe as `pending_review`, keeps every original ingredient line, parses quantities
without guessing, records the diet labels as **source claims** (`basis='source'`), and leaves every ingredient
unmatched (no `ingredient_id`) until a mapping is verified.

---

## 3. Wikibooks Cookbook: imported locally as `pending_review` (C6); permission review `pending`

### Licence (checked 2026-10-14)
- **What the sources say:** Wikibooks' copyright page and the Wikimedia Terms of Use (§7, in effect since 7 June
  2023) say text is licensed under **CC BY-SA 4.0**, most of it also under the GFDL; reusers may follow either. The
  Wikibooks API's `rightsinfo` returns "Creative Commons Attribution-Share Alike 4.0".
- **Reuse obligations:**
  - **Credit**, by one of: a hyperlink or URL to the page, a hyperlink to a stable online copy, or a list of all authors
  - **A licence notice** with each copy
  - **Indicated changes**
  - **Share-alike:** modified text under CC BY-SA 4.0 or later
- **Not uniform across pages:**
  - Text imported from elsewhere may carry **additional attribution requirements**, noted on the page or its talk
    page, and GFDL-only text can't be imported.
  - **Media** (images) have their own licences, per file.
- **So the licence is checked per page:** the importer skips any page whose wikitext or talk page shows imported
  text, permission or copyright notices, or deletion/copyright templates, and it never imports media.

### Import (`python -m app.importers.wikibooks fetch` then `import`)
- **Manifest:** `app/importers/wikibooks_manifest.py` (version `indian-v1`) lists 28 curated pages from
  `Category:Indian recipes` (152 pages), mostly South Indian and everyday dishes.
- **Snapshot:** `fetch` pins each page's current revision and writes a snapshot to `backend/data/raw/wikibooks/`
  (git-ignored) with the site licence, page id, revision id and timestamp, wikitext and talk page.
- **Import:** `import` reads only the snapshot, refuses one whose site licence isn't CC BY-SA 4.0, and stores
  recipes as `pending_review`.
- **Per-recipe provenance:**
  - `source_recipe_id` is the page id; `source_url` is the revision permalink (`...&oldid=`).
  - `attribution_text` holds the title, revision date, permalink, page-history link (authors), licence name and
    link, and a note of the changes made.
  - Each import is a `data_source_release` with the snapshot's SHA-256.
- **Safe re-runs:** re-running changes nothing; a newer revision is reported and only applied with `--update`;
  publication and permission statuses are never changed.
- **Local result (2026-10-14):**
  - **Imported:** 25 recipes; 129 of their ingredient lines linked to the catalogue.
  - **Skipped for manual licence review (3):**
    - *Sambar I*: its talk page says the text was copied from another page.
    - *Coconut Chutney (South Indian)* and *Uppittu*: their talk pages record text moved from Wikipedia.
  - **Re-run:** 0 changes.
- **Visibility:** the source's permission review is `pending` until the owner accepts the share-alike obligations
  ([SOURCE_REVIEW.md](SOURCE_REVIEW.md)), so nothing is public.

## 3a. TheMealDB (existing recipes, live API, 2026-10-15)

- **What:** an international recipe database (not only Indian) with a free JSON API:
  https://www.themealdb.com/api.php.
- **Endpoints used (free v1 only):**
  - `filter.php?i=` once per ingredient (up to 5);
  - `search.php?s=` by name;
  - `lookup.php?i=` for details.
  The multi-ingredient filter is premium and is not used: the backend ranks the union of per-ingredient results by
  ingredient overlap.
- **Terms** (TheMealDB's AGENTS.md and API page, checked 2026-10-15):
  - use the official API, never scrape the site;
  - credit "Recipe data and imagery: TheMealDB" and link each meal to `https://www.themealdb.com/meal/{id}`;
  - use the image URL the API returns.
- **Test key:** "1" is for development and educational use; publicly released apps should obtain a production key.
- **What the site does:** search cards and recipe pages say "From TheMealDB", link to TheMealDB and the original
  source when listed, and carry the credit line. Nothing is stored or cached; the publication gate for our own
  collection is unaffected.
- **Unverified:** whether every TheMealDB recipe or image carries further third-party rights (the terms say records
  "may carry their own attribution or licensing metadata"; the API returns no licence field).

## 3b. Gemini (AI-generated suggestions, on request only)

- **Model:** `gemini-3.5-flash-lite` via `generateContent` with a JSON schema. It is stable and has a free tier
  (https://ai.google.dev/gemini-api/docs/pricing, updated 2026-10-15).
- **Output:** up to 3 recipes per explicit request, validated with Pydantic, labelled **AI-generated**, never stored,
  never described as verified or sourced. The model is asked for no nutrition; nutrition is calculated by us from
  USDA data where ingredients and quantities allow, and marked partial otherwise.
- **Data sent:** ingredient names only. Free-tier content may be used by Google to improve its products.

## 4. Recipes written by the user: optional
Supported as a separate source (e.g. `code = 'user_authored'`, `approved`), but not required.

## 5. Alternatives checked for a public recipe source (2026-10-13, nothing downloaded)

| Candidate | Licence (as stated) | Provenance / content (verified from the project page) | Suitability for the public site |
|---|---|---|---|
| **IndicRecipeNutri** (Poshaka Research Lab; GitHub + Zenodo) | Data **CC BY-NC-SA 4.0**; code MIT | 219,386 recipes aggregated from 378 sites. **Recipe prose (instructions, headnotes, raw ingredient strings) is deliberately excluded as copyrightable**; only normalised factual fields are released, with per-recipe source attribution and URLs | **Best candidate.** Conditions: non-commercial use, share-alike for derived data, attribution. No cooking steps, so pages would show ingredients and nutrition and link to the original recipe for the method. Needs a check of its fields (quantities, servings, cuisine) before adoption. |
| **INDoRI** (arXiv 2309.10403; Figshare) | CC BY 4.0 (per search listing) | 5,187 recipes "drawn from seven distinct online platforms"; collection method and permissions not stated in the abstract | Same provenance concern as Mendeley until the full paper and terms are checked. |
| Kaggle "7000+ International Cuisine", "Indian Food and Its Recipes Dataset (With Images)" | Labelled CC0 | Provenance not verifiable from the pages; likely scraped | Not usable without provenance evidence. |
| **Wikibooks Cookbook** | CC BY-SA 4.0 (verified) | ~150 Indian recipes, community-written | Legally clean but small; share-alike applies to edited text. **C6: 25 imported locally, pending review.** |
| RecipeDB / CulinaryDB (IIIT-Delhi) | Not found | Research databases | Licence unknown; ask the authors before any use. |

**Recommendation:**
1. Ask Archana's Kitchen for written permission to use the Mendeley data publicly.
2. In parallel, evaluate IndicRecipeNutri's factual layer as the public recipe source, provided the site is non-commercial.
3. Keep Wikibooks as a small, fully open fallback.

Mendeley stays `pending_review` and out of public use until rights are documented.

## Not used
- **Indian Food Composition Tables 2017 (NIN):** copyright NIN/ICMR, and no open data licence was found.
- **TheMealDB:** public release requires a paid supporter key; only 15 India recipes, none South Indian.
- **FDC Branded Foods:** too large (~3 GB) for Neon's free 1 GB and not needed.
