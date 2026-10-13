# Ingredient catalogue review (checkpoint C3, `indian-ingredients-v3`)

**Status: reviewed by the project owner on 2026-10-14.** The owner's rules: activate only matches checked against the
exact USDA description, species, part, processing state and nutrient/portion data; keep corn flour and cornstarch
separate; replace garlic only after verifying the record and its clove weight; add "whole egg" only if the target is
explicitly whole egg, and "caster sugar" only if defensible; remove "kashmiri chilli powder" from cayenne.

## Final decisions

| Decision | Ingredients |
|---|---|
| **Verified (activated), 10** | green, red and yellow bell pepper (raw); vanilla extract; baking soda; dried oregano; saffron; parsley (fresh); cornstarch; **garlic replaced** by SR 169230 |
| **Still proposed (not used for nutrition), 7** | olive oil (SR item doesn't state the grade, so processing state is uncertain); button mushrooms (Foundation description doesn't state "raw"; SR 169251 "Mushrooms, white, raw" is an explicit alternative); poppy seeds (colour); basil leaves (sweet basil vs tulsi); sweet corn (raw vs frozen/boiled kernels); pistachios (raw vs salted/roasted); broccoli (two Foundation records, choice open) |
| **Alias added** | "whole egg" → egg: the FDC item is "Egg, whole, raw, fresh" |
| **Not added as alias** | "caster sugar": same composition as granulated sugar, but FDC publishes no caster-sugar volume weights, and an alias would silently apply granulated cup/tsp weights. It is now its own unresolved entry ("castor sugar", "superfine sugar") |
| **Alias removed** | "kashmiri chilli powder" no longer maps to cayenne. New unresolved entry "kashmiri red chilli powder" (aliases "kashmiri chilli powder", "kashmiri mirch powder"): a different, milder cultivar with no FDC item |
| **Kept separate** | "corn flour" (unresolved; meaning ambiguous) and "cornstarch" (verified). Neither is an alias of the other |

**Garlic verification:** checked in the pinned SR Legacy archive itself (SHA-256 `b8081729…6e5c2081643e6fd0`):
- fdc_id 169230 "Garlic, raw", food category 11 (Vegetables)
- portions "1 clove = 3 g" and "3 cloves = 9 g" (consistent with each other)
- water 58.58 g/100 g; the replaced Foundation 1104647 "Garlic, raw" has 63.1 g. Both are raw fresh garlic (dried garlic is about 6 g)

The Foundation mapping is now `rejected`, kept for traceability.

**Applied locally (2026-10-14):** catalogue reloaded with the existing idempotent loader (second run: no changes), then
`python -m app.importers.link_ingredients --refresh`. No stored line had been linked through the removed alias
(0 refreshed); 493 more lines linked through the new entries. No import or migration was repeated.

The tables below are the evidence that was reviewed (status as proposed on 2026-10-13).

