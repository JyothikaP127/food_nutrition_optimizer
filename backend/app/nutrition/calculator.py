"""Recipe nutrition from structured quantities, verified ingredient->food mappings and USDA values.

Grams for a line come only from:
  * 'mass_unit'   exact: the quantity is in g/kg/mg/oz/lb (already stored on the line)
  * 'fdc_portion' estimated: a single quantity in a household unit (cup, tbsp, tsp, ml, ...) converted with
                  the USDA portion weight published for the line's VERIFIED food and that same unit. If the
                  food's portions for that unit disagree (e.g. "cup, chopped" vs "cup, sliced"), nothing is chosen.
Nothing else is converted: ranges, counts ("2 onions"), "to taste", unlinked or unverified ingredients and
foods without the nutrient leave that nutrient UNKNOWN for the line, never zero.
One exception keeps results honest without hiding gaps: if the line's verified food contains exactly 0 of a
nutrient (e.g. salt has no protein), its contribution to that nutrient is known to be 0 whatever the amount.

Negative "Carbohydrate, by difference" values (published by FDC for a few foods because the figure is
calculated as 100 - water - protein - fat - ash) are treated as 0 in calculations; stored data is unchanged.

Per nutrient the result is 'complete' (every considered line known), 'partial' (some known; coverage given) or
'unavailable' (none known). 'estimated' is true when any non-zero contribution used a household-measure conversion.
"""

from dataclasses import dataclass, field
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Food, FoodNutrient, FoodPortion, IngredientFoodMapping, Nutrient, Recipe, RecipeIngredient, Unit
from app.nutrition_rules import select_energy_kcal

# (key, label, unit, nutrient code(s)). Energy uses the documented priority rule.
CORE_NUTRIENTS: tuple[tuple[str, str, str], ...] = (
    ("energy_kcal", "Calories", "kcal"),
    ("protein_g", "Protein", "g"),
    ("carbohydrate_g", "Carbohydrates", "g"),
    ("fat_g", "Fat", "g"),
    ("fiber_g", "Fiber", "g"),
)
_CODE_FOR_KEY = {
    "protein_g": "protein_g",
    "carbohydrate_g": "carbohydrate_by_difference_g",
    "fat_g": "total_fat_g",
    "fiber_g": "fiber_total_dietary_g",
}
_PORTION_AGREEMENT = Decimal("0.0001")  # portions for one unit must give the same grams per unit


@dataclass
class FoodInfo:
    food_id: int
    description: str
    source_code: str
    values: dict[str, Decimal]  # core key -> per 100 g
    energy_method: str | None
    grams_per_unit: dict[int, Decimal | None]  # unit_id -> grams per 1 unit, or None if portions disagree
    portion_for_unit: dict[int, int]  # unit_id -> a representative portion id (for traceability)


@dataclass
class LineResult:
    position: int
    original_text: str
    grams: Decimal | None
    grams_method: str | None  # mass_unit | fdc_portion | None
    food_description: str | None
    reason: str  # ok | optional | unrecognized_ingredient | no_verified_food | no_quantity | quantity_range |
    #              unit_not_convertible | ambiguous_portion | to_taste
    contributions: dict[str, Decimal | None] = field(default_factory=dict)  # core key -> grams/kcal or None


@dataclass
class NutrientTotal:
    key: str
    label: str
    unit: str
    total: Decimal | None
    per_serving: Decimal | None
    status: str  # complete | partial | unavailable
    known_lines: int
    considered_lines: int
    estimated: bool

    @property
    def coverage(self) -> float:
        return self.known_lines / self.considered_lines if self.considered_lines else 0.0


@dataclass
class RecipeNutrition:
    recipe_servings: int | None
    requested_servings: int | None
    nutrients: list[NutrientTotal]
    lines: list[LineResult]
    sources: list[str]


def food_info(session: Session, food_ids: set[int]) -> dict[int, FoodInfo]:
    if not food_ids:
        return {}
    foods = {f.id: f for f in session.scalars(select(Food).where(Food.id.in_(food_ids)))}
    raw: dict[int, dict[str, Decimal]] = {fid: {} for fid in foods}
    for fid, code, amount in session.execute(
        select(FoodNutrient.food_id, Nutrient.code, FoodNutrient.amount_per_100g)
        .join(Nutrient, Nutrient.id == FoodNutrient.nutrient_id)
        .where(FoodNutrient.food_id.in_(food_ids))
    ):
        raw[fid][code] = amount
    per_unit: dict[int, dict[int, set[Decimal]]] = {fid: {} for fid in foods}
    portion_ids: dict[int, dict[int, int]] = {fid: {} for fid in foods}
    for p in session.scalars(
        select(FoodPortion).where(FoodPortion.food_id.in_(food_ids), FoodPortion.unit_id.is_not(None), FoodPortion.amount.is_not(None))
    ):
        g = (p.gram_weight / p.amount).quantize(_PORTION_AGREEMENT)
        per_unit[p.food_id].setdefault(p.unit_id, set()).add(g)  # type: ignore[arg-type]
        portion_ids[p.food_id].setdefault(p.unit_id, p.id)  # type: ignore[arg-type]
    info = {}
    for fid, food in foods.items():
        values: dict[str, Decimal] = {}
        energy = select_energy_kcal(raw[fid])
        if energy:
            values["energy_kcal"] = energy[0]
        for key, code in _CODE_FOR_KEY.items():
            if code in raw[fid]:
                values[key] = raw[fid][code]
        if values.get("carbohydrate_g", Decimal(0)) < 0:
            values["carbohydrate_g"] = Decimal(0)  # by-difference artefact; see module docstring
        info[fid] = FoodInfo(
            food_id=fid, description=food.description, source_code=food.data_source.code, values=values,
            energy_method=energy[1] if energy else None,
            grams_per_unit={u: (next(iter(gs)) if len(gs) == 1 else None) for u, gs in per_unit[fid].items()},
            portion_for_unit=portion_ids[fid],
        )
    return info


def _line_grams(line: RecipeIngredient, unit_kind: str | None, food: FoodInfo | None) -> tuple[Decimal | None, str | None, str]:
    """(grams, method, reason)."""
    if line.grams is not None and line.grams_method == "mass_unit":
        return line.grams, "mass_unit", "ok"
    if line.unit is not None and line.unit.code == "to_taste":
        return None, None, "to_taste"
    if line.quantity is None:
        return None, None, "no_quantity"
    if line.quantity_max is not None:
        return None, None, "quantity_range"
    if food is None:
        return None, None, "no_verified_food"
    if line.unit_id is None or unit_kind not in ("volume", "mass"):
        return None, None, "unit_not_convertible"
    if line.unit_id not in food.grams_per_unit:
        return None, None, "unit_not_convertible"
    per_unit = food.grams_per_unit[line.unit_id]
    if per_unit is None:
        return None, None, "ambiguous_portion"
    return line.quantity * per_unit, "fdc_portion", "ok"


def calculate_recipe_nutrition(session: Session, recipe: Recipe, requested_servings: int | None = None) -> RecipeNutrition:
    lines = list(recipe.ingredients)
    ingredient_ids = {ln.ingredient_id for ln in lines if ln.ingredient_id is not None}
    verified = dict(
        session.execute(
            select(IngredientFoodMapping.ingredient_id, IngredientFoodMapping.food_id).where(
                IngredientFoodMapping.ingredient_id.in_(ingredient_ids), IngredientFoodMapping.status == "verified"
            )
        ).all()
    ) if ingredient_ids else {}
    foods = food_info(session, set(verified.values()))
    unit_kinds = {u.id: u.kind for u in session.scalars(select(Unit))}

    results: list[LineResult] = []
    for ln in lines:
        food = foods.get(verified.get(ln.ingredient_id)) if ln.ingredient_id is not None else None  # type: ignore[arg-type]
        if ln.is_optional:
            results.append(LineResult(ln.position, ln.original_text, None, None, None, "optional"))
            continue
        if ln.ingredient_id is None:
            grams, method = (ln.grams, "mass_unit") if ln.grams is not None else (None, None)
            results.append(LineResult(ln.position, ln.original_text, grams, method, None, "unrecognized_ingredient",
                                      {k: None for k, _, _ in CORE_NUTRIENTS}))
            continue
        if food is None:
            grams, method = (ln.grams, "mass_unit") if ln.grams is not None else (None, None)
            results.append(LineResult(ln.position, ln.original_text, grams, method, None, "no_verified_food",
                                      {k: None for k, _, _ in CORE_NUTRIENTS}))
            continue
        grams, method, reason = _line_grams(ln, unit_kinds.get(ln.unit_id) if ln.unit_id else None, food)
        contributions: dict[str, Decimal | None] = {}
        for key, _, _ in CORE_NUTRIENTS:
            value = food.values.get(key)
            if value is None:
                contributions[key] = None
            elif value == 0:
                contributions[key] = Decimal(0)  # known zero, whatever the quantity
            elif grams is None:
                contributions[key] = None
            else:
                contributions[key] = grams * value / Decimal(100)
        results.append(LineResult(ln.position, ln.original_text, grams, method, food.description, reason, contributions))

    # Scaling and per-serving values need the recipe's own serving count; without it neither is defined.
    servings = (requested_servings or recipe.servings) if recipe.servings else None
    scale = Decimal(servings) / Decimal(recipe.servings) if servings and recipe.servings else Decimal(1)
    considered = [r for r in results if r.reason != "optional"]
    totals: list[NutrientTotal] = []
    for key, label, unit in CORE_NUTRIENTS:
        known = [r for r in considered if r.contributions.get(key) is not None]
        total = sum((r.contributions[key] for r in known), Decimal(0)) * scale if known else None  # type: ignore[misc]
        status = "unavailable" if not known else ("complete" if len(known) == len(considered) else "partial")
        estimated = any(r.grams_method == "fdc_portion" and r.contributions.get(key) for r in known)
        per_serving = total / Decimal(servings) if total is not None and servings else None
        totals.append(NutrientTotal(key, label, unit, total, per_serving, status, len(known), len(considered), estimated))

    sources = sorted({f.source_code for f in foods.values()})
    return RecipeNutrition(recipe.servings, servings, totals, results, sources)
