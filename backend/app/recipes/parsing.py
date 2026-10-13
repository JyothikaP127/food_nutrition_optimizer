"""Parse recipe ingredient lines such as "1/2 cup Toor Dal (Split Pigeon Pea) - soaked".

Principles:
  * The original text is always kept by the caller; parsing only adds structure.
  * Nothing is guessed. Ambiguous quantities (e.g. "2-1 / 2 cups", a garbled machine translation),
    unknown units and non-Latin-script lines are left unparsed or partially parsed. A fraction written with
    spaces ("1 / 2 cup") is an unambiguous 1/2 and is read as such.
  * "Optional" is recognised as the whole preparation ("Cashews - optional") or as a parenthetical anywhere
    ("Cashews (optional) - chopped"); the parenthetical is removed from the name.
  * Grams are derived here only for mass units, using exact factors. Volume and count units need a
    verified food and a published portion weight, which happens later (Phase 4).
"""

import re
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

# Written unit -> unit code (see app.reference_data.UNITS). Lower-case keys.
UNIT_ALIASES = {
    "g": "g", "gm": "g", "gms": "g", "gram": "g", "grams": "g", "gr": "g",
    "kg": "kg", "kgs": "kg", "kilogram": "kg", "kilograms": "kg",
    "mg": "mg", "milligram": "mg", "milligrams": "mg",
    "oz": "oz", "ounce": "oz", "ounces": "oz",
    "lb": "lb", "lbs": "lb", "pound": "lb", "pounds": "lb",
    "ml": "ml", "millilitre": "ml", "millilitres": "ml", "milliliter": "ml", "milliliters": "ml",
    "l": "l", "litre": "l", "litres": "l", "liter": "l", "liters": "l",
    "tsp": "tsp", "teaspoon": "tsp", "teaspoons": "tsp",
    "tbsp": "tbsp", "tbs": "tbsp", "tablespoon": "tbsp", "tablespoons": "tbsp",
    "cup": "cup", "cups": "cup",
    "clove": "clove", "cloves": "clove",
    "sprig": "sprig", "sprigs": "sprig",
    "pinch": "pinch", "pinches": "pinch",
    "inch": "inch", "inches": "inch",
}

# Exact gram factors for mass units (must match app.reference_data.UNITS).
GRAMS_PER_MASS_UNIT = {
    "g": Decimal("1"), "kg": Decimal("1000"), "mg": Decimal("0.001"),
    "oz": Decimal("28.349523125"), "lb": Decimal("453.59237"),
}

# Count-type units that are also ingredient names: "2 Cloves (Laung)" is the spice, not "2 clove of (Laung)".
NAME_LIKE_UNITS = {"clove", "sprig", "pinch", "inch"}
_TRAILING_TO_TASTE_RE = re.compile(r"\s+(to taste|as required|as needed)$", re.IGNORECASE)

TO_TASTE_PHRASES = {"to taste", "as per taste", "as required", "as needed", "as per requirement", "for garnish"}
OPTIONAL_PHRASES = {"optional"}

_UNICODE_FRACTIONS = {"½": "1/2", "¼": "1/4", "¾": "3/4", "⅓": "1/3", "⅔": "2/3", "⅛": "1/8"}
_NUMBER = r"(?:\d+\s+\d+\s*/\s*\d+|\d+\s*/\s*\d+|\d+(?:\.\d+)?)"
_QUANTITY_RE = re.compile(rf"^\s*(?P<q1>{_NUMBER})(?:\s*(?:-|to|–)\s*(?P<q2>{_NUMBER}))?(?=\s|$)")
_LEADING_NUMBER_JUNK_RE = re.compile(r"^[\d\s/.\-–]+")
_OPTIONAL_PAREN_RE = re.compile(r"\s*\(\s*optional\s*\)", re.IGNORECASE)
_NON_LATIN_LETTER_RE = re.compile(r"[ऀ-෿]")  # Devanagari and other Indic scripts


@dataclass(frozen=True)
class ParsedIngredient:
    original_text: str
    quantity: Decimal | None = None
    quantity_max: Decimal | None = None
    unit_code: str | None = None
    unit_text: str | None = None
    name: str | None = None
    preparation: str | None = None
    is_optional: bool = False
    parse_status: str = "unparsed"  # parsed | partial | unparsed

    @property
    def grams(self) -> Decimal | None:
        """Exact grams for a single mass quantity; None for ranges, volumes, counts and unknown units."""
        if self.quantity is None or self.quantity_max is not None or self.unit_code not in GRAMS_PER_MASS_UNIT:
            return None
        return self.quantity * GRAMS_PER_MASS_UNIT[self.unit_code]


def _to_decimal(text: str) -> Decimal | None:
    """Exact value of "1", "0.5", "1/2", "1 / 2" or "1 1/2"; None if unreadable (e.g. a zero denominator)."""
    text = re.sub(r"\s*/\s*", "/", text)
    try:
        total = sum((Fraction(part) for part in text.split()), Fraction(0))
    except (ValueError, ZeroDivisionError):
        return None
    return Decimal(total.numerator) / Decimal(total.denominator)


def _mixed_number(m: re.Match[str]) -> str:
    whole, num, den = (int(g) for g in m.groups())
    return f"{whole} {num}/{den}" if 0 < num < den else m.group(0)


def split_ingredient_list(text: str) -> list[str]:
    """Split a comma-separated ingredient list, ignoring commas inside parentheses."""
    items, depth, current = [], 0, []
    for ch in text or "":
        if ch in "([":
            depth += 1
        elif ch in ")]" and depth:
            depth -= 1
        if ch == "," and depth == 0:
            items.append("".join(current))
            current = []
        else:
            current.append(ch)
    items.append("".join(current))
    return [i.strip() for i in items if i.strip()]


def parse_ingredient_line(text: str) -> ParsedIngredient:
    original = text.strip()
    if not original or _NON_LATIN_LETTER_RE.search(original):
        return ParsedIngredient(original_text=original)  # unparsed: keep text only

    working = original
    for symbol, ascii_fraction in _UNICODE_FRACTIONS.items():
        working = working.replace(symbol, f" {ascii_fraction}")
    working = re.sub(r"\s+", " ", working).strip()

    # Hyphenated mixed number "1-1/2" (a common recipe convention for 1 1/2). Only this exact form,
    # with a proper fraction, is accepted; spaced variants like "2-1 / 2" stay ambiguous.
    working = re.sub(r"^(\d+)-(\d+)/(\d+)(?=\s)", _mixed_number, working)

    quantity = quantity_max = None
    ambiguous_quantity = False
    m = _QUANTITY_RE.match(working)
    if m:
        quantity = _to_decimal(m.group("q1"))
        quantity_max = _to_decimal(m.group("q2")) if m.group("q2") else None
        if quantity is None or (m.group("q2") and (quantity_max is None or quantity_max < quantity)):
            quantity = quantity_max = None  # unreadable number or invalid range: don't guess what was meant
            ambiguous_quantity = True
        rest = working[m.end():].strip()
        if quantity == 0:
            quantity = quantity_max = None
            ambiguous_quantity = True
        if ambiguous_quantity:  # drop the rest of the unreadable number too ("2-1 / 2 cups" -> "cups")
            rest = _LEADING_NUMBER_JUNK_RE.sub("", rest).strip()
    elif re.match(r"^\s*\d", working):
        ambiguous_quantity = True  # starts with a number we couldn't read (e.g. "2-1 / 2 cups")
        rest = _LEADING_NUMBER_JUNK_RE.sub("", working).strip()
    else:
        rest = working

    # "Name - preparation" (the first " - " after the quantity; hyphenated words are untouched)
    main, _, preparation = rest.partition(" - ")
    preparation = preparation.strip() or None
    is_optional = False
    to_taste = False
    if _OPTIONAL_PAREN_RE.search(main):
        is_optional, main = True, _OPTIONAL_PAREN_RE.sub("", main).strip()
    if preparation and _OPTIONAL_PAREN_RE.search(preparation):
        is_optional, preparation = True, _OPTIONAL_PAREN_RE.sub("", preparation).strip(" ,") or None
    if preparation is None and _TRAILING_TO_TASTE_RE.search(main):  # "Salt to taste" without a dash
        preparation = _TRAILING_TO_TASTE_RE.search(main).group(1)
        main = _TRAILING_TO_TASTE_RE.sub("", main)
    if preparation:
        lowered = preparation.lower()
        if lowered in OPTIONAL_PHRASES:
            is_optional, preparation = True, None
        elif lowered in TO_TASTE_PHRASES:
            to_taste = True

    unit_code = unit_text = None
    first, _, rest = main.partition(" ")
    candidate = UNIT_ALIASES.get(first.lower().rstrip("."))
    if candidate and rest and not (candidate in NAME_LIKE_UNITS and rest.lstrip().startswith("(")):
        unit_text, unit_code, main = first, candidate, rest.strip()
    if to_taste and quantity is None and unit_code is None:
        unit_code = "to_taste"

    name = main.strip(" .") or None
    if name is None:
        status = "unparsed"
    elif ambiguous_quantity or (quantity is None and not to_taste):
        status = "partial"
    else:
        status = "parsed"
    return ParsedIngredient(
        original_text=original, quantity=quantity, quantity_max=quantity_max, unit_code=unit_code,
        unit_text=unit_text, name=name, preparation=preparation, is_optional=is_optional, parse_status=status,
    )
