"""Public CLI: compile, lint, review and templates. Processing runs inside Compose."""

from __future__ import annotations

import os
import shlex
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import click
import yaml
from dotenv import load_dotenv

from drafter.converter.pipeline import run as convert
from drafter.converter.pptx_template import DEFAULT_OUTPUT_DIR as PPTX_TEMPLATE_DIR
from drafter.converter.pptx_template import run as generate_pptx_template
from drafter.converter.word_template_pipeline import run as generate_templates
from drafter.linter.pipeline import run as lint_paper

REPO_ROOT = Path(__file__).resolve().parents[2]


def validate_paper_name(paper: str) -> None:
    # Keep in sync with tools/go-task/create/create.py (a self-contained copy).
    if paper in {"", ".", ".."} or any(c in paper for c in "/\\\n\r\0"):
        raise click.BadParameter("Use a single directory name (Japanese and spaces are supported).")


def execute(args: list[str], env: dict[str, str] | None = None) -> None:
    try:
        result = subprocess.run(args, env=env, check=False)
    except OSError as exc:
        raise click.ClickException(str(exc)) from exc
    if result.returncode:
        raise click.exceptions.Exit(result.returncode)


def in_container(command: str, **options: str | Path | None) -> bool:
    if os.getenv("DRAFTER_IN_CONTAINER") == "1":
        return False
    args = [command]
    for name, value in options.items():
        if value is None:
            continue
        args.extend([f"--{name.replace('_', '-')}", str(value)])
    env = os.environ.copy()
    env.update(HOST_UID=str(os.getuid()), HOST_GID=str(os.getgid()))
    compose = shlex.split(os.getenv("DOCKER_COMPOSE", "docker compose"))
    forwarded = [
        "main_tex",
        "format",
        "skip_lint",
        "word_template",
        "word_template_dir",
        "citation_style",
        "DRAFTER_API_KEY",
        "DRAFTER_LLM_ENDPOINT",
        "DRAFTER_LLM_MODEL",
        "DRAFTER_LLM_MAX_CONTEXT_TOKENS",
    ]
    env_flags = [item for name in forwarded if name in env for item in ("-e", name)]
    previous = Path.cwd()
    try:
        os.chdir(REPO_ROOT)
        execute(
            [
                *compose,
                "run",
                "--rm",
                *env_flags,
                "drafter",
                "uv",
                "run",
                "drafter",
                *args,
            ],
            env,
        )
    finally:
        os.chdir(previous)
    return True


def settings(directory: Path) -> dict[str, str]:
    path = directory / "paper.yml"
    if not path.exists():
        return {}
    try:
        loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise click.ClickException(f"Cannot read {path}: {exc}") from exc
    if not isinstance(loaded, dict) or any(
        not isinstance(k, str) or not isinstance(v, str) for k, v in loaded.items()
    ):
        raise click.ClickException("paper.yml must be a mapping with string values.")
    return loaded


def choose(name: str, value: str | None, config: dict[str, str], default: str) -> str:
    return value if value is not None else os.getenv(name, config.get(name, default))


def input_file(value: str | None, config: dict[str, str]) -> Path:
    path = Path(choose("main_tex", value, config, "main.tex"))
    if not path.is_file():
        raise click.ClickException(f"Input file does not exist: {path}")
    return path


@contextmanager
def paper_directory(paper: str) -> Iterator[dict[str, str]]:
    validate_paper_name(paper)
    directory = REPO_ROOT / "papers" / paper
    if not directory.is_dir():
        raise click.ClickException(f"Paper directory does not exist: {directory}")
    config = settings(directory)
    previous = Path.cwd()
    try:
        os.chdir(directory)
        yield config
    finally:
        os.chdir(previous)


@click.group()
def main() -> None:
    """Check, review and compile papers. Docker is required for paper processing."""
    load_dotenv(REPO_ROOT / ".env", override=False, interpolate=False)


@main.command("compile")
@click.option("--paper", required=True, help="Paper directory name (Japanese/spaces supported).")
@click.option("--to", type=click.Choice(["pdf", "docx"]), default="pdf", show_default=True)
@click.option(
    "--format",
    "layout",
    type=click.Choice(["article", "short", "review", "thesis-paper"]),
)
@click.option("--main-tex")
@click.option("--word-template")
@click.option("--word-template-dir", type=click.Path(path_type=Path))
@click.option("--citation-style", type=click.Choice(["nature", "ieee"]))
@click.option("--skip-lint", type=click.Choice(["0", "1"]))
def compile_paper(
    paper: str,
    to: str,
    layout: str | None,
    main_tex: str | None,
    word_template: str | None,
    word_template_dir: Path | None,
    skip_lint: str | None,
    citation_style: str | None,
) -> None:
    """Compile a paper to PDF or DOCX after linting."""
    validate_paper_name(paper)
    if in_container(
        "compile",
        paper=paper,
        to=to,
        format=layout,
        main_tex=main_tex,
        word_template=word_template,
        word_template_dir=word_template_dir,
        skip_lint=skip_lint,
        citation_style=citation_style,
    ):
        return
    with paper_directory(paper) as config:
        input_path = input_file(main_tex, config)
        skip = choose("skip_lint", skip_lint, config, "0")
        if skip not in {"0", "1"}:
            raise click.ClickException("skip_lint must be '0' or '1'.")
        layout = choose("format", layout, config, "article")
        if to == "pdf" and layout == "thesis-paper":
            raise click.ClickException("format thesis-paper requires --to docx.")
        if skip == "1":
            click.echo("lint: skipped explicitly (skip_lint=1)", err=True)
        elif lint_paper(input_path):
            raise click.exceptions.Exit(1)
        Path("dist").mkdir(exist_ok=True)
        if to == "pdf":
            env = os.environ.copy()
            env["BIBINPUTS"] = str(REPO_ROOT / "papers/bib") + os.pathsep
            execute(["latexmk", "-lualatex", "-output-directory=dist", str(input_path)], env)
            return
        if layout not in {"article", "short", "review", "thesis-paper"}:
            raise click.ClickException("format must be article, short, review or thesis-paper.")
        word_layout = "article" if layout == "thesis-paper" else layout
        citation_style = choose(
            "citation_style", citation_style, config, "nature" if layout == "article" else ""
        )
        if citation_style and citation_style not in {"nature", "ieee"}:
            raise click.ClickException("citation_style must be nature or ieee.")
        template_dir = Path(
            choose(
                "word_template_dir",
                str(word_template_dir) if word_template_dir else None,
                config,
                str(REPO_ROOT / "templates/msword"),
            )
        )
        template = template_dir / choose(
            "word_template", word_template, config, f"template-{word_layout}.docx"
        )
        if not template.exists() and generate_templates(template_dir):
            raise click.exceptions.Exit(1)
        code = convert(
            input_path,
            tuple(sorted((REPO_ROOT / "papers/bib").glob("*.bib"))),
            template,
            REPO_ROOT / "templates/pandoc/defaults.yaml",
            Path("dist") / input_path.with_suffix(".docx").name,
            (Path.cwd(), REPO_ROOT / "figures"),
            thesis_paper=layout == "thesis-paper",
            csl=REPO_ROOT / f"templates/pandoc/{citation_style}.csl" if citation_style else None,
        )
        if code:
            raise click.exceptions.Exit(code)


@main.command("lint")
@click.option("--paper", required=True)
@click.option("--main-tex")
def lint(paper: str, main_tex: str | None) -> None:
    """Lint and format TeX (modifies input files)."""
    validate_paper_name(paper)
    if in_container("lint", paper=paper, main_tex=main_tex):
        return
    with paper_directory(paper) as config:
        code = lint_paper(input_file(main_tex, config))
        if code:
            raise click.exceptions.Exit(code)


@main.command("review")
@click.option("--paper", required=True)
@click.option("--main-tex")
def review(paper: str, main_tex: str | None) -> None:
    """Review a paper with the configured LLM."""
    validate_paper_name(paper)
    if in_container("review", paper=paper, main_tex=main_tex):
        return
    from drafter.reviewer.pipeline import run as review_paper

    with paper_directory(paper) as config:
        review_paper(
            input_file(main_tex, config),
            REPO_ROOT / "templates/rules",
            Path("dist/review-report.md"),
        )


@main.command("templates")
@click.option("--output-dir", type=click.Path(path_type=Path))
@click.option("--pptx-output-dir", type=click.Path(path_type=Path))
def templates(output_dir: Path | None, pptx_output_dir: Path | None) -> None:
    """Generate Word templates and the PowerPoint figure template."""
    if in_container("templates", output_dir=output_dir, pptx_output_dir=pptx_output_dir):
        return
    code = generate_templates(output_dir or REPO_ROOT / "templates/msword")
    code = generate_pptx_template(pptx_output_dir or REPO_ROOT / PPTX_TEMPLATE_DIR) or code
    if code:
        raise click.exceptions.Exit(code)
