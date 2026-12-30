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
    normalized_text = unicodedata.normalize('NFD', text)
    transformed_text = "".join(char.translate(table) for char in normalized_text)
    return unicodedata.normalize('NFC', transformed_text)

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
    # \frac{a}{b} -> (a)/(b)
    while re.search(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", s):
        s = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"(\1/\2)", s)
    # \sqrt{x} -> √(x)
    s = re.sub(r"\\sqrt\{([^{}]+)\}", r"√(\1)", s)
    # \bar{x}, \hat{x}
    s = re.sub(r"\\bar\{([^{}]+)\}", lambda m: m.group(1) + "\u0304", s)
    s = re.sub(r"\\hat\{([^{}]+)\}", lambda m: m.group(1) + "\u0302", s)
    # \text{...} / \mathrm{...}
    s = re.sub(r"\\(?:text|mathrm|mathbf)\{([^{}]+)\}", r"\1", s)
    # Thay thế ký hiệu LaTeX dài trước ngắn sau
    for k in sorted(LATEX_SYMBOL_MAP.keys(), key=len, reverse=True):
        s = s.replace(k, LATEX_SYMBOL_MAP[k])
    # Chỉ số trên: ^{...} hoặc ^x
    s = re.sub(r"\^\{([^{}]+)\}", lambda m: m.group(1).translate(SUP_MAP), s)
    s = re.sub(r"\^([0-9n])", lambda m: m.group(1).translate(SUP_MAP), s)
    # Chỉ số dưới: _{...} hoặc _x
    s = re.sub(r"_\{([^{}]+)\}", lambda m: m.group(1).translate(SUB_MAP), s)
    s = re.sub(r"_([0-9aehijklmnoprstuvx])", lambda m: m.group(1).translate(SUB_MAP), s)
    # Dọn dấu ngoặc nhọn dư và khoảng trắng
    s = s.replace("{", "").replace("}", "")
    return s

# Bắt các khối LaTeX: $$...$$, [...], \(...\), $...$
LATEX_PATTERN = re.compile(r"\$\$(.+?)\$\$|\\\[(.+?)\\\]|\\\((.+?)\\\)|\$(.+?)\$", re.DOTALL)

def convert_text_latex_to_unicode(text):
    def repl(m):
        inner = next(g for g in m.groups() if g is not None)
        return _latex_inner_to_unicode(inner)
    return LATEX_PATTERN.sub(repl, text)

# XSLT tối giản từ MathML -> OMML (dùng cho Word Equation)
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
# HÀM HỖ TRỢ CHO TAB 2 (ĐỊNH DẠNG VĂN BẢN CHUẨN WORD)
# ==========================================================
def apply_standard_paragraph_format(paragraph):
    """Chuẩn: Times New Roman 13, giãn dòng đơn, canh đều 2 bên, không thụt lề kể cả bullets."""
    fmt = paragraph.paragraph_format
    fmt.line_spacing = 1.0
    fmt.space_before = Pt(0)
    fmt.space_after = Pt(0)
    fmt.left_indent = Pt(0)
    fmt.right_indent = Pt(0)
    fmt.first_line_indent = Pt(0)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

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
    """Ghi text (có thể chứa LaTeX) vào paragraph theo chế độ unicode hoặc equation."""
    if mode == "unicode":
        converted = convert_text_latex_to_unicode(text)
        r = p.add_run(converted)
        apply_standard_run_font(r, bold=bold, italic=italic, underline=underline)
        return

    # mode == "equation"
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

def build_html_from_docx_bytes(docx_bytes):
    """Tạo HTML Unicode chuẩn để xem trước và Copy giữ nguyên định dạng."""
    doc = Document(io.BytesIO(docx_bytes))
    p_style = (
        "font-family:'Times New Roman', serif; font-size:13pt; "
        "line-height:1.0; text-align:justify; margin:0; padding:0; text-indent:0;"
    )
    html_parts = []
    for p in doc.paragraphs:
        if not p.runs:
            html_parts.append(f"<p style='{p_style}'>&nbsp;</p>")
            continue
        run_html = []
        for r in p.runs:
            txt = convert_text_latex_to_unicode(r.text)
            txt = html.escape(txt).replace("\n", "<br>")
            if not txt:
                continue
            if r.bold:
                txt = f"<b>{txt}</b>"
            if r.italic:
                txt = f"<i>{txt}</i>"
            if r.underline:
                txt = f"<u>{txt}</u>"
            run_html.append(txt)
        html_parts.append(f"<p style='{p_style}'>{''.join(run_html) or '&nbsp;'}</p>")
    return "\n".join(html_parts)

def format_docx_preserve_styles(file_bytes, mode="unicode"):
    """Chuẩn hóa file .docx, giữ nguyên đậm/nghiêng/gạch chân/hoa/thường & Equation gốc."""
    doc = Document(io.BytesIO(file_bytes))

    def process_paragraph(p):
        apply_standard_paragraph_format(p)
        if not p.runs:
            return
        # Lưu thông tin từng run rồi xử lý để giữ nguyên style gốc
        run_specs = [(r.text, r.bold, r.italic, r.underline) for r in p.runs]
        has_latex = any(LATEX_PATTERN.search(t or "") for t, _, _, _ in run_specs)
        if not has_latex:
            for r in p.runs:
                apply_standard_run_font(r)
            return
        # Chỉ thay thế text của các run khi có LaTeX (không đụng tới m:oMath nếu có)
        for r in list(p.runs):
            r._element.getparent().remove(r._element)
        for t, b, it, ul in run_specs:
            _write_mixed_text_to_paragraph(p, t, mode=mode, bold=b, italic=it, underline=ul)

    for p in doc.paragraphs:
        process_paragraph(p)
    for table in doc.tables:
