"""Link unlinked recipe ingredient lines to catalogue ingredients (exact name/alias matches only).

Usage (from backend/, after loading the ingredient catalogue and any recipes):
    python -m app.importers.link_ingredients
    python -m app.importers.link_ingredients --refresh   # after a catalogue change removed or moved aliases

Re-running is safe: only lines without an ingredient are examined, and existing links are never changed,
except with --refresh, which clears or re-points links the current catalogue no longer supports.
"""

import sys

from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import create_db_engine
from app.recipes.linking import link_recipe_ingredients, refresh_stale_links


def main() -> int:
    url = get_settings().effective_migration_url
    if not url:
        print("Set MIGRATION_DATABASE_URL or DATABASE_URL first.", file=sys.stderr)
        return 2
    engine = create_db_engine(url)
    try:
        with Session(engine) as session, session.begin():
            if "--refresh" in sys.argv[1:]:
                print(f"Refreshed {refresh_stale_links(session)} links no longer supported by the catalogue.")
            linked, examined = link_recipe_ingredients(session)
    finally:
        engine.dispose()
    print(f"Linked {linked} of {examined} unlinked recipe ingredient lines to catalogue ingredients.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
