# Development session records

Every Claude Code development session is archived here, as the course requires.

## Folder layout

One folder per session, named by date (add a suffix if there are two sessions on one day):

```
sessions/
  2026-10-13/
    transcript.md     # raw export from Claude Code (/export transcript.md)
    transcript.html   # standalone, clickable HTML version
  2026-10-20/
    ...
```

## End-of-session procedure

1. In Claude Code, run:
   ```
   /export transcript.md
   ```
   This writes `transcript.md` to the project root (the directory Claude Code was started in).
2. Move it into a new dated folder:
   ```powershell
   New-Item -ItemType Directory -Force sessions\2026-10-13
   Move-Item transcript.md sessions\2026-10-13\transcript.md
   ```
3. Convert it to HTML (turns are numbered sequentially and every response is collapsed by default):
   ```powershell
   python scripts\transcript_to_html.py sessions\2026-10-13\transcript.md --title "Session 1 – Project foundation"
   ```
   This creates `sessions\2026-10-13\transcript.html`. Open it in a browser to check it.
4. Add a short entry to `docs/DEVELOPMENT_LOG.md` and commit:
   ```powershell
   git add sessions docs
   git commit -m "Add session record for 2026-10-13"
   ```

> Before committing, check the transcript for any secret you may have pasted
> (API keys, passwords). Remove it if there is one. Transcripts are committed to Git.
