"""Convert a Claude Code `/export` transcript into a standalone, clickable HTML page.

Each user prompt becomes a sequentially numbered turn. The assistant's response
(text, tool calls and tool output) sits in a <details> element that is
collapsed by default, so the page reads as a numbered list of prompts that can
be expanded one at a time.

Usage (from the repository root, any Python 3.9+; no dependencies):

    python scripts/transcript_to_html.py sessions/2026-10-13/transcript.md
    python scripts/transcript_to_html.py transcript.md -o sessions/2026-10-13/transcript.html --title "Session 1"

Parsing rules for the Claude Code export format:
  * A line starting with "> " (column 0) begins a new user turn.
  * The prompt continues on following lines until the first line starting
    with the assistant marker "⏺" or the command-output marker "⎿".
  * Everything after that, up to the next user turn, is the response.
  * Text before the first user turn (the welcome banner) is kept as a header.
"""

from __future__ import annotations

import argparse
import html
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

USER_PREFIX = "> "
ASSISTANT_MARKER = "⏺"
# Lines that end a prompt: assistant messages, or command output ("⎿") after a slash command.
RESPONSE_MARKERS = (ASSISTANT_MARKER, "⎿")


@dataclass
class Turn:
    prompt_lines: list[str] = field(default_factory=list)
    response_lines: list[str] = field(default_factory=list)

    @property
    def prompt(self) -> str:
        return "\n".join(self.prompt_lines).strip()

    @property
    def response(self) -> str:
        return "\n".join(self.response_lines).strip("\n")


def parse_transcript(text: str) -> tuple[str, list[Turn]]:
    preamble: list[str] = []
    turns: list[Turn] = []
    in_prompt = False

    for line in text.splitlines():
        if line.startswith(USER_PREFIX) or line == ">":
            turns.append(Turn(prompt_lines=[line[2:]]))
            in_prompt = True
            continue
        if not turns:
            preamble.append(line)
            continue

        current = turns[-1]
        if in_prompt and not line.lstrip().startswith(RESPONSE_MARKERS):
            current.prompt_lines.append(line[2:] if line.startswith("  ") else line)
            continue
        in_prompt = False
        current.response_lines.append(line)

    return "\n".join(preamble).strip(), turns


def summarize(prompt: str, limit: int = 110) -> str:
    first_line = next((ln.strip() for ln in prompt.splitlines() if ln.strip()), "(empty prompt)")
    first_line = re.sub(r"\s+", " ", first_line)
    return first_line if len(first_line) <= limit else first_line[: limit - 1] + "…"


def render_html(title: str, preamble: str, turns: list[Turn], source_name: str) -> str:
    esc = html.escape
    turn_blocks = []
    for number, turn in enumerate(turns, start=1):
        response = turn.response or "(no response recorded)"
        turn_blocks.append(
            f"""
    <article class="turn" id="turn-{number}">
      <header>
        <a class="num" href="#turn-{number}">Turn {number}</a>
        <span class="summary">{esc(summarize(turn.prompt))}</span>
      </header>
      <div class="label">User</div>
      <pre class="prompt">{esc(turn.prompt)}</pre>
      <details>
        <summary>Claude's response <span class="hint">({len(turn.response_lines)} lines, click to expand)</span></summary>
        <pre class="response">{esc(response)}</pre>
      </details>
    </article>"""
        )

    toc = "\n".join(
        f'      <li><a href="#turn-{n}">{esc(summarize(t.prompt, 80))}</a></li>'
        for n, t in enumerate(turns, start=1)
    )
    preamble_block = (
        f'<details class="preamble"><summary>Session header</summary><pre>{esc(preamble)}</pre></details>'
        if preamble
        else ""
    )
    generated = datetime.now().strftime("%Y-%m-%d %H:%M")

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<style>
  :root {{ --bg:#f7f7f5; --card:#fff; --text:#1f2328; --muted:#6a737d; --accent:#047857; --border:#e1e4e8; --code:#f6f8fa; }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --bg:#0d1117; --card:#161b22; --text:#e6edf3; --muted:#8b949e; --accent:#34d399; --border:#30363d; --code:#0d1117; }}
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--text); font:16px/1.5 system-ui, "Segoe UI", Roboto, sans-serif; }}
  main {{ max-width: 960px; margin: 0 auto; padding: 24px 16px 64px; }}
  h1 {{ margin: 0 0 4px; font-size: 1.6rem; }}
  .meta {{ color: var(--muted); font-size: .9rem; margin-bottom: 16px; }}
  .toolbar {{ display:flex; gap:8px; flex-wrap:wrap; margin: 16px 0; }}
  button {{ font: inherit; padding: 6px 12px; border-radius: 6px; border: 1px solid var(--border); background: var(--card); color: var(--text); cursor: pointer; }}
  button:hover {{ border-color: var(--accent); }}
  nav ol {{ padding-left: 1.6em; margin: 0; }}
  nav a {{ color: var(--accent); text-decoration: none; }}
  nav a:hover {{ text-decoration: underline; }}
  .turn {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 16px; margin: 16px 0; }}
  .turn header {{ display:flex; gap: 12px; align-items: baseline; margin-bottom: 8px; }}
  .num {{ flex: none; font-weight: 700; color: var(--accent); text-decoration: none; }}
  .summary {{ color: var(--muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
  .label {{ font-size: .75rem; text-transform: uppercase; letter-spacing: .05em; color: var(--muted); }}
  pre {{ white-space: pre-wrap; word-wrap: break-word; overflow-wrap: anywhere; margin: 6px 0 0; padding: 12px; background: var(--code); border: 1px solid var(--border); border-radius: 6px; font: 13px/1.45 ui-monospace, Consolas, monospace; }}
  details {{ margin-top: 12px; }}
  summary {{ cursor: pointer; font-weight: 600; }}
  .hint {{ font-weight: 400; color: var(--muted); font-size: .85rem; }}
  .preamble {{ margin-bottom: 8px; }}
</style>
</head>
<body>
<main>
  <h1>{esc(title)}</h1>
  <div class="meta">Source: {esc(source_name)} · {len(turns)} turns · generated {generated}</div>
  {preamble_block}
  <nav>
    <details>
      <summary>Contents</summary>
      <ol>
{toc}
      </ol>
    </details>
  </nav>
  <div class="toolbar">
    <button type="button" onclick="setAll(true)">Expand all responses</button>
    <button type="button" onclick="setAll(false)">Collapse all responses</button>
  </div>
{''.join(turn_blocks)}
</main>
<script>
  function setAll(open) {{
    document.querySelectorAll('.turn details').forEach(function (d) {{ d.open = open; }});
  }}
</script>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("transcript", type=Path, help="Path to the /export transcript (e.g. transcript.md)")
    parser.add_argument("-o", "--output", type=Path, help="Output HTML path (default: same name, .html)")
    parser.add_argument("--title", help="Page title (default: derived from the file name)")
    args = parser.parse_args()

    text = args.transcript.read_text(encoding="utf-8")
    preamble, turns = parse_transcript(text)
    if not turns:
        raise SystemExit("No user turns found. Lines starting with '> ' are expected to mark prompts.")

    output = args.output or args.transcript.with_suffix(".html")
    title = args.title or f"Claude Code session – {args.transcript.parent.name or args.transcript.stem}"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render_html(title, preamble, turns, args.transcript.name), encoding="utf-8")
    print(f"Wrote {output} ({len(turns)} turns)")


if __name__ == "__main__":
    main()
