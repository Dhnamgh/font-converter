import io
import re
import html
import unicodedata
import streamlit as st
import streamlit.components.v1 as components
from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from pypdf import PdfReader
from bs4 import BeautifulSoup, NavigableString
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
# Hỗ trợ chuyển LaTeX -> Word Equation (OMML)
try:
    import latex2mathml.converter
    from lxml import etree
    HAS_OMML = True
except ImportError:
    HAS_OMML = False

st.set_page_config(page_title="Trình Đổi Font Tiếng Việt", layout="centered")

st.markdown("## 🔤 Trình Đổi Font & Định Dạng Văn Bản")

# ==========================================================
# HÀM HỖ TRỢ CHO TAB 1 (GIỮ NGUYÊN)
# ==========================================================
EMOJI_GROUPS = {
    "Giáo dục & Y tế": ["🎓", "📖", "📝", "🏫", "📚", "🖊️", "🎒", "👨‍🏫", "👩‍🏫", "🩺", "🏥", "💉", "💊", "🧬", "🚑", "🧪", "🌡️", "🧠", "🩹"],
    "Dữ liệu & Du lịch": ["📈", "📉", "📊", "📋", "📂", "💻", "🔢", "🖥️", "🔍", "💡", "✈️", "🚗", "🏨", "🏖️", "🗺️", "⛰️", "🏟️", "🗼", "📸", "🌍", "🚢", "🚲"],
    "Hành chính": ["📑", "🏛️", "⚖️", "📨", "📞", "🏢", "✉️", "📜", "🗃️", "🔐", "📢", "🖋️", "🗂️", "📅", "💼", "🔑", "📁", "🗳️", "✒️", "🗞️"],
    "Fanpage": ["❤️", "🔥", "✅", "🚀", "📍", "📞", "💎", "⚡", "✨", "🌟", "🚩", "📌", "🎁", "🛒", "📩", "💯", "🆗", "📣", "💥", "🌈", "🎀", "🎊"]
}


def transform_text(text, style):
    if not text or style == "Chữ thường":
        return text
    if style == "In đậm":
        return f"<b>{text}</b>"
    elif style == "In nghiêng":
        return f"<i>{text}</i>"
    elif style == "Gạch chân":
        return f"<u>{text}</u>"
    return text


def full_unicode_transform(text, style):
    if not text or style == "Chữ thường":
        return text
    latin = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    bold = "𝐀𝐁𝐂𝐃𝐄𝐅𝐆𝐇𝐈𝐉𝐊𝐋𝐌𝐍𝐎𝐏𝐐𝐑𝐒𝐓𝐔𝐕𝐖𝐗𝐘𝐙𝐚𝐛𝐜𝐝𝐞𝐟𝐠𝐡𝐢𝐣𝐤𝐥𝐦𝐧𝐨𝐩𝐪𝐫𝐬𝐭𝐮𝐯𝐰𝐱𝐲𝐳𝟎𝟏𝟐𝟑𝟒𝟓𝟔𝟕𝟖𝟗"
    italic = "𝘈𝘉𝘊𝘋𝘌𝘍𝘎𝘏𝘐𝘑𝘒𝘓𝘔𝘕𝘖𝘗𝘘𝘙𝘚𝘛𝘜𝘝𝘞𝘟𝘠𝘡𝘢𝘣𝘤𝘥𝘦𝘧𝘨𝘩𝘪𝘫𝘬𝘭𝘮𝘯𝘰𝘱𝘲𝘳𝘴𝘵𝘶𝘷𝘸𝑥𝘺𝘻0123456789"

    if style == "In đậm":
        mapping = bold
    elif style == "In nghiêng":
        mapping = italic
    elif style == "Gạch chân":
        return "".join([c + "\u0332" for c in text])
    else:
        return text

    table = str.maketrans(latin, mapping)
    normalized_text = unicodedata.normalize("NFD", text)
    transformed_text = "".join(char.translate(table) for char in normalized_text)
    return unicodedata.normalize("NFC", transformed_text)


# ==========================================================
# HÀM CHUYỂN ĐỔI LATEX <-> UNICODE & WORD EQUATION (OMML)
# ==========================================================
LATEX_SYMBOL_MAP = {
    r"\alpha": "α", r"\beta": "β", r"\gamma": "γ", r"\delta": "δ",
    r"\epsilon": "ε", r"\varepsilon": "ε", r"\zeta": "ζ", r"\eta": "η",
    r"\theta": "θ", r"\lambda": "λ", r"\mu": "μ", r"\nu": "ν",
    r"\xi": "ξ", r"\pi": "π", r"\rho": "ρ", r"\sigma": "σ",
    r"\tau": "τ", r"\phi": "φ", r"\chi": "χ", r"\psi": "ψ", r"\omega": "ω",
    r"\Gamma": "Γ", r"\Delta": "Δ", r"\Theta": "Θ", r"\Lambda": "Λ",
    r"\Sigma": "Σ", r"\Phi": "Φ", r"\Omega": "Ω",
    r"\le": "≤", r"\leq": "≤", r"\ge": "≥", r"\geq": "≥",
    r"\ne": "≠", r"\neq": "≠", r"\approx": "≈", r"\equiv": "≡",
    r"\pm": "±", r"\mp": "∓", r"\times": "×", r"\cdot": "·", r"\div": "÷",
    r"\infty": "∞", r"\sum": "∑", r"\prod": "∏", r"\int": "∫",
    r"\partial": "∂", r"\forall": "∀", r"\exists": "∃", r"\in": "∈",
    r"\notin": "∉", r"\subset": "⊂", r"\subseteq": "⊆", r"\cup": "∪",
    r"\cap": "∩", r"\rightarrow": "→", r"\to": "→", r"\leftarrow": "←",
    r"\Rightarrow": "⇒", r"\Leftrightarrow": "⇔", r"\degree": "°",
    r"\dots": "…", r"\cdots": "⋯", r"\quad": " ", r"\,": " ",
}

SUP_MAP = str.maketrans("0123456789+-=()n", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿ")
SUB_MAP = str.maketrans("0123456789+-=()aehijklmnoprstuvx", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ")


def _latex_inner_to_unicode(expr):
    s = expr.strip()
    while re.search(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", s):
        s = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"(\1/\2)", s)
    s = re.sub(r"\\sqrt\{([^{}]+)\}", r"√(\1)", s)
    s = re.sub(r"\\bar\{([^{}]+)\}", lambda m: m.group(1) + "\u0304", s)
    s = re.sub(r"\\hat\{([^{}]+)\}", lambda m: m.group(1) + "\u0302", s)
    s = re.sub(r"\\(?:text|mathrm|mathbf)\{([^{}]+)\}", r"\1", s)
    for k in sorted(LATEX_SYMBOL_MAP.keys(), key=len, reverse=True):
        s = s.replace(k, LATEX_SYMBOL_MAP[k])
    s = re.sub(r"\^\{([^{}]+)\}", lambda m: m.group(1).translate(SUP_MAP), s)
    s = re.sub(r"\^([0-9n])", lambda m: m.group(1).translate(SUP_MAP), s)
    s = re.sub(r"_\{([^{}]+)\}", lambda m: m.group(1).translate(SUB_MAP), s)
    s = re.sub(r"_([0-9aehijklmnoprstuvx])", lambda m: m.group(1).translate(SUB_MAP), s)
    s = s.replace("{", "").replace("}", "")
    return s


LATEX_PATTERN = re.compile(r"\$\$(.+?)\$\$|\\\[(.+?)\\\]|\\\((.+?)\\\)|\$(.+?)\$", re.DOTALL)


def convert_text_latex_to_unicode(text):
    def repl(m):
        inner = next(g for g in m.groups() if g is not None)
        return _latex_inner_to_unicode(inner)

    return LATEX_PATTERN.sub(repl, text)


MML2OMML_XSL = r"""
<xsl:stylesheet version="1.0"
    xmlns:xsl="http://www.w3.org/1999/XSL/Transform"
    xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"
    xmlns:mml="http://www.w3.org/1998/Math/MathML">
  <xsl:output method="xml" indent="no"/>
  <xsl:template match="mml:math | math">
    <m:oMath><xsl:apply-templates/></m:oMath>
  </xsl:template>
  <xsl:template match="mml:mrow | mrow"><xsl:apply-templates/></xsl:template>
  <xsl:template match="mml:mi | mi | mml:mn | mn | mml:mo | mo | mml:mtext | mtext">
    <m:r><m:t><xsl:value-of select="."/></m:t></m:r>
  </xsl:template>
  <xsl:template match="mml:mfrac | mfrac">
    <m:f>
      <m:num><xsl:apply-templates select="*[1]"/></m:num>
      <m:den><xsl:apply-templates select="*[2]"/></m:den>
    </m:f>
  </xsl:template>
  <xsl:template match="mml:msup | msup">
    <m:sSup>
      <m:e><xsl:apply-templates select="*[1]"/></m:e>
      <m:sup><xsl:apply-templates select="*[2]"/></m:sup>
    </m:sSup>
  </xsl:template>
  <xsl:template match="mml:msub | msub">
    <m:sSub>
      <m:e><xsl:apply-templates select="*[1]"/></m:e>
      <m:sub><xsl:apply-templates select="*[2]"/></m:sub>
    </m:sSub>
  </xsl:template>
  <xsl:template match="mml:msubsup | msubsup">
    <m:sSubSup>
      <m:e><xsl:apply-templates select="*[1]"/></m:e>
      <m:sub><xsl:apply-templates select="*[2]"/></m:sub>
      <m:sup><xsl:apply-templates select="*[3]"/></m:sup>
    </m:sSubSup>
  </xsl:template>
  <xsl:template match="mml:msqrt | msqrt">
    <m:rad>
      <m:radPr><m:degHide m:val="1"/></m:radPr>
      <m:deg/>
      <m:e><xsl:apply-templates/></m:e>
    </m:rad>
  </xsl:template>
  <xsl:template match="mml:mover | mover">
    <m:acc><m:e><xsl:apply-templates select="*[1]"/></m:e></m:acc>
  </xsl:template>
</xsl:stylesheet>
"""


def latex_to_omml_element(latex_str):
    if not HAS_OMML:
        return None
    try:
        mathml = latex2mathml.converter.convert(latex_str.strip())
        tree = etree.fromstring(mathml.encode("utf-8"))
        transform = etree.XSLT(etree.fromstring(MML2OMML_XSL.encode("utf-8")))
        result = transform(tree)
        return result.getroot()
    except Exception:
        return None


# ==========================================================
# ==========================================================
# HÀM HỖ TRỢ CHO TAB 2 (RICH TEXT + ĐỊNH DẠNG CHUẨN WORD)
# ==========================================================
M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
EMOJI_FONT_CSS = "'Segoe UI Emoji', 'Apple Color Emoji', 'Noto Color Emoji', sans-serif"


def _wrap_emoji_color_html(text):
    out = []
    for ch in text:
        if ord(ch) > 0x2600:
            out.append(
                f'<span style="font-family:{EMOJI_FONT_CSS};'
                f'mso-ascii-font-family:\'Segoe UI Emoji\';'
                f'mso-hansi-font-family:\'Segoe UI Emoji\';">{ch}</span>'
            )
        else:
            out.append(html.escape(ch))
    return "".join(out)


def _parse_inline_markdown(text):
    pattern = re.compile(r"(\*\*(.+?)\*\*|__(.+?)__|\*(.+?)\*)", re.DOTALL)
    tokens = []
    pos = 0
    for m in pattern.finditer(text):
        if m.start() > pos:
            tokens.append((text[pos:m.start()], False, False, False))
        if m.group(2) is not None:
            tokens.append((m.group(2), True, False, False))
        elif m.group(3) is not None:
            tokens.append((m.group(3), False, False, True))
        elif m.group(4) is not None:
            tokens.append((m.group(4), False, True, False))
        pos = m.end()
    if pos < len(text):
        tokens.append((text[pos:], False, False, False))
    return tokens or [("", False, False, False)]


def _clean_word_equation_html(raw_html):
    """Lọc sạch rác XML/conditional comments [if gte msEquation ...] từ MS Word."""
    def _replace_eq(match):
        inner = match.group(1)
        texts = re.findall(r"<m:t[^>]*>(.*?)</m:t>", inner, flags=re.DOTALL)
        return "".join(texts) if texts else ""

    cleaned = re.sub(
        r"<!--\[if\s+gte\s+msEquation[^\]]*\]>(.*?)<!\[endif\]-->",
        _replace_eq,
        raw_html,
        flags=re.DOTALL | re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\[if\s+gte\s+msEquation[^\]]*\]>(.*?)(?:<!\[endif\]|\[endif\]|$)",
        _replace_eq,
        cleaned,
        flags=re.DOTALL | re.IGNORECASE,
    )
    # Xóa mọi thẻ m:... và comment HTML còn sót
    cleaned = re.sub(r"</?m:[^>]+>", "", cleaned)
    cleaned = re.sub(r"<!--.*?-->", "", cleaned, flags=re.DOTALL)
    return cleaned


def apply_standard_paragraph_format(paragraph):
    """Times New Roman 13, giãn dòng đơn (240), không cách đoạn, canh đều 2 bên, không thụt lề."""
    fmt = paragraph.paragraph_format
    fmt.line_spacing = 1.0
    fmt.space_before = Pt(0)
    fmt.space_after = Pt(0)
    fmt.left_indent = Pt(0)
    fmt.right_indent = Pt(0)
    fmt.first_line_indent = Pt(0)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    pPr = paragraph._p.get_or_add_pPr()
    for tag in ("w:spacing", "w:ind"):
        old = pPr.find(qn(tag))
        if old is not None:
            pPr.remove(old)

    spacing = OxmlElement("w:spacing")
    spacing.set(qn("w:before"), "0")
    spacing.set(qn("w:after"), "0")
    spacing.set(qn("w:line"), "240")
    spacing.set(qn("w:lineRule"), "auto")
    pPr.append(spacing)

    ind = OxmlElement("w:ind")
    ind.set(qn("w:left"), "0")
    ind.set(qn("w:right"), "0")
    ind.set(qn("w:firstLine"), "0")
    ind.set(qn("w:hanging"), "0")
    pPr.append(ind)


def apply_standard_run_font(run, bold=None, italic=None, underline=None):
    run.font.name = "Times New Roman"
    run.font.size = Pt(13)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if underline is not None:
        run.underline = underline


def _write_mixed_text_to_paragraph(p, text, mode="unicode", bold=None, italic=None, underline=None):
    if mode == "unicode":
        converted = convert_text_latex_to_unicode(text)
        r = p.add_run(converted)
        apply_standard_run_font(r, bold=bold, italic=italic, underline=underline)
        return

    pos = 0
    for m in LATEX_PATTERN.finditer(text):
        if m.start() > pos:
            r = p.add_run(text[pos:m.start()])
            apply_standard_run_font(r, bold=bold, italic=italic, underline=underline)
        inner = next(g for g in m.groups() if g is not None)
        omml = latex_to_omml_element(inner)
        if omml is not None:
            p._p.append(omml)
        else:
            r = p.add_run(_latex_inner_to_unicode(inner))
            apply_standard_run_font(r, bold=bold, italic=italic, underline=underline)
        pos = m.end()
    if pos < len(text):
        r = p.add_run(text[pos:])
        apply_standard_run_font(r, bold=bold, italic=italic, underline=underline)


def _omml_to_unicode_text(omml_elem):
    parts = []
    for node in omml_elem.iter():
        if node.tag == f"{{{M_NS}}}t" and node.text:
            parts.append(node.text)
    return "".join(parts).strip()


def _paragraph_has_bullet(p):
    pPr = p._p.find(qn("w:pPr"))
    return pPr is not None and pPr.find(qn("w:numPr")) is not None


def _convert_bullet_to_plain_text(p):
    pPr = p._p.find(qn("w:pPr"))
    if pPr is not None:
        numPr = pPr.find(qn("w:numPr"))
        if numPr is not None:
            pPr.remove(numPr)
    first_text = p.text.lstrip()
    if not first_text.startswith(("•", "-", "*")):
        bullet_r = p.add_run("• ")
        apply_standard_run_font(bullet_r)
        p._p.insert(1 if pPr is not None else 0, bullet_r._r)


def _extract_runs_from_html_node(node, bold=False, italic=False, underline=False):
    runs = []
    if isinstance(node, NavigableString):
        txt = str(node)
        # Bỏ các ký tự xuống dòng rác bên trong HTML nguồn của Word
        txt = re.sub(r"[\r\n\t]+", " ", txt)
        if txt:
            runs.append((txt, bold, italic, underline))
        return runs

    tag = node.name.lower() if node.name else ""
    if tag == "br":
        runs.append(("\n", bold, italic, underline))
        return runs

    style = (node.get("style") or "").lower().replace(" ", "")
    b = bold or tag in ("b", "strong") or ("font-weight:bold" in style) or ("font-weight:700" in style)
    it = italic or tag in ("i", "em") or ("font-style:italic" in style)
    ul = underline or tag == "u" or ("text-decoration:underline" in style)

    for child in node.children:
        runs.extend(_extract_runs_from_html_node(child, bold=b, italic=it, underline=ul))
    return runs


def create_formatted_docx_from_rich_html(rich_html, mode="unicode"):
    rich_html = _clean_word_equation_html(rich_html)
    soup = BeautifulSoup(rich_html, "html.parser")
    for c in soup.find_all(string=lambda text: isinstance(text, Comment)):
        c.extract()

    doc = Document()
    block_tags = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6"}

    def handle_block(elem, is_list_item=False):
        runs = _extract_runs_from_html_node(elem)
        lines = [[]]
        for txt, b, it, ul in runs:
            parts = txt.split("\n")
            for idx, part in enumerate(parts):
                if part:
                    lines[-1].append((part, b, it, ul))
                if idx < len(parts) - 1:
                    lines.append([])

        for line_idx, line_runs in enumerate(lines):
            combined = "".join(t for t, _, _, _ in line_runs).strip()
            if not combined:
                continue
            p = doc.add_paragraph()
            apply_standard_paragraph_format(p)
            if is_list_item and line_idx == 0:
                if not combined.startswith(("•", "-", "*")):
                    bullet_run = p.add_run("• ")
                    apply_standard_run_font(bullet_run)
            for txt, b, it, ul in line_runs:
                if "**" in txt or "__" in txt:
                    for seg, mb, mit, mul in _parse_inline_markdown(txt):
                        _write_mixed_text_to_paragraph(
                            p, seg, mode=mode,
                            bold=(b or mb) or None,
                            italic=(it or mit) or None,
                            underline=(ul or mul) or None,
                        )
                else:
                    _write_mixed_text_to_paragraph(
                        p, txt, mode=mode,
                        bold=b or None,
                        italic=it or None,
                        underline=ul or None,
                    )

    def walk(parent):
        inline_buf = []
        for child in parent.children:
            if isinstance(child, NavigableString):
                if str(child).strip():
                    inline_buf.append(child)
            elif child.name and child.name.lower() in block_tags:
                if inline_buf:
                    wrapper = soup.new_tag("p")
                    for n in inline_buf:
                        wrapper.append(n)
                    handle_block(wrapper)
                    inline_buf = []
                if child.name.lower() == "li":
                    handle_block(child, is_list_item=True)
                elif any(c.name and c.name.lower() in block_tags for c in child.children):
                    walk(child)
                else:
                    handle_block(child)
            elif child.name and child.name.lower() in ("ul", "ol"):
                if inline_buf:
                    wrapper = soup.new_tag("p")
                    for n in inline_buf:
                        wrapper.append(n)
                    handle_block(wrapper)
                    inline_buf = []
                for li in child.find_all("li", recursive=False):
                    handle_block(li, is_list_item=True)
            else:
                inline_buf.append(child)
        if inline_buf:
            wrapper = soup.new_tag("p")
            for n in inline_buf:
                wrapper.append(n)
            handle_block(wrapper)

    body = soup.body if soup.body else soup
    walk(body)

    out = io.BytesIO()
    doc.save(out)
    out.seek(0)
    return out.getvalue()


def create_formatted_docx_from_text(text, mode="unicode"):
    doc = Document()
    for line in text.splitlines():
        if not line.strip():
            continue
        p = doc.add_paragraph()
        apply_standard_paragraph_format(p)
        for seg, is_bold, is_italic, is_underline in _parse_inline_markdown(line):
            _write_mixed_text_to_paragraph(
                p, seg, mode=mode,
                bold=True if is_bold else None,
                italic=True if is_italic else None,
                underline=True if is_underline else None,
            )
    out = io.BytesIO()
    doc.save(out)
    out.seek(0)
    return out.getvalue()


def build_html_from_docx_bytes(docx_bytes):
    doc = Document(io.BytesIO(docx_bytes))
    p_style = (
        "font-family:'Times New Roman', serif; font-size:13pt; "
        "line-height:100%; text-align:justify; "
        "margin-top:0pt; margin-bottom:0pt; margin-left:0pt; margin-right:0pt; "
        "mso-line-height-rule:exactly; mso-para-margin-top:0pt; mso-para-margin-bottom:0pt; "
        "text-indent:0pt;"
    )
    html_parts = []
    for p in doc.paragraphs:
        if not p.runs:
            continue
        run_html = []
        for r in p.runs:
            txt = convert_text_latex_to_unicode(r.text)
            txt = _wrap_emoji_color_html(txt).replace("\n", "<br>")
            if not txt:
                continue
            if r.bold:
                txt = f"<b>{txt}</b>"
            if r.italic:
                txt = f"<i>{txt}</i>"
            if r.underline:
                txt = f"<u>{txt}</u>"
            run_html.append(txt)
        if run_html:
            html_parts.append(f'<p style="{p_style}">{"".join(run_html)}</p>')
    return "\n".join(html_parts)


def format_docx_preserve_styles(file_bytes, mode="unicode"):
    doc = Document(io.BytesIO(file_bytes))

    def process_paragraph(p):
        if _paragraph_has_bullet(p):
            _convert_bullet_to_plain_text(p)
        apply_standard_paragraph_format(p)

        if mode == "unicode":
            for tag_name in (f"{{{M_NS}}}oMathPara", f"{{{M_NS}}}oMath"):
                for om in list(p._p.findall(tag_name)):
                    uni_txt = _omml_to_unicode_text(om)
                    r = p.add_run(uni_txt)
                    apply_standard_run_font(r)
                    om.getparent().replace(om, r._r)

        if not p.runs:
            return
        run_specs = [(r.text, r.bold, r.italic, r.underline) for r in p.runs]
        has_latex = any(LATEX_PATTERN.search(t or "") for t, _, _, _ in run_specs)
        if not has_latex:
            for r in p.runs:
                apply_standard_run_font(r)
            return
        for r in list(p.runs):
            r._element.getparent().remove(r._element)
        for t, b, it, ul in run_specs:
            _write_mixed_text_to_paragraph(p, t, mode=mode, bold=b, italic=it, underline=ul)

    for p in doc.paragraphs:
        process_paragraph(p)

    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    process_paragraph(p)

    out = io.BytesIO()
    doc.save(out)
    out.seek(0)
    return out.getvalue()


def extract_text_from_pdf(file_bytes):
    reader = PdfReader(io.BytesIO(file_bytes))
    pages = []
    for page in reader.pages:
        t = page.extract_text()
        if t:
            pages.append(t)
    return "\n".join(pages)


# ==========================================================
# GIAO DIỆN 2 TAB
# ==========================================================
tab1, tab2 = st.tabs(["🔤 Đổi Font Tiếng Việt", "📄 Định dạng văn bản"])

# -------------------- TAB 1 --------------------
with tab1:
    example_text = "Ngày 06/5/2026 họp Chuyển đổi số tại Phòng Hội thảo"
    if st.button(f"✨ Dùng thử nhanh: {example_text}"):
        st.session_state["main_input"] = example_text

    input_text = st.text_area("📌 Nhập nội dung", height=120, key="main_input")
    style = st.radio("🎨 Chọn kiểu chữ", ["Chữ thường", "In đậm", "In nghiêng", "Gạch chân"], horizontal=True)

    if input_text:
        output_html = transform_text(input_text, style)
        copy_val = full_unicode_transform(input_text, style).replace("'", "\\'").replace("\n", "\\n")

        st.markdown("### ✅ Kết quả")

        custom_html = f"""
        <div id="wrapper" style="border: 1px solid #ddd; border-radius: 5px; padding: 10px; background-color: #f9f9f9;">
            <div id="content" style="font-size: inherit; font-family: sans-serif; color: #31333F; margin-bottom: 10px;">
                {output_html}
            </div>
            <button onclick="copyAll()" style="cursor:pointer; background-color:#4CAF50; color:white; border:none; padding:5px 12px; border-radius:4px; font-size: 14px;">
                📋 Nhấn để Copy (Dán được Fanpage/Zalo/Word)
            </button>
        </div>
        <script>
        function copyAll() {{
            const text = `{copy_val}`;
            navigator.clipboard.writeText(text).then(() => {{
                event.target.innerText = "✅ Đã copy xong!";
                setTimeout(() => {{ event.target.innerText = "📋 Nhấn để Copy (Dán được Fanpage/Zalo/Word)"; }}, 2000);
            }});
        }}
        </script>
        """
        components.html(custom_html, height=100)

    st.write("---")
    st.write("💡 **Emoji chọn lọc (nhấn/chọn vào để Copy):**")

    tabs_emo = st.tabs(list(EMOJI_GROUPS.keys()))
    for i, tab in enumerate(tabs_emo):
        group_name = list(EMOJI_GROUPS.keys())[i]
        with tab:
            cols = st.columns(10)
            for idx, emoji in enumerate(EMOJI_GROUPS[group_name]):
                with cols[idx % 10]:
                    components.html(f"""
                        <button onclick="navigator.clipboard.writeText('{emoji}')" style="font-size:20px; border:none; background:none; cursor:pointer; width:100%; height:100%;">
                            {emoji}
                        </button>
                    """, height=40)

# -------------------- TAB 2 --------------------
with tab2:
    st.markdown("### 📄 Định dạng văn bản chuẩn")
    st.caption("Times New Roman 13 • Giãn dòng đơn (1.0) • Canh đều 2 bên • Không thụt lề (kể cả bullets) • Giữ nguyên in đậm/nghiêng/hoa/thường gốc")

    uploaded_file = st.file_uploader(
        "📤 Tải file Word (.docx) hoặc PDF (.pdf)",
        type=["docx", "pdf"],
        key="fmt_upload"
    )

    st.markdown("**✏️ Hoặc dán trực tiếp văn bản vào khung Rich Text bên dưới** *(giữ nguyên đậm, nghiêng, gạch chân, emoji màu, bullets & công thức)*:")
    st.caption("Mẹo: Sau khi dán vào khung, bấm **📋 Chép mã HTML đã dán** → dán (`Ctrl+V`) vào ô bên dưới → nhấn **⚙️ Chuẩn hóa & Tạo file Word**.")

    rich_editor_html = """
    <div style="border:1px solid #ccc; border-radius:6px; padding:10px; background:#ffffff;">
        <div style="margin-bottom:8px; display:flex; gap:8px; align-items:center;">
            <button onclick="copyRichHtml()" style="cursor:pointer; background-color:#2563EB; color:white; border:none; padding:6px 12px; border-radius:4px; font-size:13px;">
                📋 Chép mã HTML đã dán
            </button>
            <button onclick="document.getElementById('rich-input').innerHTML='';" style="cursor:pointer; background-color:#6B7280; color:white; border:none; padding:6px 12px; border-radius:4px; font-size:13px;">
                🗑️ Xóa
            </button>
            <span id="msg" style="font-size:12px; color:#059669;"></span>
        </div>
        <div id="rich-input" contenteditable="true"
             style="min-height:170px; max-height:220px; overflow-y:auto; outline:none; font-family:'Times New Roman', serif; font-size:13pt; line-height:1.25; color:#000; padding:6px; border:1px dashed #ddd;">
        </div>
    </div>
    <script>
    function copyRichHtml() {
        const htmlContent = document.getElementById('rich-input').innerHTML;
        navigator.clipboard.writeText(htmlContent).then(() => {
            document.getElementById('msg').innerText = "✅ Đã chép! Hãy dán (Ctrl+V) vào ô bên dưới rồi nhấn Chuẩn hóa.";
        });
    }
    </script>
    """
    components.html(rich_editor_html, height=300)

    pasted_payload = st.text_area(
        "📥 Dán mã HTML (từ nút xanh ở trên) HOẶC dán văn bản thuần / mã LaTeX vào đây:",
        height=120,
        placeholder="Dán nội dung vào đây...",
        key="fmt_text_input"
    )

    if st.button("⚙️ Chuẩn hóa & Tạo file Word", type="primary", key="fmt_run"):
        docx_unicode = None
        docx_equation = None
        base_name = "van_ban_chuan"

        if uploaded_file is not None:
            file_bytes = uploaded_file.read()
            base_name = uploaded_file.name.rsplit(".", 1)[0]

            if uploaded_file.name.lower().endswith(".docx"):
                docx_unicode = format_docx_preserve_styles(file_bytes, mode="unicode")
                docx_equation = format_docx_preserve_styles(file_bytes, mode="equation")
                st.success("Đã chuẩn hóa file Word và tạo đủ 2 phiên bản (Unicode & Equation).")
            elif uploaded_file.name.lower().endswith(".pdf"):
                extracted = extract_text_from_pdf(file_bytes)
                if not extracted.strip():
                    st.warning("Không trích xuất được nội dung văn bản từ file PDF này.")
                else:
                    docx_unicode = create_formatted_docx_from_text(extracted, mode="unicode")
                    docx_equation = create_formatted_docx_from_text(extracted, mode="equation")
                    st.success("Đã trích xuất PDF và tạo đủ 2 phiên bản (Unicode & Equation).")
        elif pasted_payload.strip():
            # Tự nhận diện nội dung dán là HTML (Rich Text) hay văn bản thuần
            if "<" in pasted_payload and ">" in pasted_payload and any(t in pasted_payload.lower() for t in ("<b", "<strong", "<p", "<div", "<span", "<li", "<i", "<u", "<br")):
                docx_unicode = create_formatted_docx_from_rich_html(pasted_payload, mode="unicode")
                docx_equation = create_formatted_docx_from_rich_html(pasted_payload, mode="equation")
            else:
                docx_unicode = create_formatted_docx_from_text(pasted_payload, mode="unicode")
                docx_equation = create_formatted_docx_from_text(pasted_payload, mode="equation")
            st.success("Đã định dạng văn bản và tạo đủ 2 phiên bản (Unicode & Equation).")
        else:
            st.warning("Vui lòng tải file Word/PDF hoặc dán văn bản trước khi nhấn nút.")

        if docx_unicode is not None:
            st.session_state["fmt_docx_unicode"] = docx_unicode
            st.session_state["fmt_docx_equation"] = docx_equation
            st.session_state["fmt_base_name"] = base_name
            st.session_state["fmt_html"] = build_html_from_docx_bytes(docx_unicode)

    if "fmt_docx_unicode" in st.session_state:
        st.markdown("### ✅ Kết quả đã định dạng (hiển thị Unicode)")

        preview_html = f"""
        <div style="border: 1px solid #ddd; border-radius: 5px; padding: 12px; background-color: #ffffff;">
            <div id="fmt-content" style="max-height: 260px; overflow-y: auto; margin-bottom: 10px; color: #000;">
                {st.session_state["fmt_html"]}
            </div>
            <button id="btn-copy-fmt" onclick="copyFormatted()" style="cursor:pointer; background-color:#4CAF50; color:white; border:none; padding:6px 14px; border-radius:4px; font-size: 14px;">
                📋 Copy văn bản đã định dạng (Unicode)
            </button>
        </div>
        <script>
        function copyFormatted() {{
            const node = document.getElementById("fmt-content");
            const range = document.createRange();
            range.selectNodeContents(node);
            const sel = window.getSelection();
            sel.removeAllRanges();
            sel.addRange(range);
            document.execCommand("copy");
            sel.removeAllRanges();
            const btn = document.getElementById("btn-copy-fmt");
            btn.innerText = "✅ Đã copy!";
            setTimeout(() => {{ btn.innerText = "📋 Copy văn bản đã định dạng (Unicode)"; }}, 2000);
        }}
        </script>
        """
        components.html(preview_html, height=340)

        col1, col2 = st.columns(2)
        with col1:
            st.download_button(
                label="📥 Tải file Word (Bản Unicode)",
                data=st.session_state["fmt_docx_unicode"],
                file_name=f"{st.session_state['fmt_base_name']}_Unicode.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                use_container_width=True
            )
        with col2:
            st.download_button(
                label="📥 Tải file Word (Bản Equation)",
                data=st.session_state["fmt_docx_equation"],
                file_name=f"{st.session_state['fmt_base_name']}_Equation.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                use_container_width=True
            )

        if not HAS_OMML:
            st.info("Để bản Equation chuyển đổi đầy đủ mã LaTeX sang Word Equation, hãy cài thêm: `pip install latex2mathml lxml` (và thêm `latex2mathml`, `lxml` vào `requirements.txt`).")

# ==========================================================
# BẢN QUYỀN (CUỐI TRANG)
# ==========================================================
st.write("---")
st.markdown(
    """
    <div style="text-align: center; color: #888888; font-size: 0.9rem; padding: 20px;">
        Copyright © 2026 Bản quyền thuộc về TS. Đào Hồng Nam
    </div>
    """,
    unsafe_allow_html=True
)
