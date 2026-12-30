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
# HÀM HỖ TRỢ CHO TAB 2 (ĐỊNH DẠNG VĂN BẢN CHUẨN WORD)
# ==========================================================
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
    """Tách **đậm**, *nghiêng*, __gạch chân__ thành list (segment, bold, italic, underline)."""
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
    """Tạo HTML Unicode chuẩn: giãn dòng đơn, không cách đoạn (mso-para-margin:0pt), giữ màu emoji."""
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
    """Chuẩn hóa file .docx, giữ nguyên đậm/nghiêng/gạch chân/hoa/thường & Equation gốc."""
    doc = Document(io.BytesIO(file_bytes))

    def process_paragraph(p):
        apply_standard_paragraph_format(p)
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


def create_formatted_docx_from_text(text, mode="unicode"):
    """Tạo file .docx từ text dán trực tiếp hoặc trích từ PDF (tự xử lý **đậm**, *nghiêng*, __gạch chân__)."""
    doc = Document()
    for line in text.splitlines():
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

    direct_text = st.text_area(
        "✏️ Hoặc nhập / dán trực tiếp văn bản (hỗ trợ **đậm**, *nghiêng*, __gạch chân__, ký hiệu & mã LaTeX $...$)",
        height=200,
        placeholder="Ví dụ: Giá trị p < 0.05, công thức $\\bar{X} = \\frac{1}{n}\\sum x_i$, $H_0: \\mu_1 = \\mu_2$...",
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
        elif direct_text.strip():
            docx_unicode = create_formatted_docx_from_text(direct_text, mode="unicode")
            docx_equation = create_formatted_docx_from_text(direct_text, mode="equation")
            st.success("Đã định dạng văn bản và tạo đủ 2 phiên bản (Unicode & Equation).")
        else:
            st.warning("Vui lòng tải file Word/PDF hoặc nhập/dán văn bản trước khi nhấn nút.")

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
