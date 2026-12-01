"""Converter pipeline entry point.

変換は2段構成。`from: latex+raw_tex` では Pandoc が `\\input{}` を展開せず
raw block として保持し、docx ライターがそれを捨ててしまうため、先に
`\\input{}` を解決した中間 .tex を書き出してから Pandoc に渡す。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import click

from drafter.common.tex_parser import TexParser
from drafter.converter.config import build_expanded_tex_path, build_pandoc_command
from drafter.converter.pptx_figures import build_deck
from drafter.converter.thesis_paper import Float, prepare, resolve_image

#: resolve_inputs() が未検出ファイルの位置に埋め込むマーカー。
_MISSING_INPUT_MARKER = "[ERROR: file not found:"


def expand_inputs(input_path: Path, output: Path) -> Path:
    """`\\input{}` を再帰展開した中間 .tex を書き出してそのパスを返す。

    Args:
        input_path: 変換元の LaTeX ファイル（main.tex 等）。
        output: Pandoc の出力先。中間ファイルの置き場所の決定に使う。

    Returns:
        書き出した中間ファイルのパス。
    """
    expanded_path = build_expanded_tex_path(output)
    expanded = TexParser().resolve_inputs(input_path)
    expanded_path.write_text(expanded, encoding="utf-8")

    missing = expanded.count(_MISSING_INPUT_MARKER)
    if missing:
        click.echo(
            f"warning: {missing} \\input{{}} target(s) could not be resolved; see {expanded_path}",
            err=True,
        )
    return expanded_path


def figures_output_path(output: Path) -> Path:
    """図表 PPTX の出力先（``dist/main.docx`` なら ``dist/main-figures.pptx``）。"""
    return output.with_name(f"{output.stem}-figures.pptx")


def resolve_images(
    floats: list[Float], search_dirs: list[Path], graphicspath: list[str]
) -> tuple[dict[int, Path], list[str]]:
    """図の画像を解決する。見つからないものは全件を列挙して返す。"""
    images: dict[int, Path] = {}
    problems: list[str] = []
    for index, item in enumerate(floats):
        problems.extend(f"{item.tag}: {p}" for p in item.problems if not p.startswith("warning:"))
        if item.kind != "figure" or item.image is None:
            continue
        found = resolve_image(item.image, search_dirs, graphicspath)
        if found is None:
            problems.append(f"{item.tag}: PNG not found for {item.image}")
        else:
            images[index] = found
    return images, problems


def build_thesis_paper(
    expanded_path: Path, output: Path, resource_path: tuple[Path, ...], base_dir: Path
) -> Path | None:
    """展開済み TeX から図表 PPTX を作り、本文側を書き戻す。失敗時は ``None``。"""
    try:
        result = prepare(expanded_path.read_text(encoding="utf-8"))
    except ValueError as exc:
        click.echo(f"error: {exc}", err=True)
        return None
    search_dirs = [base_dir, *resource_path]
    images, problems = resolve_images(result.floats, search_dirs, result.graphicspath)
    for item in result.floats:
        for note in item.problems:
            if note.startswith("warning:"):
                click.echo(f"warning: {item.tag}: {note[len('warning: ') :]}", err=True)
    for warning in result.warnings:
        click.echo(f"warning: {warning}", err=True)
    deck, fit_problems = build_deck(result.floats, images) if not problems else (b"", [])
    problems.extend(fit_problems)
    if problems:
        for problem in problems:
            click.echo(f"error: {problem}", err=True)
        click.echo(
            f"error: {len(problems)} problem(s) in figures and tables; no output was written.",
            err=True,
        )
        return None
    target = figures_output_path(output)
    target.write_bytes(deck)
    expanded_path.write_text(result.tex, encoding="utf-8")
    figures = sum(1 for f in result.floats if f.kind == "figure")
    tables = len(result.floats) - figures
    click.echo(f"figures: {figures} figure(s), {tables} table(s) -> {target}")
    return target


def run(
    input_path: Path,
    bibliography: tuple[Path, ...],
    template: Path | None,
    defaults: Path | None,
    output: Path,
    resource_path: tuple[Path, ...] = (),
    thesis_paper: bool = False,
) -> int:
    output.parent.mkdir(parents=True, exist_ok=True)
    expanded_path = expand_inputs(input_path, output)
    click.echo(f"expand: {input_path} -> {expanded_path}")
    if thesis_paper and (
        build_thesis_paper(expanded_path, output, resource_path, input_path.resolve().parent)
        is None
    ):
        return 1

    cmd = build_pandoc_command(
        input_path=expanded_path,
        output=output,
        bibliography=list(bibliography),
        template=template,
        defaults=defaults,
        resource_path=list(resource_path),
    )
    click.echo(f"run: {' '.join(cmd)}")
    result = subprocess.run(cmd, check=False)
    if result.returncode != 0:
        click.echo(
            f"error: pandoc failed with exit code {result.returncode}.",
            err=True,
        )
        return result.returncode
    click.echo(f"output: {output}")
    return 0


@click.command()
@click.option(
    "--input",
    "input_path",
    required=True,
    type=click.Path(exists=True, path_type=Path),
    help="Input LaTeX file (main.tex, etc).",
)
@click.option(
    "--bibliography",
    "bibliography",
    multiple=True,
    type=click.Path(path_type=Path),
    help="Bib files to include (repeatable).",
)
@click.option(
    "--template",
    "template",
    default=None,
    type=click.Path(path_type=Path),
    help="Word template file.",
)
@click.option(
    "--defaults",
    "defaults",
    default=None,
    type=click.Path(path_type=Path),
    help="Pandoc defaults YAML file.",
)
@click.option(
    "--output",
    required=True,
    type=click.Path(path_type=Path),
    help="Output file path (.docx).",
)
@click.option(
    "--resource-path",
    "resource_path",
    multiple=True,
    type=click.Path(path_type=Path),
    help="Directory to search for images (repeatable).",
)
@click.option(
    "--thesis-paper",
    "thesis_paper",
    is_flag=True,
    help="Also write the figures and tables as a PPTX and remove them from the DOCX.",
)
def main(
    input_path: Path,
    bibliography: tuple[Path, ...],
    template: Path | None,
    defaults: Path | None,
    output: Path,
    resource_path: tuple[Path, ...],
    thesis_paper: bool,
) -> None:
    exit_code = run(
        input_path=input_path,
        bibliography=bibliography,
        template=template,
        defaults=defaults,
        output=output,
        resource_path=resource_path,
        thesis_paper=thesis_paper,
    )
    if exit_code != 0:
        sys.exit(exit_code)


if __name__ == "__main__":
    main()
