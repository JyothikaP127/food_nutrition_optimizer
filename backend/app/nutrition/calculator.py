"""Recipe nutrition from structured quantities, verified ingredient->food mappings and USDA values.

Grams for a line come only from (each converted line also reports its `basis`, for auditing):
  * 'mass_unit'          exact: the quantity is in g/kg/mg/oz/lb (already stored on the line)
  * 'fdc_portion'        estimated: a single quantity in a unit for which USDA publishes a gram weight for the
                         line's VERIFIED food: a household volume unit (cup, tbsp, tsp, fl oz) matched at import, or a
                         count word (clove, sprig) that is exactly the USDA portion modifier ("clove", "cloves").
                         If the food's portions for that unit disagree (e.g. "tsp, ground" vs "tsp, whole"), nothing
                         is chosen ('ambiguous_portion').
  * 'fdc_portion_scaled' estimated: a volume unit the food has no portion for (e.g. tbsp when USDA lists a cup),
                         converted with exact US volume definitions and the food's density implied by its published
                         volume portions, used only if ALL of those portions agree within 1%.
Nothing else is converted: ranges, counts without a published weight ("2 onions": USDA lists small/medium/large,
and the recipe doesn't say which), "to taste", unlinked or unverified ingredients and foods without the nutrient
leave that nutrient UNKNOWN for the line, never zero.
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

from app.importers.fdc import match_portion_unit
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
_DENSITY_TOLERANCE = Decimal("0.01")  # volume portions must imply the same density within 1%
# Count units whose USDA portion modifier must match exactly (singular or plural) to use a published weight.
_COUNT_MODIFIERS = {"clove": ("clove", "cloves"), "sprig": ("sprig", "sprigs")}
ESTIMATED_METHODS = ("fdc_portion", "fdc_portion_scaled")


@dataclass
class FoodInfo:
    food_id: int
    description: str
    source_code: str
    values: dict[str, Decimal]  # core key -> per 100 g
    energy_method: str | None
    grams_per_unit: dict[int, Decimal | None]  # unit_id -> grams per 1 unit, or None if portions disagree
    portion_for_unit: dict[int, int]  # unit_id -> a representative portion id (for traceability)
    basis_for_unit: dict[int, str] = field(default_factory=dict)  # unit_id -> "USDA portion: 1 cup = 244 g"
    count_grams: dict[str, Decimal | None] = field(default_factory=dict)  # unit code -> grams per 1, None if disagree
    count_basis: dict[str, str] = field(default_factory=dict)
    density_g_per_ml: Decimal | None = None  # from agreeing volume portions; None if absent or disagreeing
    density_basis: str | None = None
    has_volume_portions: bool = False


@dataclass
class LineResult:
    position: int
    original_text: str
    grams: Decimal | None
    grams_method: str | None  # mass_unit | fdc_portion | fdc_portion_scaled | None
    food_description: str | None
    reason: str  # ok | optional | unrecognized_ingredient | no_verified_food | no_quantity | quantity_range |
    #              unit_not_convertible | ambiguous_portion | to_taste
    contributions: dict[str, Decimal | None] = field(default_factory=dict)  # core key -> grams/kcal or None
    basis: str | None = None  # how grams were obtained, e.g. "USDA portion: 1 clove = 3 g"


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
    # unit -> {grams per unit rounded for the agreement check: exact grams per unit (first portion)}
    per_unit: dict[int, dict[int, dict[Decimal, Decimal]]] = {fid: {} for fid in foods}
    portion_ids: dict[int, dict[int, int]] = {fid: {} for fid in foods}
    basis_for_unit: dict[int, dict[int, str]] = {fid: {} for fid in foods}
    count_g: dict[int, dict[str, dict[Decimal, Decimal]]] = {fid: {} for fid in foods}
    count_basis: dict[int, dict[str, str]] = {fid: {} for fid in foods}
    densities: dict[int, list[tuple[Decimal, str]]] = {fid: [] for fid in foods}
    units = {u.id: u for u in session.scalars(select(Unit))}
    unit_id_by_code = {u.code: u.id for u in units.values()}
    portions = session.scalars(
        select(FoodPortion).where(FoodPortion.food_id.in_(food_ids), FoodPortion.amount.is_not(None))
        .order_by(FoodPortion.food_id, FoodPortion.seq_num, FoodPortion.id)
    )
    for p in portions:
        amount = p.amount
        measure = p.modifier or p.source_unit_name or ""
        label = f"USDA portion: {amount.normalize():f} {measure} = {p.gram_weight.normalize():f} g".replace("  ", " ")
        # Portions stored before the importer recognised "tablespoon"/"teaspoon" are matched with the same rule here.
        matched = match_portion_unit(p.source_unit_name, p.modifier) if p.unit_id is None else None
        unit_id = p.unit_id if p.unit_id is not None else (unit_id_by_code.get(matched[0]) if matched else None)
        if unit_id is not None:
            exact = p.gram_weight / amount
            per_unit[p.food_id].setdefault(unit_id, {}).setdefault(exact.quantize(_PORTION_AGREEMENT), exact)
            portion_ids[p.food_id].setdefault(unit_id, p.id)
            basis_for_unit[p.food_id].setdefault(unit_id, label)
            unit = units.get(unit_id)
            if unit is not None and unit.kind == "volume" and unit.milliliters_per_unit:
                densities[p.food_id].append((p.gram_weight / (amount * unit.milliliters_per_unit), label))
        else:
            modifier = (p.modifier or "").strip().lower()
            for code, words in _COUNT_MODIFIERS.items():
                if modifier in words:
                    exact = p.gram_weight / amount
                    count_g[p.food_id].setdefault(code, {}).setdefault(exact.quantize(_PORTION_AGREEMENT), exact)
                    count_basis[p.food_id].setdefault(code, label)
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
        density, density_basis = _agreeing_density(densities[fid])
        info[fid] = FoodInfo(
            food_id=fid, description=food.description, source_code=food.data_source.code, values=values,
            energy_method=energy[1] if energy else None,
            grams_per_unit={u: (next(iter(gs.values())) if len(gs) == 1 else None) for u, gs in per_unit[fid].items()},
            portion_for_unit=portion_ids[fid],
            basis_for_unit=basis_for_unit[fid],
            count_grams={c: (next(iter(gs.values())) if len(gs) == 1 else None) for c, gs in count_g[fid].items()},
            count_basis=count_basis[fid],
            density_g_per_ml=density,
            density_basis=density_basis,
            has_volume_portions=bool(densities[fid]),
        )
    return info


def _agreeing_density(values: list[tuple[Decimal, str]]) -> tuple[Decimal | None, str | None]:
    """The food's density (g/ml) if all its volume portions agree within 1%, else None."""
    if not values:
        return None, None
    lo, hi = min(v for v, _ in values), max(v for v, _ in values)
    if hi - lo > lo * _DENSITY_TOLERANCE:
        return None, None
    return values[0][0], values[0][1]  # the first published portion (lowest seq_num), for traceability


def _line_grams(line: RecipeIngredient, food: FoodInfo | None) -> tuple[Decimal | None, str | None, str, str | None]:
    """(grams, method, reason, basis)."""
    if line.grams is not None and line.grams_method == "mass_unit":
        return line.grams, "mass_unit", "ok", "mass unit (exact)"
    unit = line.unit
    if unit is not None and unit.code == "to_taste":
        return None, None, "to_taste", None
    if line.quantity is None:
        return None, None, "no_quantity", None
    if line.quantity_max is not None:
        return None, None, "quantity_range", None
    if food is None:
        return None, None, "no_verified_food", None
    if unit is None:
        return None, None, "unit_not_convertible", None
    if unit.kind == "count":
        if unit.code not in food.count_grams:
            return None, None, "unit_not_convertible", None
        per = food.count_grams[unit.code]
        if per is None:
            return None, None, "ambiguous_portion", None
        return line.quantity * per, "fdc_portion", "ok", food.count_basis.get(unit.code)
    if unit.kind != "volume":
        return None, None, "unit_not_convertible", None
    if unit.id in food.grams_per_unit:
        per = food.grams_per_unit[unit.id]
        if per is None:
            return None, None, "ambiguous_portion", None
        return line.quantity * per, "fdc_portion", "ok", food.basis_for_unit.get(unit.id)
    if food.density_g_per_ml is not None and unit.milliliters_per_unit:
        grams = line.quantity * unit.milliliters_per_unit * food.density_g_per_ml
        basis = f"scaled to {unit.code} with US volume definitions from {food.density_basis}"
        return grams, "fdc_portion_scaled", "ok", basis
    return None, None, ("ambiguous_portion" if food.has_volume_portions else "unit_not_convertible"), None


def calculate_recipe_nutrition(
    session: Session,
    recipe: Recipe,
    requested_servings: int | None = None,
    *,
    mapping_statuses: tuple[str, ...] = ("verified",),
) -> RecipeNutrition:
    """Nutrition for one recipe. `mapping_statuses` is ("verified",) everywhere in the app; only the local
    evaluation command adds "proposed", to estimate the effect of approving the proposed mappings (a proposed
    mapping then replaces a verified one for the same ingredient, as approving it would)."""
    lines = list(recipe.ingredients)
    ingredient_ids = {ln.ingredient_id for ln in lines if ln.ingredient_id is not None}
    rows = session.execute(
        select(IngredientFoodMapping.ingredient_id, IngredientFoodMapping.food_id, IngredientFoodMapping.status).where(
            IngredientFoodMapping.ingredient_id.in_(ingredient_ids), IngredientFoodMapping.status.in_(mapping_statuses)
        )
    ).all() if ingredient_ids else []
    verified = {iid: fid for iid, fid, st in sorted(rows, key=lambda r: r[2] == "proposed")}  # proposed last = wins
    foods = food_info(session, set(verified.values()))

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
        grams, method, reason, basis = _line_grams(ln, food)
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
        results.append(LineResult(ln.position, ln.original_text, grams, method, food.description, reason, contributions, basis))

    # Scaling and per-serving values need the recipe's own serving count; without it neither is defined.
    servings = (requested_servings or recipe.servings) if recipe.servings else None
    scale = Decimal(servings) / Decimal(recipe.servings) if servings and recipe.servings else Decimal(1)
    considered = [r for r in results if r.reason != "optional"]
    totals: list[NutrientTotal] = []
    for key, label, unit in CORE_NUTRIENTS:
        known = [r for r in considered if r.contributions.get(key) is not None]
        total = sum((r.contributions[key] for r in known), Decimal(0)) * scale if known else None  # type: ignore[misc]
        status = "unavailable" if not known else ("complete" if len(known) == len(considered) else "partial")
        estimated = any(r.grams_method in ESTIMATED_METHODS and r.contributions.get(key) for r in known)
        per_serving = total / Decimal(servings) if total is not None and servings else None
        totals.append(NutrientTotal(key, label, unit, total, per_serving, status, len(known), len(considered), estimated))

    sources = sorted({f.source_code for f in foods.values()})
    return RecipeNutrition(recipe.servings, servings, totals, results, sources)
