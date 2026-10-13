# Nutrition method: quantities, conversions, coverage and golden tests

This page records how recipe nutrition is calculated (`backend/app/nutrition/calculator.py`), which quantity formats
are and aren't supported, how coverage is measured, and how the calculation is checked by hand. It complements
[DATA_SOURCES.md](DATA_SOURCES.md) (where the data comes from) and [CATALOG_REVIEW.md](CATALOG_REVIEW.md) (mappings
awaiting review).

## 1. From an ingredient line to grams

A line contributes only through a **verified** ingredient→USDA food mapping. Grams come from exactly one of:

| Method (`grams_method`) | Shown as | When |
|---|---|---|
| `mass_unit` | exact | g, kg, mg, oz, lb, converted with exact factors (1 oz = 28.349523125 g, 1 lb = 453.59237 g). Stored on the line to 0.0001 g. |
| `fdc_portion` | estimated | A single quantity in a unit for which USDA publishes a gram weight **for that food**: cup, tbsp, tsp or fl oz (a Foundation measure unit, or an SR portion whose description starts with `cup`, `tbsp`, `tablespoon`, `tsp`, `teaspoon`, `fl oz`), or a **clove / sprig** whose USDA portion description is exactly "clove(s)" / "sprig(s)" (e.g. garlic "1 clove = 3 g", coriander "9 sprigs = 20 g"). |
| `fdc_portion_scaled` | estimated | A volume unit with **no** portion for that food (e.g. tsp lemon juice when USDA lists cup and fl oz), converted with exact US volume definitions (1 cup = 236.5882365 ml = 16 tbsp = 48 tsp = 8 fl oz) and the density implied by the food's published volume portions, **only if all of them agree within 1%**. |

Each converted line records its `basis` (e.g. "USDA portion: 1 tablespoon = 13.5 g") for auditing.

If a food has **several portions for the same unit that disagree** (e.g. black pepper "tsp, ground" 2.3 g vs "tsp, whole" 2.9 g;
onion "cup, chopped" 160 g vs "cup, sliced" 115 g), nothing is chosen (`ambiguous_portion`). If its volume portions imply
different densities (garlic: cup 136 g vs tsp 2.8 g, 1.2% apart), no other volume unit is derived from them.

## 2. What is deliberately NOT converted

| Format | Example | Result | Why |
|---|---|---|---|
| Counts without a stated, published size | "2 Onions", "3 Green Chillies", "2 Eggs" | `unit_not_convertible` | USDA lists small / medium / large; the recipe doesn't say which. A US "1 pepper, hot chili" (45 g) is not an Indian green chilli. |
| Size words | "1 medium Onion" | not linked (name "medium Onion") | Rare here (99 of 83,600 lines start with a number and small/medium/large/big); not implemented. |
| Ranges | "1-2 tbsp Oil", "2 to 3 Cloves" | `quantity_range` | Choosing the low, high or mid value would be a guess. |
| Garbled numbers | "2-1 / 2 cups" | `no_quantity` | Could be 2½ or a range. |
| No quantity / "to taste" / "as required" | "Salt to taste", "Oil - as per use" | `no_quantity` / `to_taste` | Unknown amount. |
| Pinch, inch, piece, bunch, "few" | "1 inch Ginger", "a pinch Saffron" | `unit_not_convertible` | No USDA gram weight ("slices (1\" dia)" for ginger is a diameter, not a length). |
| Non-Latin script | Hindi lines (most of the 7,113 unparsed Mendeley lines) | unparsed | Machine-translation residue; not translated by us. |
| Optional lines | "Cashews - optional", "Raisins (optional)" | excluded (`optional`) | Not part of every preparation. |

**Missing stays missing.** An unlinked line, an ingredient without a verified food, an unconverted amount or a nutrient
USDA doesn't publish leaves that nutrient **unknown** for the line, never zero. The one exception is a food whose
published amount is exactly 0 (salt, water, baking soda; sugar's protein): its contribution is a *known* 0 whatever
the amount. Per nutrient the total is `complete` (every non-optional line known), `partial` (shows what share of lines
is known) or `unavailable`.

**Pantry staples** (`PANTRY_STAPLES`, default water and salt) only affect **recipe matching** (search). The calculator
doesn't read that setting. Water and salt are ordinary lines with known-zero nutrients, so they never change totals
(golden test `test_water_salt_and_optional_lines_do_not_change_totals`).

**Serving scaling:** totals are multiplied by requested ÷ recipe servings; per-serving values are total ÷ servings.
A recipe without a serving count has no per-serving values and isn't scaled.

**Parser changes in C3** (`app/recipes/parsing.py`): a fraction written with spaces ("1 / 2 cup", 115 stored lines) was
read as **1** with "/ 2 cup" left in the name; it is now ½. "(Optional)" in parentheses (296 lines) is now recognised.

## 3. Measuring coverage (`python -m app.evaluation`, local only)

The command refuses non-local hosts and non-development environments, prints aggregates only (never recipe text), and
never writes. Fixed method so results stay comparable:

- **Linking:** lines with a parsed ingredient name that link to a catalogue ingredient (all 83,600 local Mendeley lines).
- **Sample:** `random.Random(20261013).sample(sorted(recipe ids), 500)`, each recipe at its own serving count.
- **Recipe level:** per nutrient, how many sampled recipes are complete / partial / unavailable.
- **Line level** (added in C3): per nutrient, known lines ÷ non-optional lines in the sample.
- **Reasons:** counts per line outcome (`ok` means grams were obtained).
- `--include-proposed` counts proposed mappings as if approved (estimate only).

### Results (sample 500, seed 20261013)

| Metric | Baseline (C2 code, catalogue v2) | C3 before review (13 Oct) | **C3 final, after the owner's decisions (14 Oct)** | If the 7 remaining proposals were also approved |
|---|---|---|---|---|
| Named lines linked to the catalogue | 53,873 / 76,487 (70.4%) | 61,098 (79.9%) | **61,591 (80.5%)** | same |
| Recipes with **complete** energy | **0** | **0** | **0** | **0** |
| Recipes with partial / unavailable energy | 425 / 75 | 432 / 68 | **436 / 64** | 440 / 60 |
| Sampled lines with grams obtained (`ok`) | 1,063 | 1,353 | **1,518** | 1,612 |
| Unrecognised ingredient lines in the sample | 2,220 | 1,701 | **1,663** | 1,663 |
| Line-level energy coverage | not measured | 28.1% | **30.9%** | 32.4% |

Line totals in the sample: 6,159 in each run (6,154 non-optional at baseline; 6,137 in C3, after "(optional)" detection).
The baseline line-level coverage can't be re-run: it used the pre-C3 parser's stored lines, which the C3 re-import replaced.

What the table shows:
- More lines link and convert. The extra `ok` lines with verified mappings come from the calculator changes: run on
  its own before any data change, it raised them from 1,063 to 1,354 (scaled volumes and published sprig weights).
  The recognised SR "tablespoon" portions and garlic's clove weight mainly help the proposed foods (olive oil,
  peppers, garlic), which is why the "if approved" column is higher.
- **No recipe became complete.** Almost every recipe has at least one line that can't honestly be converted, so the
  strict recipe-level metric doesn't move. The main remaining causes in the sample (C3 final):
  - unrecognised ingredients: 1,663 lines
  - ingredients without a verified food: 1,412 (dals, curry leaves, paneer, the remaining proposals, …)
  - unsized counts: 913 ("2 onions", "3 green chillies")
  - "to taste": 353

## 4. Golden tests (`backend/tests/test_golden_nutrition.py`)

**16 tests** over 14 hand-checked recipes run the real importer, catalogue loader, parser, linker
and calculator on **12 real USDA SR Legacy records**:
- maida 169761, sugar 169655, onion 170000, garlic 169230, salt 173468, water 173647
- black pepper 170931, lemon juice 167747, olive oil 171413, coriander leaves 169997, egg 171287
- balsamic vinegar 172241, which has no published fibre

The records are transcribed in the test (description, nutrient amounts, every portion). Every expected value is
worked out by hand next to the assertion, never by the calculator. `python -m tests.verify_golden_records` compares the
transcriptions with the local USDA import (result on 2026-10-13: all 12 match).

| Case | What it pins down |
|---|---|
| exact mass | 200 g maida + 50 g sugar = 921.5 kcal, 230.375 per serving (4) |
| other mass units | 1 kg, 8 oz (226.796185 g, stored as 226.7962 g) |
| household measures | "2 tablespoons" olive oil = 27 g; 1 cup maida = 125 g |
| scaled volume | 2 tsp lemon juice = 2/48 × 244 g = 61/6 g; tbsp garlic refused (portions 1.2% apart) |
| published counts | 3 cloves garlic = 9 g; 2 sprigs coriander = 40/9 g |
| unpublished counts | "2 Onions", "2 Eggs" not converted (egg fibre is a known 0) |
| missing mapping / nutrient | unresolved and unrecognised lines unknown; vinegar fibre unavailable, not 0 |
| missing ≠ zero | vinegar + sugar fibre: total 0 but `partial` |
| serving scaling | ×6/4 and ×2/4; per serving unchanged; no scaling without a base count |
| fractions | 1 1/2, "1 / 2", ½, 1-1/2 |
| ranges / ambiguity | "1-2 tbsp", "2-1 / 2 cups", tsp black pepper |
| water, salt, optional | totals identical to the recipe without them, still `complete` |
| to taste (non-zero food) | black pepper "to taste" makes energy `partial` |
| proposed mappings | ignored by default; counted only in evaluation mode |

Writing the golden tests found a calculator bug: portion weights were rounded to 4 decimals before use (2 sprigs of
coriander came out as 4.4444 g instead of 40/9 g). Rounding is now used only to compare portions.

## 5. Known limitations

- **Volume portions match by unit, not by form:** a food's single portion for a unit is used whatever form it names
  (e.g. black pepper "tbsp, ground" is used for a tbsp of whole peppercorns).
- **US cup assumed:** Indian recipes may mean a 250 ml metric cup (5.7% more).
- **Line weighting:** a known line for 2 g of spice and one for 500 g of flour count equally in "share of lines".
