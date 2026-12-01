"""thesis-paper モード: 原稿から図表を取り出し、本文から除いて参照番号を置き換える。

``compile:docx format=thesis-paper`` は、本文 DOCX と図表 PPTX を1回で出す。このモジュールは
Pandoc に渡す前の TeX（``\\input{}`` 展開済み）に対して、次の処理を行う。

1. ``figure``/``table`` 環境（``*`` 付きを含む）を出現順に取り出し、図と表を別々に採番する。
2. ``\\ref``・``\\autoref``・``\\cref``・``\\Cref`` を ``Fig. N``／``Table N`` に置き換える。
3. 環境を本文から取り除く。

``%`` 以降のコメントは解析から除く（位置は変えない）。環境のネスト（``center`` 等）は問わない。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

Kind = Literal["figure", "table"]

_PREFIX: dict[Kind, str] = {"figure": "Fig.", "table": "Table"}

_ENV = re.compile(r"\\begin\{(figure|table)(\*?)\}")
_CAPTION = re.compile(r"\\caption\*?\s*(?:\[[^\]]*\])?\s*\{")
_LABEL = re.compile(r"\\label\{([^{}]*)\}")
_INCLUDE = re.compile(r"\\includegraphics\*?\s*(?:\[[^\]]*\])?\s*\{([^{}]*)\}")
_GRAPHICSPATH = re.compile(r"\\graphicspath\s*\{")
_OTHER_IMAGE_SUFFIXES = {".pdf", ".svg", ".jpg", ".jpeg", ".eps", ".gif", ".tif", ".tiff"}
_PREFIXED = re.compile(r"(?:図|表|Figs?\.?|Figure|Tables?|Tab\.?)\s*~?\s*$")
_REF = re.compile(r"\\(ref|autoref|cref|Cref)\s*\{([^{}]*)\}")
_TABULAR = re.compile(r"\\begin\{(tabular\*?|tabularx|longtable)\}")

_GREEK = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε",
    "zeta": "ζ", "eta": "η", "theta": "θ", "vartheta": "θ", "iota": "ι", "kappa": "κ",
    "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ", "pi": "π", "rho": "ρ", "sigma": "σ",
    "tau": "τ", "upsilon": "υ", "phi": "φ", "varphi": "φ", "chi": "χ", "psi": "ψ", "omega": "ω",
    "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ", "Pi": "Π",
    "Sigma": "Σ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
    "times": "×", "pm": "±", "cdot": "·", "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥",
    "approx": "≈", "sim": "∼", "neq": "≠", "infty": "∞", "circ": "°", "degree": "°",
    "rightarrow": "→", "to": "→", "leftarrow": "←", "partial": "∂", "nabla": "∇",
}  # fmt: skip
_SUP = str.maketrans("0123456789+-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻")
_SUB = str.maketrans("0123456789+-", "₀₁₂₃₄₅₆₇₈₉₊₋")
_UNWRAP = (
    "textbf", "textit", "textrm", "textsf", "texttt", "emph", "mathrm", "mathbf", "mathit",
    "mathsf", "text", "textnormal", "underline", "bf", "it",
)  # fmt: skip
_RULES = re.compile(
    r"\\(?:hline|toprule|midrule|bottomrule|noalign|endhead|endfirsthead|endfoot|endlastfoot)\b"
    r"|\\cline\{[^}]*\}|\\cmidrule\s*(?:\([^)]*\))?\s*\{[^}]*\}"
    r"|\\(?:rowcolor|cellcolor)\s*(?:\[[^\]]*\])?\s*\{[^}]*\}"
)


@dataclass
class Float:
    """原稿中の1つの図または表。"""

    kind: Kind
    number: int
    label: str | None
    caption: str
    start: int
    end: int
    image: str | None = None
    rows: list[list[str]] = field(default_factory=list)
    merges: list[tuple[int, int, int]] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    display: str = ""
    caption_tex: str = ""  # DOCX 用に LaTeX のまま保持した caption（\\label を除く）

    @property
    def tag(self) -> str:
        """``Fig. 1``・``Table 2``・``Fig. 3.2.1-4`` のような表示名（PDF に出る番号と同じ）。"""
        return f"{_PREFIX[self.kind]} {self.display or self.number}"


def mask_comments(tex: str) -> str:
    """``%`` 以降のコメントを同じ長さの空白に置き換える（位置を保つ）。"""
    lines = tex.split("\n")
    out: list[str] = []
    for line in lines:
        cut = _comment_start(line)
        out.append(line if cut is None else line[:cut] + " " * (len(line) - cut))
    return "\n".join(out)


def _comment_start(line: str) -> int | None:
    backslashes = 0
    for index, char in enumerate(line):
        if char == "\\":
            backslashes += 1
            continue
        if char == "%" and backslashes % 2 == 0:
            return index
        backslashes = 0
    return None


def read_group(text: str, start: int) -> tuple[str, int] | None:
    """``text[start] == "{"`` から対応する ``}`` までを読み、(内容, 閉じ括弧の次の位置) を返す。"""
    if start >= len(text) or text[start] != "{":
        return None
    depth = 0
    index = start
    while index < len(text):
        char = text[index]
        if char == "\\":
            index += 2
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1 : index], index + 1
        index += 1
    return None


def parse_graphicspath(masked: str) -> list[str]:
    """``\\graphicspath{{a/}{b/}}`` のディレクトリ一覧を返す。"""
    match = _GRAPHICSPATH.search(masked)
    if match is None:
        return []
    group = read_group(masked, match.end() - 1)
    if group is None:
        return []
    paths: list[str] = []
    inner = group[0]
    index = 0
    while index < len(inner):
        if inner[index] == "{":
            item = read_group(inner, index)
            if item is None:
                break
            paths.append(item[0].strip())
            index = item[1]
        else:
            index += 1
    return [p for p in paths if p]


def plain_text(latex: str) -> str:
    """LaTeX の断片を、可能な範囲で平文にする（キャプションとセル用）。"""
    text = _LABEL.sub("", latex)
    text = re.sub(
        r"\\(?:cite\w*|ref|autoref|cref|Cref|footnote)\s*(?:\[[^\]]*\])?\{[^{}]*\}", "", text
    )
    for _ in range(3):
        for name in _UNWRAP:
            text = re.sub(rf"\\{name}\s*\{{([^{{}}]*)\}}", r"\1", text)
    text = re.sub(r"\\textsuperscript\s*\{([^{}]*)\}", lambda m: "^" + m.group(1), text)
    text = re.sub(r"\^\s*\{([^{}]*)\}", lambda m: _script(m.group(1), _SUP, "^"), text)
    text = re.sub(r"\^\s*([0-9+\-])", lambda m: m.group(1).translate(_SUP), text)
    text = re.sub(r"_\s*\{([^{}]*)\}", lambda m: _script(m.group(1), _SUB, "_"), text)
    text = re.sub(r"_\s*([0-9])", lambda m: m.group(1).translate(_SUB), text)
    text = re.sub(r"\\([A-Za-z]+)\s*", lambda m: _GREEK.get(m.group(1), ""), text)
    text = text.replace("\\\\", " ").replace("\\,", " ").replace("\\;", " ")
    text = re.sub(r"\\([%&_#$])", r"\1", text)
    text = text.replace("~", " ").replace("$", "")
    text = re.sub(r"[{}]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _script(value: str, table: dict[int, int], marker: str) -> str:
    stripped = value.strip()
    if stripped and all(ch in "0123456789+-" for ch in stripped):
        return stripped.translate(table)
    return marker + stripped


def _extract_caption(content: str) -> tuple[str, str]:
    """``\\caption`` の (平文, LaTeX のまま) を返す。LaTeX 側は ``\\label`` と空行を除く。"""
    match = _CAPTION.search(content)
    if match is None:
        return "", ""
    group = read_group(content, match.end() - 1)
    if group is None:
        return "", ""
    raw = re.sub(r"\s*\n\s*\n\s*", " ", _LABEL.sub("", group[0])).strip()
    return plain_text(group[0]), raw


def _split_top_level(text: str, separator: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    last = 0
    index = 0
    while index < len(text):
        char = text[index]
        if char == "\\":
            if separator == "\\\\" and text.startswith("\\\\", index):
                if depth == 0:
                    parts.append(text[last:index])
                    index += 2
                    optional = re.match(r"\s*\[[^\]]*\]", text[index:])
                    if optional:
                        index += optional.end()
                    last = index
                    continue
                index += 2
                continue
            index += 2
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
        elif char == separator and depth == 0 and separator == "&":
            parts.append(text[last:index])
            last = index + 1
        index += 1
    parts.append(text[last:])
    return parts


def parse_tabular(content: str) -> tuple[list[list[str]], list[tuple[int, int, int]], list[str]]:
    """``tabular`` を行列にする。(行, 結合 (行, 列, 幅), 警告) を返す。"""
    match = _TABULAR.search(content)
    if match is None:
        return [], [], []
    name = match.group(1)
    position = match.end()
    groups = 2 if name in {"tabular*", "tabularx"} else 1
    for _ in range(groups):
        group = read_group(content, _skip_spaces(content, position))
        if group is None:
            break
        position = group[1]
    end = content.find(f"\\end{{{name}}}", position)
    body = content[position : end if end != -1 else len(content)]
    body = _RULES.sub("", body)
    warnings: list[str] = []
    rows: list[list[str]] = []
    merges: list[tuple[int, int, int]] = []
    for raw_row in _split_top_level(body, "\\\\"):
        if not raw_row.strip():
            continue
        cells: list[str] = []
        for cell in _split_top_level(raw_row, "&"):
            stripped = cell.strip()
            multi = re.match(r"\\multicolumn\s*\{(\d+)\}\s*\{[^{}]*\}\s*", stripped)
            if multi:
                span = int(multi.group(1))
                inner = read_group(stripped, multi.end())
                merges.append((len(rows), len(cells), span))
                cells.append(plain_text(inner[0] if inner else ""))
                cells.extend([""] * (span - 1))
                warnings.append("\\multicolumn was merged")
            else:
                if "\\multirow" in stripped:
                    warnings.append("\\multirow was flattened to its text")
                    stripped = re.sub(r"\\multirow\s*\{[^{}]*\}\s*\{[^{}]*\}\s*", "", stripped)
                cells.append(plain_text(stripped))
        rows.append(cells)
    width = max((len(row) for row in rows), default=0)
    for row in rows:
        row.extend([""] * (width - len(row)))
    return rows, merges, sorted(set(warnings))


def _skip_spaces(text: str, position: int) -> int:
    while position < len(text) and text[position].isspace():
        position += 1
    return position


def find_floats(tex: str) -> list[Float]:
    """``figure``/``table`` 環境を出現順に取り出す（番号は :func:`number_floats` で付ける）。"""
    masked = mask_comments(tex)
    floats: list[Float] = []
    position = 0
    while True:
        match = _ENV.search(masked, position)
        if match is None:
            break
        kind: Kind = "figure" if match.group(1) == "figure" else "table"
        closing = f"\\end{{{match.group(1)}{match.group(2)}}}"
        close_at = masked.find(closing, match.end())
        if close_at == -1:
            raise ValueError(f"unclosed {match.group(0)} at offset {match.start()}")
        end = close_at + len(closing)
        content = masked[match.end() : close_at]
        label = _LABEL.search(content)
        plain, raw = _extract_caption(content)
        item = Float(
            kind=kind,
            number=0,
            label=label.group(1).strip() if label else None,
            caption=plain,
            caption_tex=raw,
            start=match.start(),
            end=end,
        )
        _fill_content(item, content)
        if not plain:
            item.problems.append(
                "warning: no \\caption (it is numbered anyway; the PDF number may differ)"
            )
        floats.append(item)
        position = end
    return floats


def _fill_content(item: Float, content: str) -> None:
    if item.kind == "figure":
        images = [m.group(1).strip() for m in _INCLUDE.finditer(content)]
        if not images:
            item.problems.append("no \\includegraphics found")
        elif len(images) > 1:
            item.problems.append(
                f"{len(images)} \\includegraphics in one figure (1 figure = 1 PNG): "
                + ", ".join(images)
            )
        else:
            item.image = images[0]
        return
    rows, merges, warnings = parse_tabular(content)
    if not rows:
        item.problems.append("no tabular found")
        return
    item.rows = rows
    item.merges = merges
    item.problems.extend(f"warning: {w}" for w in warnings)


_HEADING = re.compile(r"\\(chapter|section|subsection)(?!\*)(?![A-Za-z])\s*(?:\[[^\]]*\])?\s*\{")
_LEVELS = ("chapter", "section", "subsection")
_UNSUPPORTED_COUNTER = re.compile(r"\\(?:Roman|roman|Alph|alph|fnsymbol)\b")


@dataclass
class NumberingRule:
    """図または表の番号の付け方（LaTeX のカウンター定義から読み取る）。"""

    within: str | None = None  # ``\\counterwithin{figure}{section}`` のリセット階層
    tokens: list[tuple[str, str]] | None = None  # ``\\thefigure`` の再定義。(種別, 値)


def parse_numbering_rule(masked: str, kind: Kind) -> tuple[NumberingRule, list[str]]:
    """プリアンブルの ``\\counterwithin``・``\\renewcommand{\\thefigure}`` を読む。"""
    rule = NumberingRule()
    warnings: list[str] = []
    within = re.search(
        rf"\\(?:counterwithin|numberwithin)\*?\s*\{{{kind}\}}\s*\{{(chapter|section|subsection)\}}",
        masked,
    )
    if within:
        rule.within = within.group(1)
    renew = re.search(rf"\\renewcommand\*?\s*\{{?\\the{kind}\}}?\s*\{{", masked)
    if renew:
        group = read_group(masked, renew.end() - 1)
        tokens = _tokenize_counter(group[0]) if group else None
        if tokens is None:
            warnings.append(
                f"\\the{kind} could not be interpreted; using the default {kind} numbering"
            )
        else:
            rule.tokens = tokens
    return rule, warnings


def _tokenize_counter(body: str) -> list[tuple[str, str]] | None:
    tokens: list[tuple[str, str]] = []
    index = 0
    while index < len(body):
        char = body[index]
        if char == "\\":
            arabic = re.match(
                r"\\arabic\s*\{(chapter|section|subsection|figure|table)\}", body[index:]
            )
            level = re.match(r"\\the(chapter|section|subsection)(?![A-Za-z])", body[index:])
            if arabic:
                tokens.append(("arabic", arabic.group(1)))
                index += arabic.end()
            elif level:
                tokens.append(("the", level.group(1)))
                index += level.end()
            else:
                return None
            continue
        if char not in "{} \t\r\n":
            tokens.append(("lit", char))
        index += 1
    return tokens


def _heading_positions(masked: str) -> list[tuple[int, str]]:
    return [(m.start(), m.group(1)) for m in _HEADING.finditer(masked)]


def _the_level(level: str, counters: dict[str, int], has_chapters: bool) -> str:
    """LaTeX の既定の ``\\thechapter``・``\\thesection``・``\\thesubsection``。"""
    if level == "chapter":
        return str(counters["chapter"])
    section = (
        f"{counters['chapter']}.{counters['section']}" if has_chapters else str(counters["section"])
    )
    if level == "section":
        return section
    return f"{section}.{counters['subsection']}"


def _render(
    rule: NumberingRule, counters: dict[str, int], value: int, kind: Kind, has_chapters: bool
) -> str:
    if rule.tokens is not None:
        parts: list[str] = []
        for token, argument in rule.tokens:
            if token == "lit":
                parts.append(argument)
            elif token == "the":
                parts.append(_the_level(argument, counters, has_chapters))
            else:
                parts.append(str(value if argument == kind else counters.get(argument, 0)))
        return "".join(parts)
    if rule.within:
        return f"{_the_level(rule.within, counters, has_chapters)}.{value}"
    return str(value)


def number_floats(floats: list[Float], tex: str = "") -> list[str]:
    """図と表を別々に採番し、PDF に出る番号と同じ表示名を付ける。警告を返す。

    原稿の ``\\counterwithin``・``\\renewcommand{\\thefigure}`` に従って、章・節・項の
    カウンターを追う。定義が無ければ 1 からの通し番号。解釈できない定義は警告して通し番号に
    戻す。``\\appendix`` 以降は特別扱いしない（警告のみ）。
    """
    masked = mask_comments(tex)
    warnings: list[str] = []
    rules: dict[Kind, NumberingRule] = {}
    for kind in ("figure", "table"):
        rules[kind], found = parse_numbering_rule(masked, kind)
        warnings.extend(found)
    if re.search(r"\\appendix(?![A-Za-z])", masked):
        warnings.append("\\appendix numbering is not supported; numbers continue the main counters")
    headings = _heading_positions(masked)
    has_chapters = any(level == "chapter" for _, level in headings)
    counters = {level: 0 for level in _LEVELS}
    seen: dict[Kind, tuple[int, ...] | None] = {"figure": None, "table": None}
    values: dict[Kind, int] = {"figure": 0, "table": 0}
    cursor = 0
    for item in sorted(floats, key=lambda f: f.start):
        while cursor < len(headings) and headings[cursor][0] < item.start:
            level = headings[cursor][1]
            counters[level] += 1
            for lower in _LEVELS[_LEVELS.index(level) + 1 :]:
                counters[lower] = 0
            cursor += 1
        rule = rules[item.kind]
        key = None
        if rule.within:
            depth = _LEVELS.index(rule.within) + 1
            key = tuple(counters[level] for level in _LEVELS[:depth])
        if key != seen[item.kind]:
            values[item.kind] = 0
            seen[item.kind] = key
        values[item.kind] += 1
        item.number = values[item.kind]
        item.display = _render(rule, counters, item.number, item.kind, has_chapters)
    return warnings


def replace_references(tex: str, floats: list[Float]) -> tuple[str, list[str]]:
    """``\\ref`` 系を ``Fig. N``／``Table N`` に置き換える。(置換後の TeX, 警告) を返す。

    図表以外のラベル（節・数式）への参照は触らない。どの ``\\label`` にも無いラベルは警告する。
    ``図~\\ref{}`` のように直前に「図」「表」「Fig.」「Table」がある ``\\ref`` は、接頭辞が二重に
    ならないよう番号だけにする。
    """
    by_label = {item.label: item for item in floats if item.label}
    masked = mask_comments(tex)
    defined = {m.group(1).strip() for m in _LABEL.finditer(masked)}
    warnings: list[str] = []

    def replace(match: re.Match[str]) -> str:
        if masked[match.start()] != "\\" or masked[match.start() : match.end()] != match.group(0):
            return match.group(0)
        labels = [part.strip() for part in match.group(2).split(",") if part.strip()]
        unknown = [name for name in labels if name not in by_label and name not in defined]
        warnings.extend(f"undefined label: {name}" for name in unknown)
        if labels and all(name in by_label for name in labels):
            if (
                match.group(1) == "ref"
                and len(labels) == 1
                and _PREFIXED.search(masked[max(0, match.start() - 12) : match.start()])
            ):
                return by_label[labels[0]].display or str(by_label[labels[0]].number)
            return ", ".join(by_label[name].tag for name in labels)
        return match.group(0)

    return _REF.sub(replace, tex), sorted(set(warnings))


def remove_floats(tex: str, floats: list[Float], *, keep_captions: bool = True) -> str:
    """図表環境（画像・表）を本文から取り除き、その位置に caption を独立した段落で残す。

    caption は ``Fig. N <caption>``／``Table N <caption>`` の形で、LaTeX のまま渡す（数式などは
    Pandoc が変換する）。``keep_captions=False`` なら環境を丸ごと除く。前後の空行は詰める。
    """
    out = tex
    for item in sorted(floats, key=lambda f: f.start, reverse=True):
        start = item.start
        end = item.end
        if out[end : end + 1] == "\n":
            end += 1
        paragraph = ""
        if keep_captions:
            text = f"{item.tag} {item.caption_tex}".strip()
            paragraph = f"\n\n{text}\n\n"
        out = out[:start] + paragraph + out[end:]
    return re.sub(r"\n{3,}", "\n\n", out)


@dataclass
class Prepared:
    """:func:`prepare` の結果。"""

    tex: str
    floats: list[Float]
    graphicspath: list[str]
    warnings: list[str]


def prepare(tex: str) -> Prepared:
    """展開済み TeX から図表を取り出し、本文側を Pandoc に渡せる形にする。"""
    floats = find_floats(tex)
    numbering_warnings = number_floats(floats, tex)
    body, warnings = replace_references(remove_floats(tex, floats), floats)
    return Prepared(
        tex=body,
        floats=floats,
        graphicspath=parse_graphicspath(mask_comments(tex)),
        warnings=numbering_warnings + warnings,
    )


def resolve_image(raw: str, search_dirs: list[Path], graphicspath: list[str]) -> Path | None:
    """``\\includegraphics`` の指定から PNG を探す。見つからなければ ``None``。

    拡張子が無ければ ``.png`` を補い、PNG 以外（pdf・svg 等）は同名の PNG を探す。
    """
    suffix = Path(raw).suffix.lower()
    if suffix == ".png":
        names = [raw]
    elif suffix in _OTHER_IMAGE_SUFFIXES:
        names = [str(Path(raw).with_suffix(".png"))]
    else:
        names = [raw + ".png"]
    directories: list[Path] = []
    for base in search_dirs:
        directories.append(base)
        directories.extend(Path(p) if Path(p).is_absolute() else base / p for p in graphicspath)
    for directory in directories:
        for name in names:
            candidate = directory / name
            if candidate.is_file():
                return candidate.resolve()
    return None
