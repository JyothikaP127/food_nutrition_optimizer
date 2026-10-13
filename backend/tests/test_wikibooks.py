"""C6: Wikibooks importer, on FIXTURE snapshots (no network). The wikitext below is written for these tests in the
shape of Wikibooks Cookbook pages; it is not copied from Wikibooks."""

import json
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.importers.wikibooks import (
    EXPECTED_LICENCE_URL,
    SOURCE_CODE,
    WikibooksError,
    clean_inline,
    import_snapshot,
    licence_problems,
    parse_page,
)
from app.models import DataSource, Recipe, RecipeIngredient, RecipeInstruction

GOOD = """__NOTOC__{{Recipe summary
| Category = Fixture recipes
| Servings = 4
| Time = 1 hour 15 minutes
}}
{{recipe}} | [[Cookbook:Cuisine of India|Cuisine of India]]

'''Fixture rice''' is a [[w:Fixture|fixture]] dish.<ref>a note</ref>

== Ingredients ==
=== For the rice ===
*2 [[Cookbook:Cup|cups]] cooked [[Cookbook:Rice|rice]]
*½ tsp [[Cookbook:Turmeric|turmeric]] <!-- hidden -->
*1 [[Cookbook:Tablespoon|tbsp]] [[Cookbook:Ghee|ghee]] (optional)

== Procedure ==
#Heat the '''ghee''' in a [[Cookbook:Frying Pan|pan]].
#Add the rice. See [http://example.org video].
#:A continuation note that is not a step.

== Notes, tips, and variations ==
*Not an ingredient.
[[File:Fixture.jpg|thumb|An image]]
[[Category:Indian recipes]]
"""


def page(pageid: int, title: str = "Cookbook:Fixture Rice", revid: int = 100, wikitext: str = GOOD, talk: str | None = None) -> dict:  # type: ignore[type-arg]
    return {"title": title, "pageid": pageid, "revid": revid, "timestamp": "2026-02-03T02:37:04Z", "wikitext": wikitext,
            "talk_wikitext": talk}


def write_snapshot(tmp_path: Path, pages: list[dict], rights_url: str = EXPECTED_LICENCE_URL, name: str = "snap.json") -> Path:  # type: ignore[type-arg]
    path = tmp_path / name
    path.write_text(json.dumps({"manifest_version": "fixture", "fetched_at": "2026-10-14T00:00:00+00:00",
                                "api": "https://en.wikibooks.org/w/api.php",
                                "rights": {"url": rights_url, "text": "fixture"}, "pages": pages}), encoding="utf-8")
    return path


# --- Parsing ------------------------------------------------------------------------------------------------------

def test_parse_page_extracts_only_ingredients_and_numbered_steps() -> None:
    parsed = parse_page("Cookbook:Fixture Rice", GOOD)
    assert parsed.title == "Fixture Rice"
    assert parsed.description == "Fixture rice is a fixture dish."
    assert parsed.ingredients == ["2 cups cooked rice", "½ tsp turmeric", "1 tbsp ghee (optional)"]
    assert parsed.steps == ["Heat the ghee in a pan.", "Add the rice. See video."]
    assert (parsed.servings, parsed.total_minutes, parsed.problems) == (4, 75, [])


@pytest.mark.parametrize(
    ("raw", "clean"),
    [("[[Cookbook:Rice|rice]]", "rice"), ("[[Cookbook:Salt]]", "Salt"), ("{{a|{{b}}}}x", "x"),
     ("[[File:x.jpg|thumb|cap]]y", "y"), ("[https://e.org/x label] z", "label z"), ("a&nbsp;b<br/>c", "a b c")],
)
def test_clean_inline(raw: str, clean: str) -> None:
    assert clean_inline(raw) == clean


def test_ambiguous_times_are_not_guessed() -> None:
    text = GOOD.replace("1 hour 15 minutes", "about an hour")
    assert parse_page("Cookbook:X", text).total_minutes is None


@pytest.mark.parametrize(
    ("wikitext", "talk", "problem"),
    [
        (GOOD + "{{copyvio}}", None, "deletion/copyright template"),
        (GOOD + "This text is used with permission of the author.", None, "manual licence review"),
        (GOOD, "== Wikipedia:Fixture authors and history ==", "talk page"),
        (GOOD, "This was imported from another site.", "talk page"),
    ],
)
def test_provenance_red_flags_are_detected(wikitext: str, talk: str | None, problem: str) -> None:
    assert any(problem in p for p in licence_problems(page(1, wikitext=wikitext, talk=talk)))


def test_harmless_talk_pages_pass() -> None:
    assert licence_problems(page(1, talk="Could this be removed from the vegan cookbook? What milk is used?")) == []


# --- Import -------------------------------------------------------------------------------------------------------

def counts(db: Session) -> tuple[int, int, int]:
    return tuple(db.scalar(select(func.count()).select_from(m)) for m in (Recipe, RecipeIngredient, RecipeInstruction))  # type: ignore[return-value]


def test_import_creates_pending_recipes_with_full_attribution(db_session: Session, tmp_path: Path) -> None:
    report = import_snapshot(db_session, write_snapshot(tmp_path, [page(11)]))
    assert report.imported == ["Cookbook:Fixture Rice"]
    source = db_session.scalars(select(DataSource).where(DataSource.code == SOURCE_CODE)).one()
    assert (source.publication_status, source.permission_status) == ("pending_review", "unreviewed")
    assert source.license_url == "https://creativecommons.org/licenses/by-sa/4.0/"
    recipe = db_session.scalars(select(Recipe).where(Recipe.source_recipe_id == "11")).one()
    assert recipe.publication_status == "pending_review" and recipe.slug == "fixture-rice-wikibooks-11"
    assert recipe.source_url == "https://en.wikibooks.org/w/index.php?title=Cookbook%3AFixture_Rice&oldid=100"
    for part in ("oldid=100", "action=history", "CC BY-SA 4.0", "creativecommons.org/licenses/by-sa/4.0", "Changes:", "2026-02-03"):
        assert part in (recipe.attribution_text or "")
    lines = sorted(recipe.ingredients, key=lambda ln: ln.position)
    assert [ln.original_text for ln in lines] == ["2 cups cooked rice", "½ tsp turmeric", "1 tbsp ghee (optional)"]
    assert lines[2].is_optional and [s.text for s in recipe.instructions][0] == "Heat the ghee in a pan."
    assert recipe.release is not None and len(recipe.release.sha256 or "") == 64


def test_reimport_is_idempotent(db_session: Session, tmp_path: Path) -> None:
    path = write_snapshot(tmp_path, [page(12)])
    import_snapshot(db_session, path)
    before = counts(db_session)
    report = import_snapshot(db_session, path)
    assert report.unchanged == ["Cookbook:Fixture Rice"] and report.imported == [] and counts(db_session) == before


def test_newer_revisions_are_reported_not_applied_unless_requested(db_session: Session, tmp_path: Path) -> None:
    import_snapshot(db_session, write_snapshot(tmp_path, [page(13)]))
    recipe = db_session.scalars(select(Recipe).where(Recipe.source_recipe_id == "13")).one()
    recipe.publication_status = "excluded"  # a reviewer's decision must survive any re-import
    db_session.flush()
    changed = GOOD.replace("2 [[Cookbook:Cup|cups]] cooked", "3 [[Cookbook:Cup|cups]] cooked")
    newer = write_snapshot(tmp_path, [page(13, revid=200, wikitext=changed)], name="newer.json")
    report = import_snapshot(db_session, newer)
    assert report.changed_upstream and report.updated == []
    assert recipe.source_url.endswith("oldid=100") and sorted(recipe.ingredients, key=lambda x: x.position)[0].original_text.startswith("2")
    report = import_snapshot(db_session, newer, update_existing=True)
    db_session.refresh(recipe)
    assert report.updated == ["Cookbook:Fixture Rice"] and recipe.source_url.endswith("oldid=200")
    assert sorted(recipe.ingredients, key=lambda x: x.position)[0].original_text.startswith("3")
    assert recipe.publication_status == "excluded"


def test_import_never_changes_a_reviewed_source(db_session: Session, tmp_path: Path) -> None:
    import_snapshot(db_session, write_snapshot(tmp_path, [page(14)]))
    source = db_session.scalars(select(DataSource).where(DataSource.code == SOURCE_CODE)).one()
    source.permission_status = "rejected"
    db_session.flush()
    import_snapshot(db_session, write_snapshot(tmp_path, [page(15, title="Cookbook:Other")], name="b.json"))
    db_session.refresh(source)
    assert (source.permission_status, source.publication_status) == ("rejected", "pending_review")


def test_unsafe_or_malformed_pages_are_skipped_with_reasons(db_session: Session, tmp_path: Path) -> None:
    pages = [
        page(21, title="Cookbook:No Steps", wikitext=GOOD.replace("#Heat", "Heat").replace("#Add", "Add")),
        page(22, title="Cookbook:Flagged", talk="History from en:wikipedia, article since deleted."),
        page(23, title="Cookbook:Copyvio", wikitext=GOOD + "{{copyvio|url}}"),
        {"title": "Cookbook:Gone", "missing": True},
        {**page(24, title="Cookbook:No Revision"), "revid": None},
        page(25, title="Cookbook:Good"),
        page(25, title="Cookbook:Good duplicate"),
    ]
    report = import_snapshot(db_session, write_snapshot(tmp_path, pages))
    assert report.imported == ["Cookbook:Good"]
    assert set(report.skipped) == {"Cookbook:No Steps", "Cookbook:Flagged", "Cookbook:Copyvio", "Cookbook:Gone",
                                   "Cookbook:No Revision", "Cookbook:Good duplicate"}
    assert "provenance incomplete" in report.skipped["Cookbook:No Revision"][0]


def test_a_snapshot_under_another_licence_is_refused(db_session: Session, tmp_path: Path) -> None:
    with pytest.raises(WikibooksError, match="site licence"):
        import_snapshot(db_session, write_snapshot(tmp_path, [page(31)], rights_url="https://example.org/other-licence"))
    assert db_session.scalars(select(DataSource).where(DataSource.code == SOURCE_CODE)).one_or_none() is None


def test_both_recipe_summary_spellings_are_read() -> None:
    assert parse_page("Cookbook:X", GOOD.replace("{{Recipe summary", "{{recipesummary")).servings == 4


def test_update_reapplies_the_same_revision(db_session: Session, tmp_path: Path) -> None:
    path = write_snapshot(tmp_path, [page(41)])
    import_snapshot(db_session, path)
    assert import_snapshot(db_session, path, update_existing=True).updated == ["Cookbook:Fixture Rice"]
