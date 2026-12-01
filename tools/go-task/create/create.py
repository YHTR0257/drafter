#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["click", "python-dotenv"]
# ///
"""Host-side paper creation (run by `task create:paper`; no drafter package needed)."""

from __future__ import annotations

import os
from pathlib import Path

import click
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[3]

SECTIONS = ("introduction", "method", "result", "discussion", "conclusion")
PAPER_HEADER = r"""\documentclass{jlreq}
\usepackage{luatexja-fontspec}
\setmainfont[Path=/usr/share/fonts/ms-fonts/]{times.ttf}
\setmainjfont[Path=/usr/share/fonts/ms-fonts/,FontIndex=0]{msmincho.ttc}
\title{Title}
\author{}
\begin{document}
\maketitle
"""


def validate_paper_name(paper: str) -> None:
    # Keep in sync with src/drafter/cli.py (this script cannot import drafter).
    if paper in {"", ".", ".."} or any(c in paper for c in "/\\\n\r\0"):
        raise click.BadParameter("Use a single directory name (Japanese and spaces are supported).")


def create_paper(papers_dir: Path, paper: str) -> None:
    validate_paper_name(paper)
    if not papers_dir.is_dir():
        raise click.ClickException(f"Paper parent directory does not exist: {papers_dir}")
    destination = papers_dir / paper
    try:
        destination.mkdir()  # Reject existing files, directories and symlinks atomically.
    except OSError as exc:
        raise click.ClickException(str(exc)) from exc
    (destination / "sections").mkdir()
    inputs = "".join(f"\\input{{sections/{section}}}\n" for section in SECTIONS)
    (destination / "main.tex").write_text(
        PAPER_HEADER + inputs + "\\end{document}\n", encoding="utf-8"
    )
    for section in SECTIONS:
        (destination / "sections" / f"{section}.tex").write_text(
            f"\\section{{{section.capitalize()}}}\n", encoding="utf-8"
        )
    (destination / ".latexmkrc").write_text(
        "$pdf_mode = 4;\n"
        "$lualatex = 'lualatex -synctex=1 -interaction=nonstopmode -halt-on-error %O %S';\n",
        encoding="utf-8",
    )
    (destination / "paper.yml").write_text(
        "main_tex: main.tex\nformat: article\n", encoding="utf-8"
    )
    click.echo(f"Created: {destination}")


@click.command()
@click.option("--paper", required=True, help="Paper directory name (Japanese/spaces supported).")
def main(paper: str) -> None:
    """Create a new paper skeleton without overwriting existing paths."""
    load_dotenv(ROOT / ".env", override=False, interpolate=False)
    create_paper(Path(os.getenv("PAPERS_DIR", str(ROOT / "papers"))), paper)


if __name__ == "__main__":
    main()
