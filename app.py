import io
import re
import html
import unicodedata
import streamlit as st
import streamlit.components.v1 as components
from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn
from pypdf import PdfReader
from bs4 import BeautifulSoup, NavigableString, Comment

# Hỗ trợ chuyển LaTeX -> Word Equation (OMML) & duyệt XML công thức
try:
    import latex2mathml.converter
    from lxml import etree
    HAS_OMML = True
except ImportError:
    HAS_OMML = False
UNICODE_TO_OMML_SUP = {'⁰':'0','¹':'1','²':'2','³':'3','⁴':'4','⁵':'5','⁶':'6','⁷':'7','⁸':'8','⁹':'9','⁺':'+','⁻':'-','⁼':'=','⁽':'(','⁾':')','ⁿ':'n','ʳ':'r'}
UNICODE_TO_OMML_SUB = {'₀':'0','₁':'1','₂':'2','₃':'3','₄':'4','₅':'5','₆':'6','₇':'7','₈':'8','₉':'9','₊':'+','₋':'-','₌':'=','₍':'(','₎':')','ᵢ':'i','ₙ':'n','ᵣ':'r','ₓ':'x','ₐ':'a','ₑ':'e','ₒ':'o'}

def _omml_run(text: str) -> str:
    safe = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return f'<m:r><m:t xml:space="preserve">{safe}</m:t></m:r>'

def _unicode_expr_to_omml(expr: str) -> str:
    def _frac_repl(m):
        num = _unicode_expr_to_omml(m.group(1))
        den = _unicode_expr_to_omml(m.group(2))
        return f'<m:f><m:num>{num}</m:num><m:den>{den}</m:den></m:f>'

    expr = re.sub(r'\(([^()]+)\)\s*/\s*\(([^()]+)\)', _frac_repl, expr)
    expr = re.sub(
        r'√\(([^()]+)\)',
        lambda m: f'<m:rad><m:radPr><m:degHide m:val="1"/></m:radPr><m:deg/><m:e>{_omml_run(m.group(1))}</m:e></m:rad>',
        expr
    )

    out = []
    i = 0
    while i < len(expr):
        if expr[i] == '<':
            end = expr.find('>', i)
            if end != -1:
                out.append(expr[i:end+1])
                i = end + 1
                continue
        ch = expr[i]
        if i + 1 < len(expr) and expr[i+1] in UNICODE_TO_OMML_SUB:
            j = i + 1
            sub_chars = []
            while j < len(expr) and expr[j] in UNICODE_TO_OMML_SUB:
                sub_chars.append(UNICODE_TO_OMML_SUB[expr[j]])
                j += 1
            if j < len(expr) and expr[j] in UNICODE_TO_OMML_SUP:
                k = j
                sup_chars = []
                while k < len(expr) and expr[k] in UNICODE_TO_OMML_SUP:
                    sup_chars.append(UNICODE_TO_OMML_SUP[expr[k]])
                    k += 1
                out.append(
                    f'<m:sSubSup><m:e>{_omml_run(ch)}</m:e>'
                    f'<m:sub>{_omml_run("".join(sub_chars))}</m:sub>'
                    f'<m:sup>{_omml_run("".join(sup_chars))}</m:sup></m:sSubSup>'
                )
                i = k
                continue
            out.append(f'<m:sSub><m:e>{_omml_run(ch)}</m:e><m:sub>{_omml_run("".join(sub_chars))}</m:sub></m:sSub>')
            i = j
            continue
        if i + 1 < len(expr) and expr[i+1] in UNICODE_TO_OMML_SUP:
            j = i + 1
            sup_chars = []
            while j < len(expr) and expr[j] in UNICODE_TO_OMML_SUP:
                sup_chars.append(UNICODE_TO_OMML_SUP[expr[j]])
                j += 1
            out.append(f'<m:sSup><m:e>{_omml_run(ch)}</m:e><m:sup>{_omml_run("".join(sup_chars))}</m:sup></m:sSup>')
            i = j
            continue
        out.append(_omml_run(ch))
        i += 1
    return "".join(out)

def _append_omml_equation(paragraph, expr: str):
    inner = _unicode_expr_to_omml(expr.strip())
    omml_xml = (
        '<m:oMath xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">'
        f'{inner}'
        '</m:oMath>'
    )
    paragraph._p.append(parse_xml(omml_xml))

def create_equation_docx_from_unicode_text(text: str) -> bytes:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(13)

    math_pattern = re.compile(
        # 1. Biểu thức có dấu =, <, >, ≤, ≥, ≠, ≈, +, *, / hoặc dấu trừ CÓ khoảng trắng hai bên (a - b)
        r'([A-Za-zχμσ∑√αβρλΔ±×÷≤≥≠≈]+(?:[₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ᵢₙᵣₓₐₑₒ⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿʳ\']+)?'
        r'(?:(?:\s*[=<>≤≥≠≈+*/±×÷]\s*|\s+[-−]\s+)(?:\([^()]+\)|[A-Za-z0-9χμσ∑√αβρλΔ₀₁₂₃₄₅₆₇₈₉⁰¹²³⁴⁵⁶⁷⁸⁹\'\.\,]+))+)'
        # 2. Ký hiệu có chỉ số trên/dưới Unicode: H₀, H₁, χ², nᵢ, x²...
        r'|([A-Za-zχμσ][₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ᵢₙᵣₓₐₑₒ⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿʳ]+)'
        # 3. Phân số dạng (a)/(b)
        r'|(\([^()]+\)\s*/\s*\([^()]+\))'
        # 4. Căn bậc hai dạng √(...)
        r'|(√\([^()]+\))'
    )

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        # Ép sau dấu bullet chỉ còn đúng 1 khoảng trắng thường (bỏ tab \t, \u00a0 và dấu cách thừa)
        line = re.sub(r'^([•·▪\-–*])[\s\t\u00a0]+', r'• ', line)
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        pf = p.paragraph_format
        pf.space_before = Pt(0)
        pf.space_after = Pt(0)
        pf.line_spacing = 1.0

        pos = 0
        for m in math_pattern.finditer(line):
            if m.start() > pos:
                r = p.add_run(line[pos:m.start()])
                r.font.name = "Times New Roman"
                r.font.size = Pt(13)
            _append_omml_equation(p, m.group(0))
            pos = m.end()
        if pos < len(line):
            r = p.add_run(line[pos:])
            r.font.name = "Times New Roman"
            r.font.size = Pt(13)

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.getvalue()
st.set_page_config(page_title="Trình Đổi Font Tiếng Việt", layout="centered")

st.markdown(
    '<div style="font-size:16px; font-weight:700; margin-bottom:10px;">🔤 Trình Đổi Font &amp; Định Dạng Văn Bản</div>',
    unsafe_allow_html=True,
)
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
    italic = "𝘈𝘉𝘊𝘋𝘌𝘍𝘎𝘏𝘐𝘑𝘒𝘓𝘔𝘕𝘖𝘗𝘘𝘙𝘚𝘛𝘜𝘝𝘞𝘟𝘠𝘡𝘢𝘣𝘤𝘥𝘦𝘧𝘨𝘩𝘪𝘫𝘬𝘭𝘮𝘯𝘰𝘱𝘲𝘳𝘵𝘶𝘷𝘸𝑥𝘺𝘻0123456789"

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
# HÀM HỖ TRỢ CHO TAB 2 (RICH TEXT + ĐỊNH DẠNG CHUẨN WORD)
# ==========================================================
M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
EMOJI_FONT_CSS = "'Segoe UI Emoji', 'Apple Color Emoji', 'Noto Color Emoji', sans-serif"
_OMML_STORE = {}


def _wrap_emoji_color_html(text):
    out = []
    for ch in text:
        if ord(ch) > 0x2600:
            out.append(
                f'<span style="font-family:{EMOJI_FONT_CSS};'
                f'mso-ascii-font-family:\'Segoe UI Emoji\';'
                f'mso-hansi-font-family:\'Segoe UI Emoji\';'
                f'mso-fareast-font-family:\'Segoe UI Emoji\';'
                f'color:initial;">{ch}</span>'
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


def _find_local(node, name):
    """Tìm thẻ con đầu tiên có localname == name (bất kể bọc trong span/i/namespace nào)."""
    for el in node.iter():
        if isinstance(el.tag, str) and el is not node and etree.QName(el).localname == name:
            return el
    return None


def _omml_node_to_unicode(node):
    """Duyệt cây XML <m:oMath> bằng lxml (xử lý được cả HTML rác bọc quanh của MS Word)."""
    tag = etree.QName(node).localname if isinstance(node.tag, str) else ""

    if tag == "t":
        return node.text or ""
    if tag == "r":
        return "".join((t.text or "") for t in node.iter() if isinstance(t.tag, str) and etree.QName(t).localname == "t")
    if tag in ("oMathPara", "oMath", "e", "mrow", "num", "den", "sub", "sup"):
        return "".join(_omml_node_to_unicode(c) for c in node)
    if tag == "f":
        num = _find_local(node, "num")
        den = _find_local(node, "den")
        n_txt = _omml_node_to_unicode(num) if num is not None else ""
        d_txt = _omml_node_to_unicode(den) if den is not None else ""
        return f"({n_txt})/({d_txt})"
    if tag == "sSup":
        e = _find_local(node, "e")
        sup = _find_local(node, "sup")
        e_txt = _omml_node_to_unicode(e) if e is not None else ""
        s_txt = _omml_node_to_unicode(sup) if sup is not None else ""
        return e_txt + s_txt.translate(SUP_MAP)
    if tag == "sSub":
        e = _find_local(node, "e")
        sub = _find_local(node, "sub")
        e_txt = _omml_node_to_unicode(e) if e is not None else ""
        s_txt = _omml_node_to_unicode(sub) if sub is not None else ""
        return e_txt + s_txt.translate(SUB_MAP)
    if tag == "sSubSup":
        e = _find_local(node, "e")
        sub = _find_local(node, "sub")
        sup = _find_local(node, "sup")
        e_txt = _omml_node_to_unicode(e) if e is not None else ""
        sb_txt = _omml_node_to_unicode(sub) if sub is not None else ""
        sp_txt = _omml_node_to_unicode(sup) if sup is not None else ""
        return e_txt + sb_txt.translate(SUB_MAP) + sp_txt.translate(SUP_MAP)
    if tag == "nary":
        pr = _find_local(node, "naryPr")
        sym = "∑"
        if pr is not None:
            ch = _find_local(pr, "chr")
            if ch is not None:
                for k, v in ch.attrib.items():
                    if k.endswith("val"):
                        sym = v
                        break
        sub = _find_local(node, "sub")
        sup = _find_local(node, "sup")
        e = _find_local(node, "e")
        sb_txt = _omml_node_to_unicode(sub) if sub is not None else ""
        sp_txt = _omml_node_to_unicode(sup) if sup is not None else ""
        e_txt = _omml_node_to_unicode(e) if e is not None else ""
        res = sym
        if sb_txt:
            res += sb_txt.translate(SUB_MAP)
        if sp_txt:
            res += sp_txt.translate(SUP_MAP)
        return f"{res} {e_txt}".strip()
    if tag == "rad":
        e = _find_local(node, "e")
        e_txt = _omml_node_to_unicode(e) if e is not None else ""
        return f"√({e_txt})"
    return "".join(_omml_node_to_unicode(c) for c in node)


def _extract_and_stash_omml(raw_html):
    """Tách mọi <m:oMath>/<m:oMathPara> ra kho tạm, thay bằng token @@OMML_i@@."""
    global _OMML_STORE
    _OMML_STORE = {}
    counter = [0]

    def _stash(xml_snippet):
        m = re.search(
            r"(<m:oMathPara[\s\S]*?</m:oMathPara>|<m:oMath[\s\S]*?</m:oMath>)",
            xml_snippet,
            re.IGNORECASE,
        )
        if not m:
            return ""
        raw_omml = m.group(1)
        if not HAS_OMML:
            txt = "".join(re.findall(r"<m:t[^>]*>(.*?)</m:t>", raw_omml, re.DOTALL))
            return f" {txt} "
        wrapped = (
            f'<root xmlns:m="{M_NS}" xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f"{raw_omml}</root>"
        )
        try:
            root = etree.fromstring(wrapped.encode("utf-8"))
            math_elem = root[0]
            if etree.QName(math_elem).localname == "oMathPara":
                inner = math_elem.find(f"{{{M_NS}}}oMath")
                if inner is not None:
                    math_elem = inner
            token = f"@@OMML_{counter[0]}@@"
            _OMML_STORE[token] = math_elem
            counter[0] += 1
            return f" {token} "
        except Exception:
            txt = "".join(re.findall(r"<m:t[^>]*>(.*?)</m:t>", raw_omml, re.DOTALL))
            return f" {txt} "

    cleaned = re.sub(
        r"<!--\[if\s+gte\s+msEquation[^\]]*\]>([\s\S]*?)<!\[endif\]-->",
        lambda m: _stash(m.group(1)),
        raw_html,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"\[if\s+gte\s+msEquation[^\]]*\]>([\s\S]*?)(?:<!\[endif\]|\[endif\])",
        lambda m: _stash(m.group(1)),
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"(<m:oMathPara[\s\S]*?</m:oMathPara>|<m:oMath[\s\S]*?</m:oMath>)",
        lambda m: _stash(m.group(1)),
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(r"<!--[\s\S]*?-->", "", cleaned)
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


def _write_text_with_omml_tokens(p, text, mode="unicode", bold=None, italic=None, underline=None):
    parts = re.split(r"(@@OMML_\d+@@)", text)
    for part in parts:
        if not part:
            continue
        if part in _OMML_STORE:
            omml_elem = _OMML_STORE[part]
            if mode == "equation":
                p._p.append(etree.fromstring(etree.tostring(omml_elem)))
            else:
                uni_txt = _omml_node_to_unicode(omml_elem)
                r = p.add_run(uni_txt)
                apply_standard_run_font(r, bold=bold, italic=italic, underline=underline)
        else:
            if "**" in part or "__" in part:
                for seg, mb, mit, mul in _parse_inline_markdown(part):
                    _write_mixed_text_to_paragraph(
                        p, seg, mode=mode,
                        bold=(bold or mb) or None,
                        italic=(italic or mit) or None,
                        underline=(underline or mul) or None,
                    )
            else:
                _write_mixed_text_to_paragraph(
                    p, part, mode=mode,
                    bold=bold, italic=italic, underline=underline,
                )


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
        txt = re.sub(r"[\r\n\t\xa0]+", " ", txt)
        txt = re.sub(r" {2,}", " ", txt)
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
    rich_html = _extract_and_stash_omml(rich_html)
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
                _write_text_with_omml_tokens(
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

        if mode == "unicode" and HAS_OMML:
            for tag_name in (f"{{{M_NS}}}oMathPara", f"{{{M_NS}}}oMath"):
                for om in list(p._p.findall(tag_name)):
                    uni_txt = _omml_node_to_unicode(om)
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
    one_step_html = r"""
    <div style="border:1px solid #ccc; border-radius:6px; padding:12px; background:#ffffff; font-family:'Times New Roman', serif;">
        <div style="margin-bottom:8px; display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
            <button id="btn-format" type="button" onclick="formatNow()" style="cursor:pointer; background-color:#2563EB; color:white; border:none; padding:8px 14px; border-radius:4px; font-size:13px; font-weight:bold;">
                ⚡ Chuẩn hóa
            </button>
            <button id="btn-copy-word" type="button" onclick="copyForWord()" style="display:none; cursor:pointer; background-color:#16A34A; color:white; border:none; padding:8px 14px; border-radius:4px; font-size:13px; font-weight:bold;">
                📋 Copy cho Word
            </button>
            <button id="btn-copy-fb" type="button" onclick="copyForFanpage()" style="display:none; cursor:pointer; background-color:#1877F2; color:white; border:none; padding:8px 14px; border-radius:4px; font-size:13px; font-weight:bold;">
                📱 Copy cho Fanpage
            </button>
            <button type="button" onclick="clearAll()" style="cursor:pointer; background-color:#6B7280; color:white; border:none; padding:8px 12px; border-radius:4px; font-size:13px;">
                🗑️ Xóa
            </button>
        </div>

        <div id="status-bar" style="display:none; margin-bottom:8px; padding:8px 10px; border-radius:4px; background:#ECFDF5; border:1px solid #10B981; color:#065F46; font-family:sans-serif; font-size:13px; font-weight:bold;"></div>

        <div id="rich-input" contenteditable="true"
             style="min-height:175px; max-height:240px; overflow-y:auto; outline:none; font-family:'Times New Roman', serif; font-size:13pt; line-height:1.15; color:#000; padding:8px; border:1px dashed #bbb; border-radius:4px;">
        </div>
    </div>

    <script>
    const BOLD_LATIN = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
    const BOLD_MATH = Array.from("𝐀𝐁𝐂𝐃𝐄𝐅𝐆𝐇𝐈𝐉𝐊𝐋𝐌𝐍𝐎𝐏𝐐𝐑𝐒𝐓𝐔𝐕𝐖𝐗𝐘𝐙𝐚𝐛𝐜𝐝𝐞𝐟𝐠𝐡𝐢𝐣𝐤𝐥𝐦𝐧𝐨𝐩𝐪𝐫𝐬𝐭𝐮𝐯𝐰𝐱𝐲𝐳𝟎𝟏𝟐𝟑𝟒𝟓𝟔𝟕𝟖𝟗");
    const BOLD_MAP = {};
    for (let i = 0; i < BOLD_LATIN.length; i++) BOLD_MAP[BOLD_LATIN[i]] = BOLD_MATH[i];

    const SUP_MAP = {'0':'⁰','1':'¹','2':'²','3':'³','4':'⁴','5':'⁵','6':'⁶','7':'⁷','8':'⁸','9':'⁹','+':'⁺','-':'⁻','=':'⁼','(':'⁽',')':'⁾','n':'ⁿ','r':'ʳ'};
    const SUB_MAP = {'0':'₀','1':'₁','2':'₂','3':'₃','4':'₄','5':'₅','6':'₆','7':'₇','8':'₈','9':'₉','+':'₊','-':'₋','=':'₌','(':'₍',')':'₎','i':'ᵢ','n':'ₙ','r':'ᵣ','x':'ₓ','a':'ₐ','e':'ₑ','o':'ₒ'};

    let LAST_RAW_HTML = '';

    function toUnicodeBold(text) {
        return Array.from(text).map(c => BOLD_MAP[c] || c).join('');
    }
    function toSup(s) { return Array.from(s || '').map(c => SUP_MAP[c] || c).join(''); }
    function toSub(s) { return Array.from(s || '').map(c => SUB_MAP[c] || c).join(''); }

    function setStatus(text, isError) {
        const bar = document.getElementById('status-bar');
        bar.style.display = 'block';
        bar.textContent = text;
        bar.style.background = isError ? '#FEF2F2' : '#ECFDF5';
        bar.style.borderColor = isError ? '#EF4444' : '#10B981';
        bar.style.color = isError ? '#991B1B' : '#065F46';
    }

    function ommlToUnicode(xmlStr) {
        try {
            // Đổi tên thẻ m:xxx -> data-tag để trình duyệt parse HTML thoải mái không bị lỗi XML namespace
            let s = xmlStr
                .replace(/<(\/?)m:([a-zA-Z0-9]+)/gi, '<$1omml-$2')
                .replace(/<(\/?)w:[a-zA-Z0-9]+[^>]*>/gi, '')
                .replace(/m:val=/gi, 'data-val=');
            const tmp = document.createElement('div');
            tmp.innerHTML = s;

            function findDirect(node, tag) {
                for (let i = 0; i < node.children.length; i++) {
                    if (node.children[i].tagName.toLowerCase() === tag) return node.children[i];
                }
                return node.querySelector(tag);
            }

            function walk(node) {
                if (!node) return '';
                if (node.nodeType === 3) return node.nodeValue || '';
                const tag = (node.tagName || '').toLowerCase();
                if (tag === 'omml-t') return node.textContent || '';
                if (tag === 'omml-f') {
                    const num = findDirect(node, 'omml-num');
                    const den = findDirect(node, 'omml-den');
                    return '(' + walk(num) + ')/(' + walk(den) + ')';
                }
                if (tag === 'omml-ssup') {
                    return walk(findDirect(node, 'omml-e')) + toSup(walk(findDirect(node, 'omml-sup')));
                }
                if (tag === 'omml-ssub') {
                    return walk(findDirect(node, 'omml-e')) + toSub(walk(findDirect(node, 'omml-sub')));
                }
                if (tag === 'omml-ssubsup') {
                    return walk(findDirect(node, 'omml-e')) + toSub(walk(findDirect(node, 'omml-sub'))) + toSup(walk(findDirect(node, 'omml-sup')));
                }
                if (tag === 'omml-nary') {
                    const chr = node.querySelector('omml-chr');
                    const sym = (chr && chr.getAttribute('data-val')) || '∑';
                    return (sym + toSub(walk(findDirect(node, 'omml-sub'))) + toSup(walk(findDirect(node, 'omml-sup'))) + ' ' + walk(findDirect(node, 'omml-e'))).trim();
                }
                if (tag === 'omml-rad') {
                    return '√(' + walk(findDirect(node, 'omml-e')) + ')';
                }
                if (tag === 'omml-rpr' || tag === 'omml-npr' || tag === 'omml-narypr' || tag === 'omml-fpr') {
                    return '';
                }
                return Array.from(node.childNodes).map(walk).join('');
            }
            return walk(tmp).replace(/\s+/g, ' ').trim();
        } catch (err) {
            return '';
        }
    }

    function cleanWordHtml(html, keepFormulaAsUnicode) {
        let out = html.replace(/<!--\[if\s+gte\s+msEquation[^\]]*\]>([\s\S]*?)<!\[endif\]-->/gi, function(_, inner) {
            if (!keepFormulaAsUnicode) return '';
            const m = inner.match(/<m:oMathPara[\s\S]*?<\/m:oMathPara>|<m:oMath[\s\S]*?<\/m:oMath>/i);
            return m ? ' ' + ommlToUnicode(m[0]) + ' ' : '';
        });
        out = out.replace(/<!--[\s\S]*?-->/g, '');
        return out;
    }

    function normalizeHtml(rawHtml, keepFormulaAsUnicode) {
        const tmp = document.createElement('div');
        tmp.innerHTML = cleanWordHtml(rawHtml, keepFormulaAsUnicode);

        tmp.querySelectorAll('li').forEach(li => {
            const p = document.createElement('p');
            const inner = li.innerHTML
                .replace(/<\/?(p|div)[^>]*>/gi, '')
                .replace(/^[\s\u00a0•·\-–*]+/, '')
                .trim();
            p.innerHTML = '• ' + inner;
            li.parentNode.replaceChild(p, li);
        });

        const pStyle = "font-family:'Times New Roman', serif; font-size:13pt; line-height:100%; mso-line-height-rule:exactly; text-align:justify; margin:0pt; mso-para-margin:0pt; text-indent:0pt; padding:0pt;";
        tmp.querySelectorAll('p, div, h1, h2, h3, h4, h5, h6').forEach(b => {
            b.removeAttribute('class');
            b.setAttribute('style', pStyle);
            b.innerHTML = b.innerHTML
                .replace(/<span[^>]*mso-list:Ignore[^>]*>[\s\S]*?<\/span>/gi, '• ')
                .replace(/^(\s|&nbsp;|&#160;)*([•·▪\-–])(\s|&nbsp;|&#160;|\t|&emsp;|&ensp;)+/gi, '• ');
        });

        const walker = document.createTreeWalker(tmp, NodeFilter.SHOW_TEXT, null, false);
        let tNode;
        while ((tNode = walker.nextNode())) {
            tNode.nodeValue = tNode.nodeValue.replace(/[\r\n\t\xa0]+/g, ' ').replace(/ {2,}/g, ' ');
        }
        return tmp.innerHTML;
    }

    function extractFanpageText(root) {
        function walk(node, isBold) {
            if (node.nodeType === 3) {
                const txt = node.nodeValue || '';
                return isBold ? toUnicodeBold(txt) : txt;
            }
            if (node.nodeType !== 1) return '';
            const tag = node.tagName.toLowerCase();
            if (tag === 'br') return '\n';
            const style = (node.getAttribute('style') || '').toLowerCase();
            const boldHere = isBold || tag === 'b' || tag === 'strong' || tag.match(/^h[1-6]$/) || style.includes('font-weight:bold') || style.includes('font-weight:700');
            const inner = Array.from(node.childNodes).map(c => walk(c, boldHere)).join('');
            if (['p','div','li','h1','h2','h3','h4','h5','h6'].includes(tag)) {
                return inner.trim() + '\n';
            }
            return inner;
        }
        const lines = walk(root, false)
            .split('\n')
            .map(l => l.replace(/ {2,}/g, ' ').trim())
            .filter(l => l.length > 0);

        const merged = [];
        for (let i = 0; i < lines.length; i++) {
            if (/^[•·▪\-–]$/.test(lines[i]) && i + 1 < lines.length) {
                merged.push(lines[i] + ' ' + lines[i + 1]);
                i++;
            } else {
                merged.push(lines[i]);
            }
        }
        return merged.join('\n');
    }

    function formatNow() {
        const box = document.getElementById('rich-input');
        if (!box.innerText.trim() && !box.innerHTML.trim()) {
            setStatus('⚠️ Vui lòng dán nội dung vào khung trước khi bấm Chuẩn hóa.', true);
            return;
        }
        LAST_RAW_HTML = box.innerHTML;
        box.innerHTML = normalizeHtml(LAST_RAW_HTML, false);
        document.getElementById('btn-copy-word').style.display = 'inline-block';
        document.getElementById('btn-copy-fb').style.display = 'inline-block';
        setStatus('✅ Đã chuẩn hóa xong! Chọn "Copy cho Word" hoặc "Copy cho Fanpage".', false);
    }

    function copyForWord() {
        const box = document.getElementById('rich-input');
        const range = document.createRange();
        range.selectNodeContents(box);
        const sel = window.getSelection();
        sel.removeAllRanges();
        sel.addRange(range);
        document.execCommand('copy');
        sel.removeAllRanges();
        setStatus('✅ Đã copy cho Word! Nhấn Ctrl+V để dán.', false);
    }

    function copyForFanpage() {
        const tmp = document.createElement('div');
        tmp.innerHTML = normalizeHtml(LAST_RAW_HTML || document.getElementById('rich-input').innerHTML, true);
        const text = extractFanpageText(tmp);
        const ta = document.createElement('textarea');
        ta.value = text;
        document.body.appendChild(ta);
        ta.select();
        document.execCommand('copy');
        document.body.removeChild(ta);
        setStatus('✅ Đã copy cho Fanpage (in đậm Unicode, emoji màu, công thức Unicode, dòng đơn)! Nhấn Ctrl+V để dán.', false);
    }

    function clearAll() {
        document.getElementById('rich-input').innerHTML = '';
        document.getElementById('btn-copy-word').style.display = 'none';
        document.getElementById('btn-copy-fb').style.display = 'none';
        document.getElementById('status-bar').style.display = 'none';
        LAST_RAW_HTML = '';
    }
    </script>
    """
    components.html(one_step_html, height=345)

    uploaded_file = st.file_uploader(
        "📤 Tải file Word (.docx) hoặc PDF (.pdf)",
        type=["docx", "pdf"],
        key="fmt_upload"
    )

    if st.button("⚙️ Chuẩn hóa & Tạo file Word", type="primary", key="fmt_run"):
        if uploaded_file is not None:
            with st.spinner("Đang chuẩn hóa file..."):
                file_bytes = uploaded_file.read()
                base_name = uploaded_file.name.rsplit(".", 1)[0]
                if uploaded_file.name.lower().endswith(".docx"):
                    st.session_state["fmt_docx_unicode"] = format_docx_preserve_styles(file_bytes, mode="unicode")
                    st.session_state["fmt_docx_equation"] = format_docx_preserve_styles(file_bytes, mode="equation")
                    st.session_state["fmt_base_name"] = base_name
                    st.session_state["fmt_html"] = build_html_from_docx_bytes(st.session_state["fmt_docx_unicode"])
                    st.success("✅ Đã chuẩn hóa xong! Bạn có thể Copy hoặc tải 2 file Word bên dưới.")
                elif uploaded_file.name.lower().endswith(".pdf"):
                    extracted = extract_text_from_pdf(file_bytes)
                    if not extracted.strip():
                        st.warning("Không trích xuất được văn bản từ file PDF.")
                    else:
                        st.session_state["fmt_docx_unicode"] = create_formatted_docx_from_text(extracted, mode="unicode")
                        st.session_state["fmt_docx_equation"] = create_formatted_docx_from_text(extracted, mode="equation")
                        st.session_state["fmt_base_name"] = base_name
                        st.session_state["fmt_html"] = build_html_from_docx_bytes(st.session_state["fmt_docx_unicode"])
                        st.success("✅ Đã trích xuất & chuẩn hóa PDF! Bạn có thể Copy hoặc tải 2 file Word bên dưới.")
        else:
            st.warning("Vui lòng chọn file Word (.docx) hoặc PDF (.pdf) trước.")
    pasted_text = st.text_area(
        "📝 Hoặc dán nội dung vào đây để tạo 2 file Word tải về (.docx):",
        height=120,
        key="fmt_paste_to_docx"
    )
    if st.button("📥 Tạo 2 file Word từ nội dung đã dán", key="fmt_paste_btn"):
        if pasted_text.strip():
            # Ép sau dấu bullet chỉ còn đúng 1 khoảng trắng thường cho cả bản Unicode và Equation
            clean_pasted = "\n".join(
                re.sub(r'^([•·▪\-–*])[\s\t\u00a0]+', r'• ', ln.strip())
                for ln in pasted_text.splitlines()
            )
            st.session_state["fmt_docx_unicode"] = create_formatted_docx_from_text(clean_pasted, mode="unicode")
            st.session_state["fmt_docx_equation"] = create_equation_docx_from_unicode_text(clean_pasted)
            st.session_state["fmt_base_name"] = "van_ban_chuan_hoa"
            st.session_state["fmt_html"] = build_html_from_docx_bytes(st.session_state["fmt_docx_unicode"])
            st.success("✅ Đã tạo xong 2 file Word! Bấm tải về ở ngay bên dưới.")
        else:
            st.warning("Vui lòng dán nội dung vào ô trên trước.")
    if "fmt_docx_unicode" in st.session_state:
        preview_html = f"""
        <div style="border: 1px solid #ddd; border-radius: 5px; padding: 12px; background-color: #ffffff;">
            <div id="fmt-content" style="max-height: 260px; overflow-y: auto; margin-bottom: 10px; color: #000;">
                {st.session_state["fmt_html"]}
            </div>
            <button id="btn-copy-fmt" onclick="copyFormatted()" style="cursor:pointer; background-color:#16A34A; color:white; border:none; padding:7px 14px; border-radius:4px; font-size: 14px; font-weight:bold;">
                📋 Copy (Unicode)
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
            setTimeout(() => {{ btn.innerText = "📋 Copy (Unicode)"; }}, 2000);
        }}
        </script>
        """
        components.html(preview_html, height=340)

        col1, col2 = st.columns(2)
        with col1:
            st.download_button(
                label="📥 Tải file Word (Unicode)",
                data=st.session_state["fmt_docx_unicode"],
                file_name=f"{st.session_state['fmt_base_name']}_Unicode.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                use_container_width=True
            )
        with col2:
            st.download_button(
                label="📥 Tải file Word (Equation)",
                data=st.session_state["fmt_docx_equation"],
                file_name=f"{st.session_state['fmt_base_name']}_Equation.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                use_container_width=True
            )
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
