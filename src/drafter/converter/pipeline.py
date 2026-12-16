"""Converter pipeline entry point.

変換は2段構成。`from: latex+raw_tex` では Pandoc が `\\input{}` を展開せず
raw block として保持し、docx ライターがそれを捨ててしまうため、先に
`\\input{}` を解決した中間 .tex を書き出してから Pandoc に渡す。
"""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
import warnings
from dataclasses import dataclass
from pathlib import Path

import click
from PIL import Image

from drafter.common.tex_parser import TexParser
from drafter.converter.config import build_expanded_tex_path, build_pandoc_command
from drafter.converter.cover_page import center_cover_page
from drafter.converter.pptx_figures import build_deck
from drafter.converter.thesis_paper import (
    Float,
    OutsideAllowedDirectories,
    prepare,
    resolve_image,
)
from drafter.converter.toc import table_of_contents
from drafter.converter.word_template import ARTICLE_SPEC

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


def _temporary_output(output: Path) -> Path:
    return output.with_name(f"{output.stem}.thesis-tmp{output.suffix}")


def _keeps_old_outputs(output: Path) -> str:
    return (
        "existing outputs are not updated "
        f"(a previous {output} and {figures_output_path(output)} may remain)."
    )


@dataclass
class ThesisOutput:
    """thesis-paper の変換結果。Pandoc が成功してから :meth:`write_pptx` で書き出す。"""

    deck: bytes
    target: Path
    tex: str
    figures: int
    tables: int

    def write_pptx(self) -> None:
        self.target.write_bytes(self.deck)
        click.echo(f"figures: {self.figures} figure(s), {self.tables} table(s) -> {self.target}")


def resolve_images(
    floats: list[Float], search_dirs: list[Path], graphicspath: list[str]
) -> tuple[dict[int, Path], list[str]]:
    """図の画像を解決して検査する。問題は全件を列挙して返す（トレースバックは出さない）。"""
    images: dict[int, Path] = {}
    problems: list[str] = []
    for index, item in enumerate(floats):
        problems.extend(f"{item.name}: {p}" for p in item.problems if not p.startswith("warning:"))
        if item.kind != "figure" or item.image is None:
            continue
        try:
            found = resolve_image(item.image, search_dirs, graphicspath)
        except OutsideAllowedDirectories:
            problems.append(f"{item.name}: image outside the allowed directories: {item.image}")
            continue
        if found is None:
            problems.append(f"{item.name}: PNG not found for {item.image}")
        elif not _is_png(found):
            problems.append(f"{item.name}: invalid image {found}")
        else:
            images[index] = found
    return images, problems


def _is_png(path: Path) -> bool:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(path) as opened:
                opened.verify()
                return bool(opened.format == "PNG")
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError, Warning):
        return False


def build_thesis_paper(
    expanded_path: Path, output: Path, resource_path: tuple[Path, ...], base_dir: Path
) -> ThesisOutput | None:
    """展開済み TeX から図表 PPTX（メモリ上）と本文側の TeX を作る。何も書かない。

    問題があれば全件を表示して ``None`` を返す。
    """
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
                click.echo(f"warning: {item.name}: {note[len('warning: ') :]}", err=True)
    for warning in result.warnings:
        click.echo(f"warning: {warning}", err=True)
    deck, fit_problems = build_deck(result.floats, images) if not problems else (b"", [])
    problems.extend(fit_problems)
    if problems:
        for problem in problems:
            click.echo(f"error: {problem}", err=True)
        click.echo(
            f"error: {len(problems)} problem(s) in figures and tables; no output was written; "
            + _keeps_old_outputs(output),
            err=True,
        )
        return None
    figures = sum(1 for f in result.floats if f.kind == "figure")
    return ThesisOutput(
        deck=deck,
        target=figures_output_path(output),
        tex=result.tex,
        figures=figures,
        tables=len(result.floats) - figures,
    )


def run(
    input_path: Path,
    bibliography: tuple[Path, ...],
    template: Path | None,
    defaults: Path | None,
    output: Path,
    resource_path: tuple[Path, ...] = (),
    thesis_paper: bool = False,
    csl: Path | None = None,
) -> int:
    output.parent.mkdir(parents=True, exist_ok=True)
    expanded_path = expand_inputs(input_path, output)
    click.echo(f"expand: {input_path} -> {expanded_path}")
    built: ThesisOutput | None = None
    if thesis_paper:
        missing = expanded_path.read_text(encoding="utf-8").count(_MISSING_INPUT_MARKER)
        if missing:
            click.echo(
                f"error: {missing} \\input{{}} target(s) could not be resolved; figures could be "
                f"missing. Fix them and run again; see {expanded_path}; "
                + _keeps_old_outputs(output),
                err=True,
            )
            return 1
        built = build_thesis_paper(
            expanded_path, output, resource_path, input_path.resolve().parent
        )
        if built is None:
            return 1
        expanded_path.write_text(built.tex, encoding="utf-8")
    # thesis-paper は DOCX も一時名に出し、Pandoc が成功してから本来の名前にする。
    target = _temporary_output(output) if built else output

    cmd = build_pandoc_command(
        input_path=expanded_path,
        output=target,
        bibliography=list(bibliography),
        template=template,
        defaults=defaults,
        resource_path=list(resource_path),
        csl=csl,
        toc=table_of_contents(expanded_path.read_text(encoding="utf-8")),
    )
    click.echo(f"run: {shlex.join(cmd)}")
    result = subprocess.run(cmd, check=False)
    if result.returncode != 0:
        target.unlink(missing_ok=True)
        click.echo(
            f"error: pandoc failed with exit code {result.returncode}."
            + (f" {_keeps_old_outputs(output)}" if built else ""),
            err=True,
        )
        return result.returncode
    if template is not None and template.name == ARTICLE_SPEC.filename:
        center_cover_page(target)
    if built:
        os.replace(target, output)
        built.write_pptx()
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
    "--csl",
    type=click.Path(exists=True, path_type=Path),
    default=None,
    help="CSL citation style file.",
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
    csl: Path | None,
) -> None:
    exit_code = run(
        input_path=input_path,
        bibliography=bibliography,
        template=template,
        defaults=defaults,
        output=output,
        resource_path=resource_path,
        thesis_paper=thesis_paper,
        csl=csl,
    )
    if exit_code != 0:
        sys.exit(exit_code)


if __name__ == "__main__":
    main()
