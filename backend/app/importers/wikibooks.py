"""Wikibooks Cookbook importer (checkpoint C6). Imports recipes as PENDING REVIEW: never publishes anything.

Licence (verified 2026-10-14; docs/DATA_SOURCES.md §3): Wikibooks text is available under CC BY-SA 4.0 (most of it
also GFDL). Reuse requires a link to the page (or a stable copy), a licence notice, indicating changes, and
share-alike for modified text. Some pages carry imported text with extra requirements, noted on the page or its
talk page. Media files have their own licences and are never imported.

Two stages, so imports are reproducible and auditable:
  fetch   (network) pins every page in wikibooks_manifest.py to its current revision and writes a snapshot
          (wikitext, page id, revision id + timestamp, talk page, site licence) to data/raw/wikibooks/ (git-ignored).
  import  (no network) reads a snapshot and stores each acceptable page as a 'pending_review' recipe.

A page is SKIPPED (reported, not imported) if: the snapshot's site licence isn't CC BY-SA 4.0; the page or its talk page
mentions imported text, extra licence/attribution terms, permission or copyright notices; it has deletion/copyright
templates; or it lacks an ingredient list or numbered steps. An existing recipe is never overwritten silently: the same
revision is left unchanged, a newer revision is reported and only applied with --update (which also re-applies an
improved parser to the same revision); publication status is never changed by this importer.

Usage (from backend/):
    python -m app.importers.wikibooks fetch
    python -m app.importers.wikibooks import [--snapshot PATH] [--update] [--allow-remote]
Then record a permission review (python -m app.sources) before anything can become visible.
"""

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.config import BACKEND_DIR, get_settings
from app.db import create_db_engine
from app.importers.mendeley_recipes import slugify
from app.importers.wikibooks_manifest import MANIFEST_VERSION, PAGES
from app.models import Cuisine, DataSource, DataSourceRelease, Recipe, RecipeIngredient, RecipeInstruction
from app.recipes.linking import link_recipe_ingredients
from app.recipes.parsing import parse_ingredient_line
from app.reference_data import seed_reference_data, units_by_code

SOURCE_CODE = "wikibooks_cookbook"
API_URL = "https://en.wikibooks.org/w/api.php"
SITE_URL = "https://en.wikibooks.org"
EXPECTED_LICENCE_URL = "https://creativecommons.org/licenses/by-sa/4.0/deed.en"
LICENCE_NAME = "CC BY-SA 4.0"
USER_AGENT = "FoodIntelligenceCourseProject/0.1 (non-commercial academic project; recipe import with attribution)"
DEFAULT_SNAPSHOT = BACKEND_DIR / "data" / "raw" / "wikibooks" / "snapshot.json"
CHANGES_NOTE = ("Changes: ingredient list and numbered steps extracted from the wiki page; links, formatting, notes, "
                "images and external links removed; quantities parsed for nutrition estimates.")

SOURCE_RECORD = dict(
    code=SOURCE_CODE,
    name="Wikibooks Cookbook",
    kind="recipes",
    publisher="Wikibooks contributors (hosted by the Wikimedia Foundation)",
    homepage_url=f"{SITE_URL}/wiki/Cookbook:Cuisine_of_India",
    license_name=LICENCE_NAME,
    license_url="https://creativecommons.org/licenses/by-sa/4.0/",
    attribution_text="Recipes from the Wikibooks Cookbook (en.wikibooks.org), by Wikibooks contributors, CC BY-SA 4.0.",
    rights_notes=(
        "Text: CC BY-SA 4.0 (site licence, verified 2026-10-14 via the Wikibooks copyright page and API rightsinfo); much "
        "of it also GFDL. Obligations: link to the page or a stable copy (we store a revision permalink and the history "
        "link), licence notice, indicate changes, share-alike for adapted text. Pages or talk pages mentioning imported "
        "text or extra terms are skipped for manual review. Media (images) have separate licences and are NOT imported. "
        "Publication requires a recorded permission review (python -m app.sources)."
    ),
)


class WikibooksError(RuntimeError):
    pass


# --- Wikitext -> plain text ---------------------------------------------------------------------------------------

_COMMENT = re.compile(r"<!--.*?-->", re.S)
_REF = re.compile(r"<ref[^>/]*/>|<ref[^>]*>.*?</ref>", re.S | re.I)
_TEMPLATE = re.compile(r"\{\{[^{}]*\}\}")
_FILE_LINK = re.compile(r"\[\[(?:File|Image|Media):[^\[\]]*(?:\[\[[^\]]*\]\][^\[\]]*)*\]\]", re.I)
_LINK = re.compile(r"\[\[([^\[\]|]+)(?:\|([^\[\]]*))?\]\]")
_EXT_LINK = re.compile(r"\[(?:https?:)?//[^\s\]]+(?:\s+([^\]]*))?\]")
_TAG = re.compile(r"<[^>]+>")
_NAMESPACE = re.compile(r"^(?:Cookbook|w|wikipedia|wikt|Category):", re.I)


def _strip_templates(text: str) -> str:
    previous = None
    while previous != text:  # nested templates: remove innermost first
        previous, text = text, _TEMPLATE.sub("", text)
    return text


def clean_inline(text: str) -> str:
    text = _COMMENT.sub("", text)
    text = _REF.sub("", text)
    text = _strip_templates(text)
    text = _FILE_LINK.sub("", text)
    text = _LINK.sub(lambda m: m.group(2) if m.group(2) is not None else _NAMESPACE.sub("", m.group(1)), text)
    text = _EXT_LINK.sub(lambda m: m.group(1) or "", text)
    text = re.sub(r"'{2,}", "", text)
    text = _TAG.sub(" ", text).replace("&nbsp;", " ")
    return " ".join(text.split()).strip(" ;")


_HEADING = re.compile(r"^(={2,6})\s*(.*?)\s*\1\s*$")
_INGREDIENT_HEADING = re.compile(r"ingredient", re.I)
_STEP_HEADING = re.compile(r"procedure|method|preparation|direction|instruction|steps", re.I)


@dataclass
class ParsedPage:
    title: str
    description: str | None
    ingredients: list[str]
    steps: list[str]
    servings: int | None
    total_minutes: int | None
    problems: list[str] = field(default_factory=list)


def _summary_params(wikitext: str) -> dict[str, str]:
    match = re.search(r"\{\{\s*Recipe ?summary(.*?)\}\}", wikitext, re.S | re.I)  # both spellings are used
    params: dict[str, str] = {}
    if match:
        for part in match.group(1).split("|"):
            key, sep, value = part.partition("=")
            if sep:
                params[key.strip().lower()] = clean_inline(value)
    return params


def _minutes(text: str | None) -> int | None:
    """Only an unambiguous "N minutes" / "N hours" / "N hours M minutes" is read; anything else stays unknown."""
    if not text:
        return None
    m = re.fullmatch(r"(?:(\d+)\s*(?:hours?|hrs?))?\s*(?:(\d+)\s*(?:minutes?|mins?))?", text.strip().lower())
    if not m or not (m.group(1) or m.group(2)):
        return None
    return int(m.group(1) or 0) * 60 + int(m.group(2) or 0)


def parse_page(title: str, wikitext: str) -> ParsedPage:
    display = title.removeprefix("Cookbook:").strip()
    params = _summary_params(wikitext)
    servings = int(params["servings"]) if params.get("servings", "").isdigit() and int(params["servings"]) > 0 else None
    ingredients: list[str] = []
    steps: list[str] = []
    lead: list[str] = []
    section: str | None = None
    for raw in _COMMENT.sub("", wikitext).splitlines():
        line = raw.strip()
        heading = _HEADING.match(line)
        if heading:
            if len(heading.group(1)) == 2:  # level-2 headings start a new section; sub-headings stay inside it
                name = heading.group(2)
                section = "ingredients" if _INGREDIENT_HEADING.search(name) else "steps" if _STEP_HEADING.search(name) else "other"
            continue
        if section is None:
            if line and not line.startswith(("{{", "}}", "|", "__", "[[Category", "[[File", "[[Image")):
                lead.append(line)
            continue
        if section == "ingredients" and line.startswith("*"):
            item = clean_inline(line.lstrip("*").strip())
            if item:
                ingredients.append(item)
        elif section == "steps" and line.startswith("#") and not line.startswith(("#:", "#*")):
            step = clean_inline(line.lstrip("#").strip())
            if step:
                steps.append(step)
    description = clean_inline(" ".join(lead)) or None
    page = ParsedPage(display, description, ingredients, steps, servings, _minutes(params.get("time")))
    if len(ingredients) < 2:
        page.problems.append("no ingredient list (needs at least 2 '*' lines under an Ingredients heading)")
    if not steps:
        page.problems.append("no numbered steps under a Procedure/Method heading")
    return page


# Licence / provenance red flags. Pages matching these are skipped for manual review, never imported.
_BLOCKING_TEMPLATES = re.compile(r"\{\{\s*(copyvio|copyright|delete|speedy|prod|rfd|non-?free|fair ?use|cleanup-copy)", re.I)
_PAGE_FLAGS = re.compile(r"used with permission|reproduced with|all rights reserved|©|\(c\)\s*\d{4}|copied from|"
                         r"imported from|originally published|transwiki|\{\{\s*recipe moving", re.I)
# Talk pages record text moved from elsewhere (e.g. Wikipedia "authors and history" lists): that text carries extra
# attribution requirements, so such pages wait for manual review.
_TALK_FLAGS = re.compile(r"import|licen[cs]e|permission|copyright|attribution|copied|wikipedia|transwiki|"
                         r"history from|authors and history|moved from|merged from", re.I)


def licence_problems(page: dict[str, object]) -> list[str]:
    problems = []
    text = str(page.get("wikitext") or "")
    if _BLOCKING_TEMPLATES.search(text):
        problems.append("page has a deletion/copyright template")
    if _PAGE_FLAGS.search(_COMMENT.sub("", text)):
        problems.append("page mentions permission, copyright or imported text: needs manual licence review")
    talk = str(page.get("talk_wikitext") or "")
    if talk and _TALK_FLAGS.search(talk):
        problems.append("talk page mentions import/licence/attribution: needs manual licence review")
    return problems


# --- Fetch (network) ----------------------------------------------------------------------------------------------

def _api(params: dict[str, str], attempts: int = 4) -> dict:  # type: ignore[type-arg]
    """One polite API call (identified User-Agent, maxlag, Retry-After honoured on 429/503)."""
    query = urllib.parse.urlencode({**params, "format": "json", "formatversion": "2", "maxlag": "5"})
    request = urllib.request.Request(f"{API_URL}?{query}", headers={"User-Agent": USER_AGENT})
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 (fixed https URL)
                return json.load(response)
        except urllib.error.HTTPError as exc:
            if exc.code not in (429, 503) or attempt == attempts - 1:
                raise
            time.sleep(min(int(exc.headers.get("Retry-After") or 10), 60))
    raise WikibooksError("unreachable")


def fetch_snapshot(path: Path = DEFAULT_SNAPSHOT, titles: tuple[str, ...] = PAGES) -> Path:
    """Two batched requests (pages, then their talk pages): the API returns the latest revision of each page."""
    if len(titles) > 50:
        raise WikibooksError("at most 50 pages per manifest version (one batched API request)")
    rights = _api({"action": "query", "meta": "siteinfo", "siprop": "rightsinfo"})["query"]["rightsinfo"]
    data = _api({"action": "query", "prop": "revisions|info", "inprop": "talkid", "rvprop": "ids|timestamp|content",
                 "rvslots": "main", "titles": "|".join(titles)})["query"]
    by_title = {p["title"]: p for p in data["pages"]}
    for norm in data.get("normalized", []):
        by_title[norm["from"]] = by_title.get(norm["to"], {})
    talk_ids = [str(p["talkid"]) for p in data["pages"] if p.get("talkid")]
    talk = {}
    if talk_ids:
        talk_pages = _api({"action": "query", "prop": "revisions", "rvprop": "content", "rvslots": "main",
                           "pageids": "|".join(talk_ids)})["query"]["pages"]
        talk = {t["pageid"]: t["revisions"][0]["slots"]["main"]["content"] for t in talk_pages if t.get("revisions")}
    pages = []
    for title in titles:
        page = by_title.get(title) or {}
        if not page or page.get("missing") or not page.get("revisions"):
            pages.append({"title": title, "missing": True})
            continue
        revision = page["revisions"][0]
        pages.append({"title": page["title"], "pageid": page["pageid"], "revid": revision["revid"],
                      "timestamp": revision["timestamp"], "wikitext": revision["slots"]["main"]["content"],
                      "talk_wikitext": talk.get(page.get("talkid"))})
    snapshot = {"manifest_version": MANIFEST_VERSION, "fetched_at": datetime.now(UTC).isoformat(timespec="seconds"),
                "api": API_URL, "rights": rights, "pages": pages}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


# --- Import (database) --------------------------------------------------------------------------------------------

@dataclass
class ImportReport:
    imported: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    changed_upstream: list[str] = field(default_factory=list)  # newer revision available, not applied
    skipped: dict[str, list[str]] = field(default_factory=dict)
    linked_lines: int = 0


def permalink(title: str, revid: int) -> str:
    return f"{SITE_URL}/w/index.php?title={urllib.parse.quote(title.replace(' ', '_'))}&oldid={revid}"


def history_link(title: str) -> str:
    return f"{SITE_URL}/w/index.php?title={urllib.parse.quote(title.replace(' ', '_'))}&action=history"


def attribution_for(title: str, revid: int, timestamp: str) -> str:
    display = title.removeprefix("Cookbook:")
    return (f"“{display}” from the Wikibooks Cookbook, revision of {timestamp[:10]} ({permalink(title, revid)}), by "
            f"Wikibooks contributors (authors: {history_link(title)}). Licensed under {LICENCE_NAME} "
            f"(https://creativecommons.org/licenses/by-sa/4.0/). {CHANGES_NOTE}")


def _stored_revid(recipe: Recipe) -> int | None:
    match = re.search(r"[?&]oldid=(\d+)", recipe.source_url or "")
    return int(match.group(1)) if match else None


def import_snapshot(session: Session, path: Path, update_existing: bool = False) -> ImportReport:
    raw = path.read_bytes()
    snapshot = json.loads(raw)
    rights_url = (snapshot.get("rights") or {}).get("url")
    if rights_url != EXPECTED_LICENCE_URL:
        raise WikibooksError(f"snapshot site licence is {rights_url!r}, expected {EXPECTED_LICENCE_URL}: not importing")
    seed_reference_data(session)
    units = {code: u.id for code, u in units_by_code(session).items()}

    stmt = insert(DataSource).values(**SOURCE_RECORD, publication_status="pending_review")
    session.execute(stmt.on_conflict_do_update(  # neither publication_status nor permission_status is ever changed here
        index_elements=[DataSource.code], set_={k: stmt.excluded[k] for k in SOURCE_RECORD if k != "code"}
    ))
    source = session.scalars(select(DataSource).where(DataSource.code == SOURCE_CODE)).one()
    rel = insert(DataSourceRelease).values(
        data_source_id=source.id, version=f"{snapshot.get('manifest_version')}:{hashlib.sha256(raw).hexdigest()[:12]}",
        source_url=snapshot.get("api"), file_name=path.name, file_size_bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
        downloaded_at=datetime.fromisoformat(snapshot["fetched_at"]), imported_at=datetime.now(UTC),
    )
    release_id = session.execute(rel.on_conflict_do_update(
        index_elements=[DataSourceRelease.data_source_id, DataSourceRelease.version], set_={"imported_at": rel.excluded.imported_at},
    ).returning(DataSourceRelease.id)).scalar_one()
    cuisine = session.scalars(select(Cuisine).where(Cuisine.name == "Indian")).one_or_none()
    if cuisine is None:
        cuisine = Cuisine(name="Indian")
        session.add(cuisine)
        session.flush()

    report = ImportReport()
    seen: set[int] = set()
    new_recipe_ids: list[int] = []
    for page in snapshot.get("pages", []):
        title = str(page.get("title") or "?")
        if page.get("missing"):
            report.skipped[title] = ["page not found on Wikibooks"]
            continue
        if not isinstance(page.get("pageid"), int) or not isinstance(page.get("revid"), int) or not page.get("timestamp"):
            report.skipped[title] = ["missing page id, revision id or timestamp (provenance incomplete)"]
            continue
        if page["pageid"] in seen:
            report.skipped[title] = ["duplicate page in snapshot"]
            continue
        seen.add(page["pageid"])
        problems = licence_problems(page)
        parsed = parse_page(title, str(page.get("wikitext") or ""))
        problems += parsed.problems
        if problems:
            report.skipped[title] = problems
            continue

        existing = session.scalars(select(Recipe).where(
            Recipe.data_source_id == source.id, Recipe.source_recipe_id == str(page["pageid"])
        )).one_or_none()
        if existing is not None and _stored_revid(existing) == page["revid"] and not update_existing:
            report.unchanged.append(title)
            continue
        if existing is not None and not update_existing:
            report.changed_upstream.append(f"{title} (stored revision {_stored_revid(existing)}, snapshot {page['revid']})")
            continue

        values = dict(
            source_url=permalink(title, page["revid"]), attribution_text=attribution_for(title, page["revid"], page["timestamp"]),
            title=parsed.title, description=parsed.description, cuisine_id=cuisine.id, servings=parsed.servings,
            total_minutes=parsed.total_minutes, release_id=release_id,
        )
        if existing is None:
            recipe = Recipe(data_source_id=source.id, source_recipe_id=str(page["pageid"]),
                            slug=f"{slugify(parsed.title)}-wikibooks-{page['pageid']}", publication_status="pending_review", **values)
            session.add(recipe)
            session.flush()
            report.imported.append(title)
        else:
            recipe = existing
            for key, value in values.items():
                setattr(recipe, key, value)  # publication_status deliberately untouched
            for model in (RecipeIngredient, RecipeInstruction):
                session.execute(delete(model).where(model.recipe_id == recipe.id))
            report.updated.append(title)
        for position, text in enumerate(parsed.ingredients, start=1):
            p = parse_ingredient_line(text)
            session.add(RecipeIngredient(
                recipe_id=recipe.id, position=position, original_text=p.original_text, quantity=p.quantity,
                quantity_max=p.quantity_max, unit_text=p.unit_text, unit_id=units.get(p.unit_code) if p.unit_code else None,
                ingredient_text=p.name, preparation=p.preparation, is_optional=p.is_optional, parse_status=p.parse_status,
                grams=p.grams, grams_method="mass_unit" if p.grams is not None else None,
            ))
        for number, text in enumerate(parsed.steps, start=1):
            session.add(RecipeInstruction(recipe_id=recipe.id, step_number=number, text=text))
        new_recipe_ids.append(recipe.id)
    session.flush()
    if new_recipe_ids:
        report.linked_lines = link_recipe_ingredients(session, new_recipe_ids)[0]
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Wikibooks Cookbook importer (recipes stay pending review).")
    sub = parser.add_subparsers(dest="command", required=True)
    fetch = sub.add_parser("fetch")
    fetch.add_argument("--snapshot", type=Path, default=DEFAULT_SNAPSHOT)
    imp = sub.add_parser("import")
    imp.add_argument("--snapshot", type=Path, default=DEFAULT_SNAPSHOT)
    imp.add_argument("--update", action="store_true",
                     help="re-apply snapshot content to already-imported recipes (newer revisions or an improved parser)")
    imp.add_argument("--allow-remote", action="store_true", help="allow a non-local database (only after review)")
    args = parser.parse_args(argv)
    if args.command == "fetch":
        path = fetch_snapshot(args.snapshot)
        print(f"Snapshot written: {path} ({len(PAGES)} pages in manifest {MANIFEST_VERSION})")
        return 0
    url = get_settings().effective_migration_url
    if not url:
        print("Set MIGRATION_DATABASE_URL or DATABASE_URL first.", file=sys.stderr)
        return 2
    if (make_url(url).host or "") not in ("localhost", "127.0.0.1") and not args.allow_remote:
        print("Refusing a non-local database without --allow-remote.", file=sys.stderr)
        return 3
    engine = create_db_engine(url)
    try:
        with Session(engine) as session, session.begin():
            report = import_snapshot(session, args.snapshot, args.update)
    except (WikibooksError, FileNotFoundError, ValueError) as exc:
        print(f"Not imported: {exc}", file=sys.stderr)
        return 4
    finally:
        engine.dispose()
    print(f"Imported {len(report.imported)}, updated {len(report.updated)}, unchanged {len(report.unchanged)}, "
          f"newer upstream (not applied) {len(report.changed_upstream)}, skipped {len(report.skipped)}; "
          f"{report.linked_lines} ingredient lines linked. All Wikibooks recipes stay pending_review.")
    for title, reasons in report.skipped.items():
        print(f"  skipped {title}: {'; '.join(reasons)}")
    for note in report.changed_upstream:
        print(f"  newer revision not applied: {note}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
