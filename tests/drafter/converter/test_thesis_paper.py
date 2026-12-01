"""thesis-paper: 図表の抽出・採番・参照置換・環境除去・表の解析・画像解決。"""

from pathlib import Path

import pytest
from PIL import Image

from drafter.converter.thesis_paper import (
    find_floats,
    mask_comments,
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
    assert "\\ref{eq:1}" in prepared.tex  # equations and sections are left alone
    assert "\\ref{sec:m}" in prepared.tex
    assert prepared.warnings == []


def test_undefined_label_warns_and_is_kept() -> None:
    floats = find_floats("\\begin{figure}\\includegraphics{a}\\label{fig:a}\\end{figure}")
    number_floats(floats)
    out, warnings = replace_references("see \\ref{fig:zz} and \\ref{fig:a}", floats)
    assert "\\ref{fig:zz}" in out and "Fig. 1" in out
    assert warnings == ["undefined label: fig:zz"]


def test_reference_in_comment_is_untouched() -> None:
    floats = find_floats("\\begin{figure}\\includegraphics{a}\\label{fig:a}\\end{figure}")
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


def test_float_without_caption_warns_and_leaves_only_its_number() -> None:
    tex = "a\n\\begin{figure}\\includegraphics{x}\\end{figure}\nb"
    prepared = prepare(tex)
    (item,) = prepared.floats
    assert any(p.startswith("warning: no \\caption") for p in item.problems)
    assert prepared.tex.split("\n\n") == ["a", "Fig. 1", "b"]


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


def test_appendix_warns_but_keeps_counting() -> None:
    tex = "\\section{A}" + FIG + "\\appendix\n\\section{B}" + FIG
    floats = find_floats(tex)
    warnings = number_floats(floats, tex)
    assert [f.tag for f in floats] == ["Fig. 1", "Fig. 2"]
    assert any("\\appendix" in w for w in warnings)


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
        ("see \\ref{fig:a}", "see Fig. 1"),
        ("図~\\autoref{fig:a}", "図~Fig. 1"),
        ("図~\\cref{fig:a,tab:t}", "図~Fig. 1, Table 1"),
    ],
)
def test_ref_after_a_prefix_word_keeps_only_the_number(source: str, expected: str) -> None:
    tex = (
        "\\begin{figure}\\includegraphics{a}\\label{fig:a}\\end{figure}"
        "\\begin{table}\\begin{tabular}{l}x\\end{tabular}\\label{tab:t}\\end{table}"
    )
    floats = find_floats(tex)
    number_floats(floats, tex)
    assert replace_references(source, floats)[0] == expected
