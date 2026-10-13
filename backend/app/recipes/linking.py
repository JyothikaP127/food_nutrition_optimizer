"""Link recipe ingredient lines and user-entered terms to catalogue ingredients.

Only EXACT matches on normalised names or aliases are accepted. Nothing is fuzzy-matched or guessed.
For a recipe line's ingredient text, these candidates are tried in order and the first exact hit wins:
  1. the whole text                     "Toor Dal (Split Pigeon Pea)"
  2. the text without parentheticals    "Toor Dal"
  3. each parenthetical on its own      "Split Pigeon Pea"
A line whose candidates match nothing stays unlinked (ingredient_id NULL).
"""

import re
from collections.abc import Iterable

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import Ingredient, IngredientAlias, RecipeIngredient

_PARENS_RE = re.compile(r"\(([^)]*)\)")


def normalise_term(text: str) -> str:
    """Lower-case, trim and collapse whitespace; drop trailing punctuation."""
    return " ".join((text or "").lower().replace(" ", " ").split()).strip(" .,;:-")


def candidate_terms(ingredient_text: str) -> list[str]:
    whole = normalise_term(ingredient_text)
    without_parens = normalise_term(_PARENS_RE.sub(" ", ingredient_text or ""))
    inside = [normalise_term(p) for p in _PARENS_RE.findall(ingredient_text or "")]
    seen: list[str] = []
    for term in [whole, without_parens, *inside]:
        if term and term not in seen:
            seen.append(term)
    return seen


def term_index(session: Session) -> dict[str, int]:
    """Every catalogue name and alias -> ingredient id (names and aliases are unique by construction)."""
    index = {name: iid for iid, name in session.execute(select(Ingredient.id, Ingredient.name))}
    index.update({alias: iid for iid, alias in session.execute(select(IngredientAlias.ingredient_id, IngredientAlias.alias))})
    return index


def resolve_terms(terms: Iterable[str], index: dict[str, int]) -> tuple[dict[str, int], list[str]]:
    """Map user-entered terms to ingredient ids. Returns (term -> id, unrecognised terms)."""
    resolved: dict[str, int] = {}
    unknown: list[str] = []
    for raw in terms:
        term = normalise_term(raw)
        if not term:
            continue
        iid = index.get(term) or next((index[c] for c in candidate_terms(raw) if c in index), None)
        if iid is None:
            if term not in unknown:
                unknown.append(term)
        else:
            resolved[term] = iid
    return resolved, unknown


def link_recipe_ingredients(session: Session, recipe_ids: Iterable[int] | None = None) -> tuple[int, int]:
    """Set ingredient_id on recipe lines that have none yet. Returns (lines linked now, lines examined).

    Existing links are never changed, so a link set by a later manual review is preserved.
    """
    index = term_index(session)
    stmt = select(RecipeIngredient.id, RecipeIngredient.ingredient_text).where(
        RecipeIngredient.ingredient_id.is_(None), RecipeIngredient.ingredient_text.is_not(None)
    )
    if recipe_ids is not None:
        stmt = stmt.where(RecipeIngredient.recipe_id.in_(list(recipe_ids)))
    rows = session.execute(stmt).all()
    updates = []
    for line_id, text in rows:
        iid = next((index[c] for c in candidate_terms(text) if c in index), None)
        if iid is not None:
            updates.append({"id": line_id, "ingredient_id": iid})
    for i in range(0, len(updates), 5000):
        session.execute(update(RecipeIngredient), updates[i : i + 5000])  # ORM bulk UPDATE by primary key
    # Bulk UPDATE by primary key doesn't refresh objects already loaded in this session; expire them
    # so later reads in the same session see the new links.
    changed = {u["id"] for u in updates}
    for obj in list(session.identity_map.values()):
        if isinstance(obj, RecipeIngredient) and obj.id in changed:
            session.expire(obj, ["ingredient_id", "ingredient"])
    session.flush()
    return len(updates), len(rows)


def refresh_stale_links(session: Session) -> int:
    """Clear or re-point links that the current catalogue no longer supports. Returns the number changed.

    A line keeps its link if any of its candidate terms still names that ingredient. Otherwise (e.g. the alias that
    linked it was removed from the catalogue) it gets the ingredient its terms now match, or none. Run it after a
    catalogue change that removes or moves aliases; it is opt-in because it does change existing links.
    """
    index = term_index(session)
    rows = session.execute(
        select(RecipeIngredient.id, RecipeIngredient.ingredient_text, RecipeIngredient.ingredient_id).where(
            RecipeIngredient.ingredient_id.is_not(None)
        )
    ).all()
    updates = []
    for line_id, text, current in rows:
        terms = [c for c in candidate_terms(text or "") if c in index]
        if current in {index[t] for t in terms}:
            continue
        updates.append({"id": line_id, "ingredient_id": index[terms[0]] if terms else None})
    for i in range(0, len(updates), 5000):
        session.execute(update(RecipeIngredient), updates[i : i + 5000])
    changed = {u["id"] for u in updates}
    for obj in list(session.identity_map.values()):
        if isinstance(obj, RecipeIngredient) and obj.id in changed:
            session.expire(obj, ["ingredient_id", "ingredient"])
    session.flush()
    return len(updates)
