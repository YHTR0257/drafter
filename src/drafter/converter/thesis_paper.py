"""thesis-paper モード: 原稿から図表を取り出し、本文から除いて参照番号を置き換える。

``compile:docx format=thesis-paper`` は、本文 DOCX と図表 PPTX を1回で出す。このモジュールは
Pandoc に渡す前の TeX（``\\input{}`` 展開済み）に対して、次の処理を行う。

1. ``figure``/``table`` 環境（``*`` 付きを含む）を出現順に取り出し、図と表を別々に採番する。
   番号は原稿の ``\\counterwithin``・``\\renewcommand{\\thefigure}`` に従い、PDF の番号と一致させる。
2. ``\\ref``・``\\autoref``・``\\cref``・``\\Cref`` を ``Fig. N``／``Table N`` に置き換える。
   節・項と数式のラベルへの参照（``\\eqref`` を含む）は、PDF と同じ番号に置き換える。
   番号付きの ``equation`` には、その番号を式の末尾に書き込む（Pandoc は ``\\tag`` を捨てるため）。
3. 環境（画像・表）を本文から取り除き、その位置に caption を段落として残す。

``%`` 以降のコメント、verbatim 系の環境、``\\newcommand`` の本体は解析から除く（位置は変えない）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

Kind = Literal["figure", "table"]

_PREFIX: dict[Kind, str] = {"figure": "Fig.", "table": "Table"}

_ENV = re.compile(r"\\begin\{(figure|table)(\*?)\}")
_CAPTION = re.compile(r"\\caption(\*?)\s*(?:\[[^\]]*\])?\s*\{")
_LABEL = re.compile(r"\\label\{([^{}]*)\}")
_INCLUDE = re.compile(r"\\includegraphics\*?\s*(?:\[[^\]]*\])?\s*\{([^{}]*)\}")
_GRAPHICSPATH = re.compile(r"\\graphicspath\s*\{")
_OTHER_IMAGE_SUFFIXES = {".pdf", ".svg", ".jpg", ".jpeg", ".eps", ".gif", ".tif", ".tiff"}
# 直前の語。「図」「表」は語の一部（例: ふぐ表）では接頭辞とみなさない。
# 直前が空白・句読点・括弧・文頭・`~`、または助詞（と・や・の・は 等）のときだけ接頭辞とする。
_PREFIXED = re.compile(
    r"(?:(?<![A-Za-z])(?:Figs?\.?|Figure|Tables?|Tab\.?)"
    r"|(?:(?<=[\s、。，．,.;:!?()（）「」『』\[\]~とやのはがをにでもへ])|^)(?:図|表))\s*~?\s*$"
)
_REF = re.compile(r"\\(ref|eqref|autoref|cref|Cref)\s*\{([^{}]*)\}")
_TABULAR = re.compile(r"\\begin\{(tabular\*?|tabularx|longtable)\}")
_NESTED_ENV = re.compile(r"\\begin\{(subfigure|subtable|minipage)\}")
_NESTED_MACRO = re.compile(r"\\(?:subfloat|subcaptionbox)\b")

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
# 平文にするとき、意味を持たないので黙って落とすコマンド。
_SILENT = {
    "left", "right", "big", "Big", "bigl", "bigr", "Bigl", "Bigr", "displaystyle", "quad",
    "qquad", "centering", "small", "footnotesize", "scriptsize", "normalsize", "noindent", "par",
    "protect", "relax", "ensuremath", "mbox", "hbox", "hfill", "bigskip", "medskip", "smallskip",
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
_VERBATIM_ENVS = ("verbatim", "Verbatim", "lstlisting", "minted", "comment", "alltt")
_VERB = re.compile(r"\\verb\*?(?P<d>[^A-Za-z\s*])(?P<b>.*?)(?P=d)")
_DEFINE = re.compile(
    r"\\(?:newcommand|renewcommand|providecommand|DeclareRobustCommand)\*?\s*"
    r"(?:\{\\[A-Za-z@]+\}|\\[A-Za-z@]+)\s*(?:\[\d\]\s*){0,2}(?:\[[^\]]*\]\s*)?\{"
)
_DEFINE_ENV = re.compile(
    r"\\(?:newenvironment|renewenvironment)\*?\s*\{[^{}]*\}\s*(?:\[\d\]\s*)?(?:\[[^\]]*\]\s*)?\{"
)
_DEF = re.compile(r"\\def\\[A-Za-z@]+[^{]*\{")


class OutsideAllowedDirectories(Exception):
    """画像の指定が、許可されたディレクトリの外を指している。"""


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
    numbered: bool = True  # \\caption がない・\\caption* の図表は LaTeX が番号を進めない

    @property
    def tag(self) -> str:
        """``Fig. 1``・``Table 2``・``Fig. 3.2.1-4`` のような表示名（PDF に出る番号と同じ）。

        番号が付かない図表（キャプションなし・``\\caption*``）では空文字。
        """
        if not self.numbered:
            return ""
        return f"{_PREFIX[self.kind]} {self.display or self.number}"

    @property
    def name(self) -> str:
        """メッセージ用の名前。番号が付かない図表は原稿内の位置で示す。"""
        return self.tag or f"{_PREFIX[self.kind]} (unnumbered, offset {self.start})"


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


def mask_code(masked: str) -> str:
    """verbatim 系の環境・``\\verb``・``\\newcommand`` 等の本体を空白にする（位置を保つ）。

    これらの中の ``\\begin{figure}`` や ``\\section`` は、図表・見出しとして扱わない。
    ``masked`` はコメントを :func:`mask_comments` で除いたもの。
    """
    out = list(masked)

    def blank(start: int, end: int) -> None:
        for index in range(start, min(end, len(out))):
            if out[index] != "\n":
                out[index] = " "

    for name in _VERBATIM_ENVS:
        for match in re.finditer(rf"\\begin\{{{name}\*?\}}", masked):
            closing = masked.find(f"\\end{{{name}", match.end())
            blank(match.start(), len(masked) if closing == -1 else closing + len(name) + 6)
    for match in _VERB.finditer(masked):
        blank(match.start(), match.end())
    for pattern, groups in ((_DEFINE, 1), (_DEFINE_ENV, 2), (_DEF, 1)):
        for match in pattern.finditer(masked):
            position = match.end() - 1
            for _ in range(groups):
                group = read_group(masked, _skip_spaces(masked, position))
                if group is None:
                    break
                blank(match.start(), group[1])
                position = group[1]
    return "".join(out)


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


def plain_text(latex: str, unknown: set[str] | None = None) -> str:
    """LaTeX の断片を、可能な範囲で平文にする（キャプションとセル用）。

    ``unknown`` を渡すと、対応していないコマンド名を集める（コマンドは落とし、中身は残す）。
    """
    text = _LABEL.sub("", latex)
    text = re.sub(
        r"\\(?:cite\w*|ref|autoref|cref|Cref|footnote|hspace\*?|vspace\*?)"
        r"\s*(?:\[[^\]]*\])?\{[^{}]*\}",
        "",
        text,
    )
    text = text.replace("\\\\", " ")  # 改行。後続のコマンド除去で次の語が消えないよう先に置換する
    for _ in range(3):
        for name in _UNWRAP:
            text = re.sub(rf"\\{name}\s*\{{([^{{}}]*)\}}", r"\1", text)
        text = re.sub(r"\\frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}", _fraction, text)
        text = re.sub(r"\\sqrt\s*\{([^{}]*)\}", _root, text)
    text = re.sub(r"\\textsuperscript\s*\{([^{}]*)\}", lambda m: "^" + m.group(1), text)
    text = re.sub(r"\^\s*\{?\s*\\circ\s*\}?", "°", text)
    text = re.sub(r"\^\s*\{([^{}]*)\}", lambda m: _script(m.group(1), _SUP, "^"), text)
    text = re.sub(r"\^\s*([0-9+\-])", lambda m: m.group(1).translate(_SUP), text)
    text = re.sub(r"_\s*\{([^{}]*)\}", lambda m: _script(m.group(1), _SUB, "_"), text)
    text = re.sub(r"_\s*([0-9])", lambda m: m.group(1).translate(_SUB), text)
    text = re.sub(r"\\[,;!: ]", " ", text)

    def command(match: re.Match[str]) -> str:
        name = match.group(1)
        if name in _GREEK:
            return _GREEK[name]
        if name not in _SILENT and unknown is not None:
            unknown.add(name)
        return ""

    text = re.sub(r"\\([A-Za-z]+)\s*", command, text)
    text = re.sub(r"\\([%&_#$])", r"\1", text)
    text = text.replace("~", " ").replace("$", "")
    text = re.sub(r"[{}]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def _fraction(match: re.Match[str]) -> str:
    parts = [match.group(1).strip(), match.group(2).strip()]
    wrapped = [f"({p})" if re.search(r"[\s+\-]", p) else p for p in parts]
    return f"{wrapped[0]}/{wrapped[1]}"


def _root(match: re.Match[str]) -> str:
    inner = match.group(1).strip()
    return "√" + (f"({inner})" if re.search(r"[\s+\-]", inner) else inner)


def _script(value: str, table: dict[int, int], marker: str) -> str:
    stripped = value.strip()
    if stripped and all(ch in "0123456789+-" for ch in stripped):
        return stripped.translate(table)
    return marker + stripped


@dataclass
class _Caption:
    plain: str
    raw: str
    starred: bool
    unknown: set[str]


def _extract_captions(content: str) -> list[_Caption]:
    """``\\caption`` を出現順にすべて返す（平文、LaTeX のまま、``*`` の有無、未対応コマンド）。"""
    captions: list[_Caption] = []
    for match in _CAPTION.finditer(content):
        group = read_group(content, match.end() - 1)
        if group is None:
            continue
        unknown: set[str] = set()
        raw = re.sub(r"\s*\n\s*\n\s*", " ", _LABEL.sub("", group[0])).strip()
        captions.append(_Caption(plain_text(group[0], unknown), raw, bool(match.group(1)), unknown))
    return captions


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
    unknown: set[str] = set()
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
                cells.append(plain_text(inner[0] if inner else "", unknown))
                cells.extend([""] * (span - 1))
                warnings.append("\\multicolumn was merged")
            else:
                if "\\multirow" in stripped:
                    warnings.append("\\multirow was flattened to its text")
                    stripped = re.sub(r"\\multirow\s*\{[^{}]*\}\s*\{[^{}]*\}\s*", "", stripped)
                cells.append(plain_text(stripped, unknown))
        rows.append(cells)
    width = max((len(row) for row in rows), default=0)
    for row in rows:
        row.extend([""] * (width - len(row)))
    warnings.extend(f"unknown LaTeX command \\{c} in cell was dropped" for c in sorted(unknown))
    return rows, merges, sorted(set(warnings))


def _skip_spaces(text: str, position: int) -> int:
    while position < len(text) and text[position].isspace():
        position += 1
    return position


def find_floats(tex: str) -> list[Float]:
    """``figure``/``table`` 環境を出現順に取り出す（番号は :func:`number_floats` で付ける）。"""
    masked = mask_code(mask_comments(tex))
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
        item = Float(
            kind=kind,
            number=0,
            label=label.group(1).strip() if label else None,
            caption="",
            start=match.start(),
            end=end,
        )
        _fill_caption(item, content)
        _fill_content(item, content)
        floats.append(item)
        position = end
    return floats


def _nested_caption(content: str) -> bool:
    """``subfigure``・``minipage`` 等の中の caption、または caption が2つ以上あるか。"""
    positions = [m.start() for m in _CAPTION.finditer(content)]
    if len(positions) > 1 or _NESTED_MACRO.search(content):
        return True
    for env in _NESTED_ENV.finditer(content):
        closing = content.find(f"\\end{{{env.group(1)}}}", env.end())
        span_end = len(content) if closing == -1 else closing
        if any(env.end() <= pos < span_end for pos in positions):
            return True
    return False


def _fill_caption(item: Float, content: str) -> None:
    if _nested_caption(content):
        item.problems.append(
            "nested caption (subfigure) is not supported; combine them into one PNG"
        )
    captions = _extract_captions(content)
    if not captions:
        item.numbered = False
        item.problems.append("warning: no \\caption (not numbered, as in LaTeX)")
        return
    first = captions[0]
    item.caption = first.plain
    item.caption_tex = first.raw
    if first.starred:
        item.numbered = False
        item.problems.append("warning: \\caption* is not numbered, as in LaTeX")
    item.problems.extend(
        f"warning: unknown LaTeX command \\{c} in caption was dropped"
        for c in sorted(first.unknown)
    )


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
    tabulars = len(_TABULAR.findall(content))
    if tabulars > 1:
        item.problems.append(f"has {tabulars} tabular environments; only one is supported")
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


@dataclass
class NumberingRule:
    """図または表の番号の付け方（LaTeX のカウンター定義から読み取る）。"""

    within: str | None = None  # ``\\counterwithin{figure}{section}`` のリセット階層
    star: bool = False  # ``\\counterwithin*``: リセットだけで番号の書式は変えない
    tokens: list[tuple[str, str]] | None = None  # ``\\thefigure`` の再定義。(種別, 値)


def parse_numbering_rule(masked: str, kind: Kind) -> tuple[NumberingRule, list[str]]:
    """プリアンブルの ``\\counterwithin``・``\\renewcommand{\\thefigure}`` を読む。"""
    rule = NumberingRule()
    warnings: list[str] = []
    within = re.search(
        rf"\\(?:counterwithin|numberwithin)(\*?)\s*\{{{kind}\}}\s*"
        r"\{(chapter|section|subsection)\}",
        masked,
    )
    if within:
        rule.within = within.group(2)
        rule.star = bool(within.group(1))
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
                r"\\arabic\s*\{(chapter|section|subsection|figure|table|equation)\}", body[index:]
            )
            level = re.match(
                r"\\the(chapter|section|subsection|subsubsection)(?![A-Za-z])", body[index:]
            )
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
    if rule.within and not rule.star:
        return f"{_the_level(rule.within, counters, has_chapters)}.{value}"
    if has_chapters:  # book/report 系の既定: \thechapter.\arabic{figure}
        return f"{counters['chapter']}.{value}"
    return str(value)


def _global_warnings(masked: str, code: str) -> list[str]:
    """LaTeX の番号とずれうる記述に警告を出す。"""
    warnings: list[str] = []
    if re.search(r"\\counterwithin\*", masked):
        warnings.append(
            "\\counterwithin* resets the counter without changing the number format; "
            "numbers may differ from the PDF"
        )
    found = {
        f"\\{m.group(1)}{{{m.group(2)}}}"
        for m in re.finditer(r"\\(setcounter|addtocounter)\s*\{(figure|table)\}", code)
    }
    warnings.extend(f"{f} is not followed; numbers may differ from the PDF" for f in sorted(found))
    if re.search(r"\\captionof\s*\{", code):
        warnings.append(
            "\\captionof is not numbered here; numbers after it may differ from the PDF"
        )
    for match in re.finditer(r"\\begin\{longtable\*?\}", code):
        closing = code.find("\\end{longtable", match.end())
        if _CAPTION.search(code[match.end() : closing if closing != -1 else len(code)]):
            warnings.append(
                "\\caption in longtable is not numbered here; "
                "numbers after it may differ from the PDF"
            )
            break
    return warnings


def number_floats(floats: list[Float], tex: str = "") -> list[str]:
    """図と表を別々に採番し、PDF に出る番号と同じ表示名を付ける。警告を返す。

    原稿の ``\\counterwithin``・``\\renewcommand{\\thefigure}`` に従って、章・節・項の
    カウンターを追う。``\\chapter`` がある文書は、LaTeX の既定どおり章ごとにリセットして
    ``<章>.<n>`` にする。定義が無ければ 1 からの通し番号。解釈できない定義は警告して通し番号に
    戻す。キャプションがない図表と ``\\caption*`` は、LaTeX がカウンターを進めないので数えない。
    ``\\appendix`` 以降の図表は対応していないので、その図表に問題を付ける。
    """
    masked = mask_comments(tex)
    code = mask_code(masked)
    warnings = _global_warnings(masked, code)
    rules: dict[Kind, NumberingRule] = {}
    for kind in ("figure", "table"):
        rules[kind], found = parse_numbering_rule(masked, kind)
        warnings.extend(found)
    appendix = re.search(r"\\appendix(?![A-Za-z])", code)
    headings = _heading_positions(code)
    has_chapters = any(level == "chapter" for _, level in headings)
    counters = {level: 0 for level in _LEVELS}
    seen: dict[Kind, tuple[int, ...] | None] = {"figure": None, "table": None}
    values: dict[Kind, int] = {"figure": 0, "table": 0}
    cursor = 0
    for item in sorted(floats, key=lambda f: f.start):
        if not item.numbered:
            continue
        while cursor < len(headings) and headings[cursor][0] < item.start:
            level = headings[cursor][1]
            counters[level] += 1
            for lower in _LEVELS[_LEVELS.index(level) + 1 :]:
                counters[lower] = 0
            cursor += 1
        rule = rules[item.kind]
        within = rule.within or ("chapter" if has_chapters else None)
        key = None
        if within:
            depth = _LEVELS.index(within) + 1
            key = tuple(counters[level] for level in _LEVELS[:depth])
        if key != seen[item.kind]:
            values[item.kind] = 0
            seen[item.kind] = key
        values[item.kind] += 1
        item.number = values[item.kind]
        item.display = _render(rule, counters, item.number, item.kind, has_chapters)
        if appendix is not None and item.start > appendix.start():
            item.problems.append("floats after \\appendix are not supported")
    return warnings


_XREF_HEADING = re.compile(
    r"\\(chapter|section|subsection|subsubsection|paragraph|subparagraph)(\*?)(?![A-Za-z])"
    r"\s*(?:\[[^\]]*\])?\s*\{"
)
_XREF_LEVELS = ("chapter", "section", "subsection", "subsubsection", "paragraph", "subparagraph")
_EQUATION_ENV = re.compile(r"\\begin\{equation\}")
_NO_NUMBER = re.compile(r"\\(?:nonumber|notag|tag)(?![A-Za-z])")


@dataclass
class CrossReferences:
    """節・項と数式のラベルに付く番号（PDF の ``\\ref`` と同じ文字列）。"""

    numbers: dict[str, str] = field(default_factory=dict)
    equations: list[tuple[int, str]] = field(default_factory=list)  # (\\end{equation} の位置, 番号)
    word_mismatch: set[str] = field(default_factory=set)  # Word の見出し番号と書式が違うラベル
    warnings: list[str] = field(default_factory=list)


def _secnumdepth(masked: str) -> int:
    """番号を付ける見出しの深さ（chapter=0）。``\\setcounter{secnumdepth}`` が優先。"""
    found = re.search(r"\\setcounter\s*\{secnumdepth\}\s*\{(-?\d+)\}", masked)
    if found:
        return int(found.group(1))
    # jlreq は subsubsection まで、標準の book/report は subsection まで番号を付ける。
    return 3 if re.search(r"\\documentclass\s*(?:\[[^\]]*\])?\s*\{jlreq\}", masked) else 2


def _alph(value: int) -> str:
    return chr(ord("A") + value - 1) if 1 <= value <= 26 else str(value)


def number_cross_references(tex: str) -> CrossReferences:
    """見出しと ``equation`` を PDF と同じ規則で数え、ラベルの番号を求める。

    ``\\label`` は LaTeX と同じく、直前に番号が進んだもの（番号付きの見出し、または囲んでいる
    ``equation``）の番号を受け取る。番号の付かない見出し（``*`` 付き、``secnumdepth`` より深い
    ``\\paragraph`` 等）は番号を進めない。数式番号は ``\\counterwithin(*){equation}{...}`` の
    リセット階層と ``\\renewcommand{\\theequation}`` に従う。``\\appendix`` 以降の章は A, B, ...。
    """
    masked = mask_comments(tex)
    code = mask_code(masked)
    refs = CrossReferences()
    depth_limit = _secnumdepth(masked)
    has_chapters = re.search(r"\\chapter(?![A-Za-z])", code) is not None
    resets = set()
    formatted_within: str | None = None
    pattern = r"\\(?:counterwithin|numberwithin)(\*?)\s*\{equation\}\s*\{(\w+)\}"
    for m in re.finditer(pattern, masked):
        resets.add(m.group(2))
        if not m.group(1):
            formatted_within = m.group(2)
    if has_chapters:  # book/report 系は既定で章ごとに数式番号をリセットする
        if not resets:
            formatted_within = "chapter"
        resets.add("chapter")
    tokens: list[tuple[str, str]] | None = None
    renew = re.search(r"\\renewcommand\*?\s*\{?\\theequation\}?\s*\{", masked)
    if renew:
        group = read_group(masked, renew.end() - 1)
        tokens = _tokenize_counter(group[0]) if group else None
        if tokens is None:
            refs.warnings.append(
                "\\theequation could not be interpreted; using the default equation numbering"
            )
    appendix_match = re.search(r"\\appendix(?![A-Za-z])", code)
    appendix_at = appendix_match.start() if appendix_match else len(code) + 1

    counters = dict.fromkeys(_XREF_LEVELS, 0)
    in_appendix = False

    def the(level: str) -> str:
        top = 0 if has_chapters else 1
        parts = []
        for index, name in enumerate(_XREF_LEVELS[top : _XREF_LEVELS.index(level) + 1]):
            value = counters[name]
            letter = index == 0 and name == "chapter" and in_appendix
            parts.append(_alph(value) if letter else str(value))
        return ".".join(parts)

    def equation_number(value: int) -> str:
        if tokens is not None:
            out = []
            for kind, argument in tokens:
                if kind == "lit":
                    out.append(argument)
                elif kind == "the":
                    out.append(the(argument))
                else:
                    out.append(str(value if argument == "equation" else counters.get(argument, 0)))
            return "".join(out)
        if formatted_within:
            return f"{the(formatted_within)}.{value}"
        return str(value)

    events: list[tuple[int, str, re.Match[str]]] = []
    events += [(m.start(), "heading", m) for m in _XREF_HEADING.finditer(code)]
    events += [(m.start(), "equation", m) for m in _EQUATION_ENV.finditer(code)]
    events += [(m.start(), "label", m) for m in _LABEL.finditer(code)]
    events.sort(key=lambda event: event[0])

    equation_value = 0
    current = ""
    current_mismatch = False
    equation_span: tuple[int, int, str] | None = None
    for position, kind, match in events:
        if not in_appendix and position > appendix_at:
            in_appendix = True
            counters["chapter"] = 0
        if kind == "heading":
            level, star = match.group(1), match.group(2)
            depth = _XREF_LEVELS.index(level)
            if star or depth > depth_limit:
                continue
            counters[level] += 1
            for lower in _XREF_LEVELS[depth + 1 :]:
                counters[lower] = 0
            if level in resets:
                equation_value = 0
            current = the(level)
            # Word テンプレートは章を「第N章」、項の下を a) で採番し、付録も続き番号にする。
            current_mismatch = in_appendix or depth >= 3
        elif kind == "equation":
            end = code.find("\\end{equation}", match.end())
            if end == -1:
                refs.warnings.append("unclosed \\begin{equation}; equation numbers may be wrong")
                break
            if _NO_NUMBER.search(code[match.end() : end]):
                continue
            equation_value += 1
            number = equation_number(equation_value)
            refs.equations.append((end, number))
            equation_span = (match.start(), end, number)
        else:
            name = match.group(1).strip()
            if equation_span and equation_span[0] < position < equation_span[1]:
                refs.numbers[name] = equation_span[2]
            elif current:
                refs.numbers[name] = current
                if current_mismatch:
                    refs.word_mismatch.add(name)
    return refs


def insert_equation_numbers(tex: str, refs: CrossReferences) -> str:
    """番号付きの ``equation`` の末尾に ``\\qquad\\text{(番号)}`` を書き込む。"""
    out = tex
    for end, number in sorted(refs.equations, reverse=True):
        out = f"{out[:end]}\\qquad\\text{{({number})}}{out[end:]}"
    return out


def replace_references(
    tex: str, floats: list[Float], refs: CrossReferences | None = None
) -> tuple[str, list[str]]:
    """``\\ref`` 系を ``Fig. N``／``Table N`` に置き換える。(置換後の TeX, 警告) を返す。

    ``refs`` を渡すと、節・項と数式のラベルも PDF と同じ番号にする（``\\eqref`` は ``(N)``）。
    渡さなければ図表以外のラベルは触らない。どの ``\\label`` にも無いラベルは警告する。
    ``\\cref{fig:a, sec:x}`` のように図表と他のラベルが混ざる場合は、ラベルごとに処理し、
    図表以外は ``\\ref{sec:x}`` のまま残す。``図~\\ref{}`` のように直前に「図」「表」「Fig.」
    「Table」がある ``\\ref`` は、接頭辞が二重にならないよう番号だけにする。
    """
    by_label = {item.label: item for item in floats if item.label and item.numbered}
    masked = mask_comments(tex)
    defined = {m.group(1).strip() for m in _LABEL.finditer(masked)}
    warnings: list[str] = []

    def replace(match: re.Match[str]) -> str:
        if masked[match.start() : match.end()] != match.group(0):
            return match.group(0)  # コメント内
        labels = [part.strip() for part in match.group(2).split(",") if part.strip()]
        warnings.extend(
            f"undefined label: {name}"
            for name in labels
            if name not in by_label and name not in defined
        )
        numbers = refs.numbers if refs else {}
        for name in labels:
            if refs and name in refs.word_mismatch and name not in by_label:
                mismatched.add(name)
        if not any(name in by_label for name in labels):
            if not numbers or not all(name in numbers for name in labels):
                return match.group(0)
            values = [numbers[name] for name in labels]
            if match.group(1) == "eqref":
                return ", ".join(f"({value})" for value in values)
            return ", ".join(values)
        if match.group(1) == "ref" and len(labels) == 1:
            start = max(0, match.start() - 12)
            # 切り出しの先頭が文頭と区別できるよう、途中から切ったときは目印を付ける。
            before = ("\0" if start else "") + masked[start : match.start()]
            if _PREFIXED.search(before):
                item = by_label[labels[0]]
                return item.display or str(item.number)
        return ", ".join(
            by_label[name].tag
            if name in by_label
            else (refs.numbers[name] if refs and name in refs.numbers else f"\\ref{{{name}}}")
            for name in labels
        )

    mismatched: set[str] = set()
    out = _REF.sub(replace, tex)
    warnings.extend(
        f"{name}: the reference uses the PDF number, but the Word template numbers this "
        "heading differently (chapter title, appendix or below subsection)"
        for name in mismatched
    )
    return out, sorted(set(warnings))


def remove_floats(tex: str, floats: list[Float], *, keep_captions: bool = True) -> str:
    """図表環境（画像・表）を本文から取り除き、その位置に caption を独立した段落で残す。

    caption は ``Fig. N <caption>``／``Table N <caption>`` の形で、LaTeX のまま渡す（数式などは
    Pandoc が変換する）。番号が付かない図表は caption だけ（``\\caption*``）、または何も残さない。
    ``keep_captions=False`` なら環境を丸ごと除く。前後の空行は詰める。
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
            if text:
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
    refs = number_cross_references(tex)
    tex = insert_equation_numbers(tex, refs)
    floats = find_floats(tex)
    numbering_warnings = refs.warnings + number_floats(floats, tex)
    body, warnings = replace_references(remove_floats(tex, floats), floats, refs)
    return Prepared(
        tex=body,
        floats=floats,
        graphicspath=parse_graphicspath(mask_comments(tex)),
        warnings=numbering_warnings + warnings,
    )


def resolve_image(raw: str, search_dirs: list[Path], graphicspath: list[str]) -> Path | None:
    """``\\includegraphics`` の指定から PNG を探す。見つからなければ ``None``。

    拡張子が無ければ ``.png`` を補い、PNG 以外（pdf・svg 等）は同名の PNG を探す。
    見つかった実体（シンボリックリンクを解決した後）が、探索先（``search_dirs`` と、
    ``\\graphicspath`` の各ディレクトリ）の配下にないときは
    :class:`OutsideAllowedDirectories` を送出する。絶対パスの指定は常に拒否する。
    """
    if Path(raw).is_absolute() or re.match(r"^[A-Za-z]:[\\/]", raw):
        raise OutsideAllowedDirectories(raw)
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
    allowed = [d.resolve() for d in directories]
    outside = False
    for directory in directories:
        for name in names:
            candidate = directory / name
            if not candidate.is_file():
                continue
            real = candidate.resolve()
            if any(real.is_relative_to(root) for root in allowed):
                return real
            outside = True
    if outside:
        raise OutsideAllowedDirectories(raw)
    return None
