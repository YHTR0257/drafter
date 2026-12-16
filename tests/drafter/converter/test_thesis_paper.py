"""thesis-paper: 図表の抽出・採番・参照置換・環境除去・表の解析・画像解決。"""

import re
import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from drafter.converter.thesis_paper import (
    OutsideAllowedDirectories,
    find_floats,
    insert_equation_numbers,
    mask_comments,
    number_cross_references,
    number_floats,
    parse_graphicspath,
    parse_tabular,
    plain_text,
    prepare,
    remove_floats,
    replace_references,
    resolve_image,
)

DOC = r"""
\section{はじめに}
図~\ref{fig:a} と Table~\ref{tab:x}、式~\ref{eq:1}、節~\ref{sec:m} を参照する。
\begin{figure}[htbp]
  \centering
  \includegraphics[width=0.8\linewidth]{figs/a}
  \caption{\textbf{Model} of $\alpha$ at 5\%~load.\label{fig:a}}
\end{figure}
本文の続き。
% \begin{figure}\includegraphics{ghost}\caption{x}\end{figure}
\begin{table*}[t]
\caption{Result}\label{tab:x}
\begin{tabular}{lcc}
\hline
Name & A & B \\
\hline
x & 1 & 2 \\
\end{tabular}
\end{table*}
\begin{figure}
  \begin{center}\includegraphics{figs/b.png}\end{center}
  \caption{Second figure}\label{fig:b}
\end{figure}
\cref{fig:b,tab:x} と \autoref{fig:a}。\label{sec:m}
\begin{equation}E=mc^2\label{eq:1}\end{equation}
"""


def test_mask_comments_keeps_length_and_escaped_percent() -> None:
    text = "a 5\\% b % comment\nnext \\\\% c"
    masked = mask_comments(text)
    assert len(masked) == len(text)
    assert "5\\% b" in masked
    assert "comment" not in masked
    assert masked.split("\n")[1].startswith("next \\\\")


def test_find_floats_ignores_comments_and_keeps_order() -> None:
    floats = find_floats(DOC)
    assert [f.kind for f in floats] == ["figure", "table", "figure"]
    assert all("ghost" not in str(f.image) for f in floats)


def test_numbering_is_separate_for_figures_and_tables() -> None:
    floats = find_floats(DOC)
    number_floats(floats)
    assert [f.tag for f in floats] == ["Fig. 1", "Table 1", "Fig. 2"]


def test_caption_label_and_image_are_extracted() -> None:
    first, table, second = find_floats(DOC)
    assert first.label == "fig:a"
    assert first.caption == "Model of α at 5% load."
    assert first.image == "figs/a"
    assert table.label == "tab:x"
    assert table.caption == "Result"
    assert second.image == "figs/b.png"


def test_starred_environments_and_options_are_supported() -> None:
    floats = find_floats("\\begin{figure*}[t]\\includegraphics{a}\\caption{c}\\end{figure*}")
    assert len(floats) == 1 and floats[0].image == "a"


def test_unclosed_environment_raises() -> None:
    with pytest.raises(ValueError, match="unclosed"):
        find_floats("\\begin{figure}\\includegraphics{a}")


def test_figure_without_image_or_with_several_is_a_problem() -> None:
    none, many = find_floats(
        "\\begin{figure}\\caption{x}\\end{figure}"
        "\\begin{figure}\\includegraphics{a}\\includegraphics{b}\\caption{y}\\end{figure}"
    )
    assert "no \\includegraphics" in none.problems[0]
    assert "2 \\includegraphics" in many.problems[0]
    assert many.image is None


def test_table_without_tabular_is_a_problem() -> None:
    (item,) = find_floats("\\begin{table}\\caption{x}\\end{table}")
    assert item.problems == ["no tabular found"]


def test_references_become_fig_and_table_numbers() -> None:
    prepared = prepare(DOC)
    assert "Fig. 1" in prepared.tex and "Table 1" in prepared.tex
    assert "Fig. 2, Table 1" in prepared.tex  # \cref{fig:b,tab:x}
    assert "式~1" in prepared.tex  # equations and sections get the PDF number
    assert "節~1" in prepared.tex
    assert "\\qquad\\text{(1)}\\end{equation}" in prepared.tex
    assert prepared.warnings == []


def test_undefined_label_warns_and_is_kept() -> None:
    floats = find_floats(
        "\\begin{figure}\\includegraphics{a}\\caption{c}\\label{fig:a}\\end{figure}"
    )
    number_floats(floats)
    out, warnings = replace_references("see \\ref{fig:zz} and \\ref{fig:a}", floats)
    assert "\\ref{fig:zz}" in out and "Fig. 1" in out
    assert warnings == ["undefined label: fig:zz"]


def test_reference_in_comment_is_untouched() -> None:
    floats = find_floats(
        "\\begin{figure}\\includegraphics{a}\\caption{c}\\label{fig:a}\\end{figure}"
    )
    number_floats(floats)
    out, _ = replace_references("x % \\ref{fig:a}\n\\ref{fig:a}", floats)
    assert out == "x % \\ref{fig:a}\nFig. 1"


def test_body_text_is_kept_and_floats_are_removed() -> None:
    prepared = prepare(DOC)
    live = mask_comments(prepared.tex)  # a commented-out environment may stay; TeX ignores it
    assert "\\begin{figure" not in live and "\\begin{table" not in live
    assert "\\caption" not in live and "\\includegraphics" not in live
    assert "\\section{はじめに}" in prepared.tex
    assert "本文の続き。" in prepared.tex
    assert "\n\n\n" not in prepared.tex


def test_floats_become_caption_paragraphs_at_their_position() -> None:
    tex = (
        "a\n\\begin{figure}\\includegraphics{x}\\caption{c1 \\label{f}}\\end{figure}\n"
        "\\begin{table}\\begin{tabular}{l}cell\\end{tabular}\\caption{c2}\\end{table}\nb"
    )
    floats = find_floats(tex)
    number_floats(floats, tex)
    out = remove_floats(tex, floats)
    assert out.split("\n\n") == ["a", "Fig. 1 c1", "Table 1 c2", "b"]
    assert "cell" not in out and "\\label" not in out and "\\includegraphics" not in out


def test_caption_keeps_latex_for_pandoc_and_collapses_blank_lines() -> None:
    (item,) = find_floats(
        "\\begin{figure}\\includegraphics{x}\\caption{Stress $\\sigma_{y}$ in \\textbf{MPa}\n\n"
        "second part\\label{fig:s}}\\end{figure}"
    )
    assert item.caption_tex == "Stress $\\sigma_{y}$ in \\textbf{MPa} second part"
    assert item.caption == "Stress σ_y in MPa second part"


def test_captions_can_be_dropped_entirely() -> None:
    tex = "a\n\\begin{figure}\\includegraphics{x}\\caption{c}\\end{figure}\nb"
    floats = find_floats(tex)
    number_floats(floats, tex)
    assert remove_floats(tex, floats, keep_captions=False).split("\n") == ["a", "b"]


def test_float_without_caption_is_not_numbered_and_leaves_nothing() -> None:
    tex = "a\n\\begin{figure}\\includegraphics{x}\\end{figure}\nb"
    prepared = prepare(tex)
    (item,) = prepared.floats
    assert not item.numbered and item.tag == "" and item.name.startswith("Fig. (unnumbered")
    assert "warning: no \\caption (not numbered, as in LaTeX)" in item.problems
    assert prepared.tex.split() == ["a", "b"]  # nothing is left in the text


def test_unnumbered_floats_do_not_advance_the_counter() -> None:
    tex = (
        "\\section{A}" + FIG + "\\begin{figure}\\includegraphics{a}\\end{figure}\n"
        "\\begin{figure}\\includegraphics{a}\\caption*{only text}\\end{figure}\n" + FIG
    )
    floats = find_floats(tex)
    number_floats(floats, tex)
    assert [f.tag for f in floats] == ["Fig. 1", "", "", "Fig. 2"]
    star = floats[2]
    assert star.caption_tex == "only text"
    assert any("\\caption* is not numbered" in p for p in star.problems)
    assert prepare(tex).tex.count("only text") == 1  # kept as a caption-only paragraph


@pytest.mark.parametrize(
    ("latex", "expected"),
    [
        ("\\textbf{Bold} and \\emph{it}", "Bold and it"),
        ("$\\sigma_{y}$ = 5\\,MPa", "σ_y = 5 MPa"),
        ("x$^{2}$ and $T_{1}$", "x² and T₁"),
        ("10\\%~load \\cite{a} text", "10% load text"),
        ("日本語の\\textit{キャプション}", "日本語のキャプション"),
        ("\\label{x}Plain", "Plain"),
    ],
)
def test_plain_text(latex: str, expected: str) -> None:
    assert plain_text(latex) == expected


def test_parse_tabular_removes_rules_and_splits_cells() -> None:
    rows, merges, warnings = parse_tabular(
        "\\begin{tabular}{l|c}\\toprule A & B \\\\[2pt] "
        "\\midrule x\\&y & 2 \\\\ \\bottomrule\\end{tabular}"
    )
    assert rows == [["A", "B"], ["x&y", "2"]]
    assert merges == [] and warnings == []


def test_parse_tabular_expands_multicolumn_and_pads_rows() -> None:
    rows, merges, warnings = parse_tabular(
        "\\begin{tabular}{lll}\\multicolumn{2}{c}{Head} & H3 \\\\ "
        "a & b & c \\\\ only \\end{tabular}"
    )
    assert rows[0] == ["Head", "", "H3"]
    assert rows[2] == ["only", "", ""]
    assert merges == [(0, 0, 2)]
    assert warnings == ["\\multicolumn was merged"]


def test_parse_tabular_flattens_multirow_with_warning() -> None:
    rows, _, warnings = parse_tabular(
        "\\begin{tabular}{ll}\\multirow{2}{*}{R} & v \\\\ \\end{tabular}"
    )
    assert rows == [["R", "v"]]
    assert warnings == ["\\multirow was flattened to its text"]


def test_parse_tabular_supports_tabularx_arguments() -> None:
    rows, _, _ = parse_tabular("\\begin{tabularx}{\\linewidth}{lX}a & b \\\\ \\end{tabularx}")
    assert rows == [["a", "b"]]


def test_parse_graphicspath() -> None:
    assert parse_graphicspath("\\graphicspath{{../../figures/}{img/}}") == [
        "../../figures/",
        "img/",
    ]
    assert parse_graphicspath("no path") == []


def _png(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (40, 20), "white").save(path)


def test_resolve_image_adds_png_and_swaps_other_extensions(tmp_path: Path) -> None:
    _png(tmp_path / "figs" / "a.png")
    _png(tmp_path / "figs" / "b.png")
    assert resolve_image("figs/a", [tmp_path], []) == (tmp_path / "figs" / "a.png").resolve()
    assert resolve_image("figs/b.pdf", [tmp_path], []) == (tmp_path / "figs" / "b.png").resolve()
    assert resolve_image("figs/b.png", [tmp_path], []) == (tmp_path / "figs" / "b.png").resolve()


def test_resolve_image_uses_graphicspath_and_search_dirs(tmp_path: Path) -> None:
    paper = tmp_path / "paper"
    paper.mkdir()
    _png(tmp_path / "figures" / "c.png")
    assert (
        resolve_image("c", [paper], ["../figures/"]) == (tmp_path / "figures" / "c.png").resolve()
    )
    assert resolve_image("c", [paper, tmp_path / "figures"], []) is not None
    assert resolve_image("missing", [paper], ["../figures/"]) is None


def test_resolve_image_does_not_accept_a_pdf_without_png(tmp_path: Path) -> None:
    (tmp_path / "only.pdf").write_bytes(b"%PDF")
    assert resolve_image("only.pdf", [tmp_path], []) is None


MASTER_PREAMBLE = r"""
\counterwithin{figure}{subsection}
\counterwithin{table}{subsection}
\renewcommand{\thefigure}{\thechapter.\arabic{section}.\arabic{subsection}-\arabic{figure}}
\renewcommand{\thetable}{\thechapter.\arabic{section}.\arabic{subsection}-\arabic{table}}
"""
FIG = "\\begin{figure}\\includegraphics{a}\\caption{c}\\end{figure}\n"
TAB = "\\begin{table}\\begin{tabular}{l}x\\end{tabular}\\caption{t}\\end{table}\n"


def _tags(tex: str) -> list[str]:
    floats = find_floats(tex)
    number_floats(floats, tex)
    return [f.tag for f in floats]


def test_master_thesis_numbering_follows_chapter_section_subsection() -> None:
    tex = (
        MASTER_PREAMBLE
        + "\\chapter{A}\\section{S}\\subsection{U}\n"
        + FIG
        + FIG
        + TAB
        + "\\subsection{V}\n"
        + FIG
        + "\\section*{Not counted}\n"
        + FIG
        + "\\section{S2}\\subsection{U}\n"
        + FIG
        + "\\chapter{B}\\section{S}\\subsection{U}\n"
        + FIG
        + TAB
    )
    assert _tags(tex) == [
        "Fig. 1.1.1-1",
        "Fig. 1.1.1-2",
        "Table 1.1.1-1",
        "Fig. 1.1.2-1",
        "Fig. 1.1.2-2",  # \section* is not counted, so the subsection (and the reset) is unchanged
        "Fig. 1.2.1-1",
        "Fig. 2.1.1-1",
        "Table 2.1.1-1",
    ]


def test_counters_reset_when_a_higher_level_changes() -> None:
    tex = MASTER_PREAMBLE + "\\chapter{A}\\section{S}\\subsection{U}\n" + FIG
    tex += "\\section{S2}\n" + FIG  # no new subsection, but the section changed => reset
    assert _tags(tex) == ["Fig. 1.1.1-1", "Fig. 1.2.0-1"]


def test_wccm_style_counterwithin_section_only() -> None:
    tex = (
        "\\counterwithin{figure}{section}\n"
        "\\section{A}" + FIG + FIG + "\\subsection{B}" + FIG + "\\section{C}" + FIG + TAB + TAB
    )
    # tables have no counterwithin, so they keep the plain running number
    assert _tags(tex) == ["Fig. 1.1", "Fig. 1.2", "Fig. 1.3", "Fig. 2.1", "Table 1", "Table 2"]


def test_counterwithin_with_chapters_uses_chapter_dot_section() -> None:
    tex = "\\counterwithin{figure}{section}\n\\chapter{A}\\section{S}" + FIG + "\\section{T}" + FIG
    assert _tags(tex) == ["Fig. 1.1.1", "Fig. 1.2.1"]


def test_numberwithin_is_treated_like_counterwithin() -> None:
    tex = "\\numberwithin{table}{section}\n\\section{A}" + TAB + "\\section{B}" + TAB
    assert _tags(tex) == ["Table 1.1", "Table 2.1"]


def test_plain_running_number_without_definitions() -> None:
    assert _tags("\\section{A}" + FIG + TAB + "\\section{B}" + FIG) == [
        "Fig. 1",
        "Table 1",
        "Fig. 2",
    ]


def test_uninterpretable_definition_warns_and_falls_back() -> None:
    tex = "\\renewcommand{\\thefigure}{\\Roman{figure}}\n\\section{A}" + FIG + FIG
    floats = find_floats(tex)
    warnings = number_floats(floats, tex)
    assert [f.tag for f in floats] == ["Fig. 1", "Fig. 2"]
    assert len(warnings) == 1 and "\\thefigure could not be interpreted" in warnings[0]


def test_floats_after_appendix_are_an_error() -> None:
    tex = "\\section{A}" + FIG + "\\appendix\n\\section{B}" + FIG
    floats = find_floats(tex)
    warnings = number_floats(floats, tex)
    assert floats[0].problems == []
    assert floats[1].problems == ["floats after \\appendix are not supported"]
    assert not any("appendix" in w for w in warnings)


def test_appendix_without_floats_is_silent() -> None:
    tex = "\\section{A}" + FIG + "\\appendix\n\\section{B}text"
    floats = find_floats(tex)
    assert number_floats(floats, tex) == []
    assert floats[0].problems == []


def test_commented_definitions_are_ignored() -> None:
    tex = "% \\counterwithin{figure}{section}\n\\section{A}" + FIG + "\\section{B}" + FIG
    assert _tags(tex) == ["Fig. 1", "Fig. 2"]


def test_references_use_the_same_number_as_the_caption() -> None:
    tex = (
        MASTER_PREAMBLE
        + "\\chapter{A}\\section{S}\\subsection{U}\n"
        + "see \\ref{fig:a}, \\autoref{tab:t}, \\cref{fig:a,tab:t}\n"
        + "\\begin{figure}\\includegraphics{a}\\caption{c}\\label{fig:a}\\end{figure}\n"
        + "\\begin{table}\\begin{tabular}{l}x\\end{tabular}\\caption{t}\\label{tab:t}\\end{table}\n"
    )
    prepared = prepare(tex)
    assert [f.tag for f in prepared.floats] == ["Fig. 1.1.1-1", "Table 1.1.1-1"]
    assert "see Fig. 1.1.1-1, Table 1.1.1-1, Fig. 1.1.1-1, Table 1.1.1-1" in prepared.tex


def test_definition_split_over_lines_with_comment_markers() -> None:
    tex = (
        "\\renewcommand{\\thefigure}{%\n"
        "  \\thechapter.\\arabic{section}.\\arabic{subsection}-\\arabic{figure}}\n"
        "\\counterwithin{figure}{subsection}\n"
        "\\chapter{A}\\section{S}\\subsection{U}" + FIG
    )
    assert _tags(tex) == ["Fig. 1.1.1-1"]


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("図~\\ref{fig:a}", "図~1"),
        ("表 \\ref{tab:t}", "表 1"),
        ("Fig.~\\ref{fig:a}", "Fig.~1"),
        ("Table~\\ref{tab:t}", "Table~1"),
        ("図と表~\\ref{tab:t}", "図と表~1"),  # a particle before 表 is allowed
        ("ふぐ表~\\ref{tab:t}", "ふぐ表~Table 1"),  # 表 inside a word is not a prefix
        ("（図~\\ref{fig:a}）", "（図~1）"),
        ("上図~\\ref{fig:a}", "上図~Fig. 1"),
        ("see \\ref{fig:a}", "see Fig. 1"),
        ("図~\\autoref{fig:a}", "図~Fig. 1"),
        ("図~\\cref{fig:a,tab:t}", "図~Fig. 1, Table 1"),
    ],
)
def test_ref_after_a_prefix_word_keeps_only_the_number(source: str, expected: str) -> None:
    tex = (
        "\\begin{figure}\\includegraphics{a}\\caption{c}\\label{fig:a}\\end{figure}"
        "\\begin{table}\\begin{tabular}{l}x\\end{tabular}\\caption{t}\\label{tab:t}\\end{table}"
    )
    floats = find_floats(tex)
    number_floats(floats, tex)
    assert replace_references(source, floats)[0] == expected


# --- numbering defaults for documents with chapters, checked against real LaTeX ----------------


def test_chapters_reset_figures_and_tables_by_default() -> None:
    tex = "\\chapter{A}" + FIG + FIG + TAB + "\\chapter{B}" + FIG + TAB
    assert _tags(tex) == ["Fig. 1.1", "Fig. 1.2", "Table 1.1", "Fig. 2.1", "Table 2.1"]


def test_renewed_arabic_format_still_resets_per_chapter() -> None:
    tex = "\\renewcommand{\\thefigure}{\\arabic{figure}}\n\\chapter{A}" + FIG + FIG
    tex += "\\chapter{B}" + FIG
    assert _tags(tex) == ["Fig. 1", "Fig. 2", "Fig. 1"]


def test_counterwithin_star_resets_without_changing_the_format() -> None:
    tex = "\\counterwithin*{figure}{section}\n\\section{A}" + FIG + FIG + "\\section{B}" + FIG
    floats = find_floats(tex)
    warnings = number_floats(floats, tex)
    assert [f.tag for f in floats] == ["Fig. 1", "Fig. 2", "Fig. 1"]
    assert any("\\counterwithin*" in w for w in warnings)


@pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex is not installed")
@pytest.mark.parametrize(
    ("name", "documentclass", "preamble", "body"),
    [
        ("report_default", "report", "", "\\chapter{A}FIG FIG TAB \\chapter{B}FIG TAB"),
        ("article_default", "article", "", "\\section{A}FIG \\section{B}FIG"),
        ("article_star_section", "article", "", "\\section*{A}FIG \\section{B}FIG"),
        (
            "book_within_section",
            "book",
            "\\counterwithin{figure}{section}",
            "\\chapter{A}\\section{S}FIG \\section{T}FIG \\chapter{B}\\section{S}FIG",
        ),
        (
            "report_arabic",
            "report",
            "\\renewcommand{\\thefigure}{\\arabic{figure}}",
            "\\chapter{A}FIG FIG \\chapter{B}FIG",
        ),
        (
            "book_within_subsection",
            "book",
            "\\counterwithin{figure}{subsection}",
            "\\chapter{A}\\section{S}\\subsection{U}FIG \\section{S2}FIG",
        ),
        (
            "master_style",
            "report",
            (
                "\\counterwithin{figure}{subsection}\n"
                "\\renewcommand{\\thefigure}"
                "{\\thechapter.\\arabic{section}.\\arabic{subsection}-\\arabic{figure}}"
            ),
            (
                "\\chapter{A}\\section{S}\\subsection{U}FIG FIG \\subsection{V}FIG \\chapter{B}"
                "\\section{S}\\subsection{U}FIG"
            ),
        ),
        (
            "no_caption",
            "article",
            "",
            "\\section{A}FIG \\begin{figure}\\rule{1cm}{1cm}\\end{figure}FIG",
        ),
    ],
)
def test_numbers_match_what_pdflatex_prints(
    tmp_path: Path, name: str, documentclass: str, preamble: str, body: str
) -> None:
    counter = iter(range(1, 100))

    def figure(_match: re.Match[str]) -> str:
        label = f"f{next(counter)}"
        return (
            "\\begin{figure}\\rule{1cm}{1cm}"
            f"\\caption{{c\\label{{{label}}}}}\\end{{figure}}\n"
        )

    def table(_match: re.Match[str]) -> str:
        label = f"t{next(counter)}"
        return (
            "\\begin{table}\\begin{tabular}{l}x\\end{tabular}"
            f"\\caption{{t\\label{{{label}}}}}\\end{{table}}\n"
        )

    body = re.sub(r"FIG", figure, re.sub(r"TAB", table, body))
    tex = (
        f"\\documentclass{{{documentclass}}}\n{preamble}\n"
        f"\\begin{{document}}\n{body}\n\\end{{document}}\n"
    )
    source = tmp_path / f"{name}.tex"
    source.write_text(tex, encoding="utf-8")
    for _ in range(2):
        subprocess.run(
            ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", source.name],
            cwd=tmp_path,
            capture_output=True,
            check=True,
        )
    aux = (tmp_path / f"{name}.aux").read_text(encoding="utf-8")
    real = {m.group(1): m.group(2) for m in re.finditer(r"\\newlabel\{([^}]*)\}\{\{([^}]*)\}", aux)}
    floats = find_floats(tex)
    number_floats(floats, tex)
    ours = {f.label: f.display for f in floats if f.label and f.numbered}
    assert ours and ours == {k: v for k, v in real.items() if k in ours}


# --- caption and structure edge cases ---------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        "\\begin{subfigure}{.5\\linewidth}\\includegraphics{a}\\caption{x}\\end{subfigure}",
        "\\begin{minipage}{.5\\linewidth}\\includegraphics{a}\\caption{x}\\end{minipage}",
        "\\includegraphics{a}\\caption{outer}\\subfloat[x]{\\includegraphics{b}}",
        "\\includegraphics{a}\\caption{one}\\caption{two}",
    ],
)
def test_nested_captions_are_an_error(body: str) -> None:
    (item,) = find_floats(f"\\begin{{figure}}{body}\\end{{figure}}")
    assert "nested caption (subfigure) is not supported; combine them into one PNG" in item.problems


def test_caption_inside_a_minipage_of_a_table_is_nested_too() -> None:
    (item,) = find_floats(
        "\\begin{table}\\begin{minipage}{3cm}\\begin{tabular}{l}x\\end{tabular}"
        "\\caption{c}\\end{minipage}\\end{table}"
    )
    assert any(p.startswith("nested caption") for p in item.problems)


def test_a_minipage_without_a_caption_inside_is_fine() -> None:
    (item,) = find_floats(
        "\\begin{figure}\\begin{minipage}{3cm}\\includegraphics{a}\\end{minipage}"
        "\\caption{c}\\end{figure}"
    )
    assert item.problems == [] and item.image == "a"


def test_warnings_for_markup_that_can_shift_the_numbers() -> None:
    tex = (
        "\\usepackage{longtable}\\setcounter{figure}{10}\\addtocounter{table}{2}\n"
        "\\section{A}" + FIG + "\\captionof{figure}{x}\n"
        "\\begin{longtable}{l}x\\caption{lt}\\\\\\end{longtable}\n"
    )
    floats = find_floats(tex)
    warnings = number_floats(floats, tex)
    text = "\n".join(warnings)
    assert "\\setcounter{figure}" in text and "\\addtocounter{table}" in text
    assert "\\captionof" in text and "longtable" in text


def test_no_warning_when_nothing_risky_is_used() -> None:
    tex = "\\section{A}" + FIG
    floats = find_floats(tex)
    assert number_floats(floats, tex) == []


@pytest.mark.parametrize(
    "wrapper",
    [
        "\\begin{{verbatim}}{fig}\\end{{verbatim}}",
        "\\begin{{lstlisting}}{fig}\\end{{lstlisting}}",
        "\\newcommand{{\\myfig}}{{{fig}}}",
        "\\renewcommand{{\\myfig}}[1]{{{fig}}}",
        "\\verb|{fig}|",
        "\\newenvironment{{boxed}}{{{fig}}}{{}}",
    ],
)
def test_floats_inside_code_and_macro_definitions_are_ignored(wrapper: str) -> None:
    fig = "\\begin{figure}\\includegraphics{a}\\caption{c}\\end{figure}"
    tex = wrapper.format(fig=fig) + "\n" + FIG
    floats = find_floats(tex)
    assert len(floats) == 1  # only the real one after the definition


def test_headings_inside_verbatim_are_not_counted() -> None:
    tex = "\\begin{verbatim}\n\\section{fake}\n\\end{verbatim}\n\\counterwithin{figure}{section}\n"
    tex += "\\section{real}" + FIG
    assert _tags(tex) == ["Fig. 1.1"]


def test_table_with_two_tabulars_is_a_problem() -> None:
    (item,) = find_floats(
        "\\begin{table}\\begin{tabular}{l}a\\end{tabular}\\begin{tabular}{l}b\\end{tabular}"
        "\\caption{c}\\end{table}"
    )
    assert "has 2 tabular environments; only one is supported" in item.problems


# --- plain_text ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("latex", "expected"),
    [
        ("x\\\\y", "x y"),  # the word after a line break must survive
        ("a\\\\ b \\\\c", "a b c"),
        ("\\frac{a}{b}", "a/b"),
        ("\\frac{a+1}{b}", "(a+1)/b"),
        ("\\sqrt{x}", "√x"),
        ("\\sqrt{x+1}", "√(x+1)"),
        ("90$^{\\circ}$C", "90°C"),
        ("90$^\\circ$C", "90°C"),
        ("\\left( a \\right)", "( a )"),
        ("\\mathcal{A} set", "A set"),
    ],
)
def test_plain_text_improvements(latex: str, expected: str) -> None:
    assert plain_text(latex) == expected


def test_plain_text_reports_unknown_commands_but_keeps_their_content() -> None:
    unknown: set[str] = set()
    assert plain_text("\\mathcal{A} and \\fancy{B}", unknown) == "A and B"
    assert unknown == {"mathcal", "fancy"}


def test_unknown_commands_in_a_caption_and_a_cell_become_warnings() -> None:
    (figure,) = find_floats(
        "\\begin{figure}\\includegraphics{a}\\caption{\\mathcal{A}}\\end{figure}"
    )
    assert "warning: unknown LaTeX command \\mathcal in caption was dropped" in figure.problems
    (table,) = find_floats(
        "\\begin{table}\\begin{tabular}{l}\\mathcal{B} \\\\ \\end{tabular}\\caption{c}\\end{table}"
    )
    assert "warning: unknown LaTeX command \\mathcal in cell was dropped" in table.problems


# --- references --------------------------------------------------------------------------------


def test_mixed_cref_keeps_non_float_labels_as_ref() -> None:
    tex = "\\begin{figure}\\includegraphics{a}\\caption{c}\\label{fig:a}\\end{figure}"
    floats = find_floats(tex)
    number_floats(floats, tex)
    out, warnings = replace_references(
        "see \\cref{fig:a, sec:x} and \\cref{sec:y}\\label{sec:x}\\label{sec:y}", floats
    )
    assert out.startswith("see Fig. 1, \\ref{sec:x} and \\cref{sec:y}")
    assert warnings == []


# --- resolve_image: allowed directories ---------------------------------------------------------


def test_resolve_image_rejects_absolute_paths_and_dotdot_escapes(tmp_path: Path) -> None:
    paper = tmp_path / "papers" / "p"
    paper.mkdir(parents=True)
    _png(tmp_path / "secret.png")
    with pytest.raises(OutsideAllowedDirectories):
        resolve_image(str(tmp_path / "secret.png"), [paper], [])
    with pytest.raises(OutsideAllowedDirectories):
        resolve_image("../../secret.png", [paper], [])
    with pytest.raises(OutsideAllowedDirectories):
        resolve_image("C:\\x\\a.png", [paper], [])


def test_resolve_image_allows_dotdot_that_stays_inside_an_allowed_directory(tmp_path: Path) -> None:
    paper = tmp_path / "papers" / "p"
    figures = tmp_path / "figures"
    paper.mkdir(parents=True)
    _png(figures / "ok.png")
    assert (
        resolve_image("ok", [paper, figures], ["../../figures/"]) == (figures / "ok.png").resolve()
    )


def test_resolve_image_symlinks(tmp_path: Path) -> None:
    paper = tmp_path / "paper"
    paper.mkdir()
    outside = tmp_path / "outside"
    _png(outside / "evil.png")
    _png(paper / "real.png")
    (paper / "inside.png").symlink_to(paper / "real.png")
    (paper / "evil.png").symlink_to(outside / "evil.png")
    (paper / "linkdir").symlink_to(outside, target_is_directory=True)
    assert resolve_image("inside.png", [paper], []) == (paper / "real.png").resolve()
    with pytest.raises(OutsideAllowedDirectories):
        resolve_image("evil.png", [paper], [])
    with pytest.raises(OutsideAllowedDirectories):
        resolve_image("linkdir/evil.png", [paper], [])


def test_a_valid_candidate_wins_over_an_outside_one(tmp_path: Path) -> None:
    paper = tmp_path / "paper"
    figures = tmp_path / "figures"
    outside = tmp_path / "outside"
    _png(outside / "x.png")
    _png(figures / "x.png")
    paper.mkdir()
    (paper / "x.png").symlink_to(outside / "x.png")
    assert resolve_image("x", [paper, figures], []) == (figures / "x.png").resolve()


# --- sections and equations --------------------------------------------------------------------

THESIS = r"""
\documentclass[book]{jlreq}
\counterwithin*{equation}{section}
\counterwithin*{equation}{subsection}
\renewcommand{\theequation}{\thesubsection-\arabic{equation}}
\begin{document}
\chapter{One}
\chapter{Two}\label{chap:two}
\section{S}
\begin{equation}a=b\label{eq:s}\end{equation}
\subsection{T}\label{sec:t}
\begin{equation}c=d\label{eq:t}\end{equation}
\begin{equation*}e=f\end{equation*}
\begin{equation}g=h\nonumber\end{equation}
\begin{equation}i=j\label{eq:t2}\end{equation}
\subsubsection{U}\label{sec:u}
\paragraph{P}\label{sec:p}
\section*{Unnumbered}\label{sec:star}
\appendix
\chapter{Derivation}
\begin{equation}k=l\label{eq:app}\end{equation}
\end{document}
"""


def test_cross_references_follow_the_pdf_numbering() -> None:
    refs = number_cross_references(THESIS)
    assert refs.numbers["chap:two"] == "2"
    assert refs.numbers["eq:s"] == "2.1.0-1"
    assert refs.numbers["sec:t"] == "2.1.1"
    assert refs.numbers["eq:t"] == "2.1.1-1"
    assert refs.numbers["eq:t2"] == "2.1.1-2"  # starred and \nonumber equations are skipped
    assert refs.numbers["sec:u"] == "2.1.1.1"  # jlreq numbers subsubsections
    assert refs.numbers["sec:p"] == "2.1.1.1"  # \paragraph is unnumbered: parent number
    assert refs.numbers["sec:star"] == "2.1.1.1"  # \section* does not step the counter
    assert refs.numbers["eq:app"] == "A.0.0-1"
    assert {"sec:u", "sec:p", "sec:star"} <= refs.word_mismatch
    assert "eq:app" not in refs.word_mismatch  # equation numbers are written into the DOCX
    assert refs.warnings == []


def test_equation_numbers_are_written_into_the_equation() -> None:
    out = insert_equation_numbers(THESIS, number_cross_references(THESIS))
    assert "a=b\\label{eq:s}\\qquad\\text{(2.1.0-1)}\\end{equation}" in out
    assert "e=f\\end{equation*}" in out
    assert "g=h\\nonumber\\end{equation}" in out


def test_section_and_equation_references_are_replaced() -> None:
    body = THESIS + "式\\eqref{eq:t}と\\ref{eq:t}, \\ref{sec:t}項, \\ref{sec:u}"
    out, warnings = replace_references(body, [], number_cross_references(body))
    assert out.endswith("式(2.1.1-1)と2.1.1-1, 2.1.1項, 2.1.1.1")
    assert any(w.startswith("sec:u: the reference uses the PDF number") for w in warnings)


def test_without_chapters_equations_are_numbered_through() -> None:
    tex = "\\section{A}\\begin{equation}x\\label{eq:a}\\end{equation}\\section{B}\\label{sec:b}"
    refs = number_cross_references(tex)
    assert refs.numbers == {"eq:a": "1", "sec:b": "2"}
