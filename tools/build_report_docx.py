"""Build the Word version of the final report from docs/report/FINAL_REPORT.md.

    python tools/render_mermaid.py          # once, or after a diagram changes
    python tools/build_report_docx.py       # -> docs/report/HermesQA_Final_Report.docx

What it does on top of pandoc:
  - cover page with a table of personal details (editable in Word) and no page number;
  - Word table of contents (levels 1-2) and the list of figures;
  - every Mermaid block replaced by its rendered PNG (figNN_*.png in docs/report/figures);
  - images sized to fit A4 (max 15.9 cm wide, 21 cm high), centred, captions centred;
  - each chapter (level-1 heading) starts on a new page; page numbers in the footer;
  - tables with borders.
If Microsoft Word is available (Windows), it is used to update the table of contents.
"""
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[1]
REP = ROOT / "docs" / "report"
SRC = REP / "FINAL_REPORT.md"
FIG = REP / "figures"
OUT = REP / "HermesQA_Final_Report.docx"

MAX_W_CM, MAX_H_CM = 15.9, 21.0
PAGE_BREAK = '\n```{=openxml}\n<w:p><w:r><w:br w:type="page"/></w:r></w:p>\n```\n'


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def run(text, size=None, bold=False, italic=False):
    rpr = ("<w:b/>" if bold else "") + ("<w:i/>" if italic else "") + (f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>' if size else "")
    return f'<w:r><w:rPr>{rpr}</w:rPr><w:t xml:space="preserve">{esc(text)}</w:t></w:r>'


def para(text, size=None, bold=False, italic=False, center=True, before=0, after=120):
    jc = '<w:jc w:val="center"/>' if center else ""
    return f'<w:p><w:pPr><w:spacing w:before="{before}" w:after="{after}"/>{jc}</w:pPr>{run(text, size, bold, italic)}</w:p>'


def cover(fields: dict[str, str], title: str) -> str:
    rows = "".join(
        '<w:tr>'
        f'<w:tc><w:tcPr><w:tcW w:w="3000" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="EAF0F7"/></w:tcPr>{para(k, 24, bold=True, center=False, after=60, before=60)}</w:tc>'
        f'<w:tc><w:tcPr><w:tcW w:w="5500" w:type="dxa"/></w:tcPr>{para(v, 24, center=False, after=60, before=60)}</w:tc>'
        '</w:tr>' for k, v in fields.items())
    border = '<w:{0} w:val="single" w:sz="6" w:space="0" w:color="7F8FA6"/>'
    borders = "".join(border.format(s) for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
    table = (f'<w:tbl><w:tblPr><w:tblW w:w="8500" w:type="dxa"/><w:jc w:val="center"/><w:tblBorders>{borders}</w:tblBorders>'
             f'<w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid><w:gridCol w:w="3000"/><w:gridCol w:w="5500"/></w:tblGrid>{rows}</w:tbl>')
    xml = (para("UNIVERSITY OF GREENWICH", 28, bold=True, before=1200)
           + para("COMP1682 – Final Year Project", 26)
           + para("FINAL REPORT", 36, bold=True, before=1400, after=400)
           + para(title, 32, bold=True, after=1600)
           + table)
    return "\n```{=openxml}\n" + xml + "\n```\n"


TOC = ('\n```{=openxml}\n'
       '<w:p><w:pPr><w:pStyle w:val="TOCHeading"/></w:pPr><w:r><w:t>Table of Contents</w:t></w:r></w:p>'
       '<w:p><w:r><w:fldChar w:fldCharType="begin" w:dirty="true"/></w:r>'
       '<w:r><w:instrText xml:space="preserve"> TOC \\o "1-2" \\h \\z \\u </w:instrText></w:r>'
       '<w:r><w:fldChar w:fldCharType="separate"/></w:r>'
       '<w:r><w:t>Right-click here and choose Update Field to build the table of contents.</w:t></w:r>'
       '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>\n```\n')


def figure_file(num: int) -> pathlib.Path:
    hits = sorted(FIG.glob(f"fig{num:02d}_*.png"))
    if not hits:
        sys.exit(f"no PNG for Figure {num}; run tools/render_mermaid.py")
    return hits[0]


def sized(path: pathlib.Path) -> str:
    w, h = Image.open(path).size
    width = min(MAX_W_CM, MAX_H_CM * w / h)
    return f"{{width={width:.2f}cm}}"


def prepare(md: str) -> str:
    # 1. front matter -> cover, TOC, list of figures
    title = re.search(r"^\*\*Title:\*\*\s*(.+)$", md, re.M).group(1).strip()
    fields = {}
    for key, label in (("Student name", "Student name"), ("Student ID", "Student ID"), ("Instructor", "Supervisor"),
                       ("Submission date", "Submission date"), ("Source code", "Source code (GitHub)"),
                       ("Demonstration video", "Demonstration video")):
        m = re.search(rf"^\*\*{key}:\*\*\s*(.+)$", md, re.M)
        fields[label] = m.group(1).strip() if m else ""
    figs = re.search(r"## TABLE OF FIGURES\n\n(.*?)\n\n(?:---|## )", md, re.S).group(1)
    figs = re.sub(r" \(`[^`]*`\)", "", figs)            # drop source paths from the list
    abbr = re.search(r"## LIST OF ABBREVIATIONS\n\n(.*?)\n\n---", md, re.S)
    body = md[md.index("# I. Abstract"):]
    head = (cover(fields, title) + PAGE_BREAK + TOC + PAGE_BREAK
            + "# List of Figures {.unnumbered}\n\n" + figs + "\n")
    if abbr:
        head += PAGE_BREAK + "# List of Abbreviations {.unnumbered}\n\n" + abbr.group(1) + "\n"

    # 2. Mermaid blocks -> rendered images
    def mermaid(m):
        cap = re.search(r"^\*Figure (\d+):", body[m.end():], re.M)
        f = figure_file(int(cap.group(1)))
        return f"![]({f.relative_to(REP).as_posix()}){sized(f)}\n"
    body = re.sub(r"```mermaid\n.*?```\n", mermaid, body, flags=re.S)

    # 3. size every other image
    def image(m):
        if m.group(3):
            return m.group(0)
        f = (REP / m.group(2)).resolve()
        return f"![]({m.group(2)}){sized(f)}"
    body = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)(\{[^}]*\})?", image, body)

    # 4. no horizontal rules; each chapter on a new page
    body = re.sub(r"^---\s*$", "", body, flags=re.M)
    body = re.sub(r"\n# (?!I\. Abstract)", PAGE_BREAK + "\n# ", body)
    return head + PAGE_BREAK + body


FOOTER = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
          '<w:p><w:pPr><w:jc w:val="center"/></w:pPr>'
          '<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
          '<w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>1</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>'
          '</w:p></w:ftr>')
TABLE_BORDERS = ('<w:tblBorders>' + "".join(
    f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="A0A7B4"/>' for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
    + '</w:tblBorders>')


def reference_docx(path: pathlib.Path) -> None:
    raw = subprocess.run(["pandoc", "--print-default-data-file", "reference.docx"], capture_output=True, check=True).stdout
    path.write_bytes(raw)
    with zipfile.ZipFile(path) as z:
        files = {n: z.read(n) for n in z.namelist()}
    s = files["word/styles.xml"].decode("utf-8")
    s = re.sub(r'<w:rFonts w:asciiTheme="minorHAnsi"[^>]*/>',
               '<w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:eastAsia="Calibri" w:cs="Calibri"/>', s, count=1)
    s = s.replace('<w:sz w:val="24" />\n        <w:szCs w:val="24" />', '<w:sz w:val="22" />\n        <w:szCs w:val="22" />', 1)
    s = s.replace('<w:spacing w:before="180" w:after="180" />', '<w:spacing w:before="0" w:after="140" w:line="264" w:lineRule="auto" />', 1)
    s = re.sub(r'(<w:style [^>]*w:styleId="Table">.*?<w:tblInd w:w="0" w:type="dxa" />)', r'\1' + TABLE_BORDERS, s, count=1, flags=re.S)
    files["word/styles.xml"] = s.encode("utf-8")

    d = files["word/document.xml"].decode("utf-8")
    sect = ('<w:sectPr><w:footerReference w:type="default" r:id="rIdFooter1"/>'
            '<w:pgSz w:w="11906" w:h="16838"/>'
            '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="708" w:footer="708" w:gutter="0"/>'
            '<w:titlePg/></w:sectPr>')
    d = re.sub(r"<w:sectPr>.*?</w:sectPr>", sect, d, flags=re.S)
    files["word/document.xml"] = d.encode("utf-8")
    files["word/footer1.xml"] = FOOTER.encode("utf-8")
    rels = files["word/_rels/document.xml.rels"].decode("utf-8")
    rels = rels.replace("</Relationships>",
                        '<Relationship Id="rIdFooter1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/></Relationships>')
    files["word/_rels/document.xml.rels"] = rels.encode("utf-8")
    ct = files["[Content_Types].xml"].decode("utf-8")
    ct = ct.replace("</Types>", '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/></Types>')
    files["[Content_Types].xml"] = ct.encode("utf-8")
    st = files["word/settings.xml"].decode("utf-8")
    if "updateFields" not in st:
        st = re.sub(r"(<w:settings[^>]*>)", r'\1<w:updateFields w:val="true"/>', st, count=1)
    files["word/settings.xml"] = st.encode("utf-8")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n, b in files.items():
            z.writestr(n, b)


def _add_ppr(p: str, props: str) -> str:
    """Add paragraph properties after any pStyle (schema order: pStyle, keepNext, ..., jc)."""
    if "<w:pPr>" in p:
        m = re.search(r"<w:pPr>(<w:pStyle [^>]*/>)?", p)
        return p[:m.end()] + props + p[m.end():]
    return re.sub(r"^(<w:p(?: [^>]*)?>)", r"\1<w:pPr>" + props + "</w:pPr>", p, count=1)


def _table(m) -> str:
    """Body tables: full page width, 9.5 pt text. The cover table (fixed dxa width) is left alone."""
    t = m.group(0)
    if 'w:type="dxa"/><w:jc w:val="center"/>' in t[:300]:
        return t
    t = re.sub(r"<w:tblW [^>]*/>", '<w:tblW w:w="5000" w:type="pct"/>', t, count=1)
    t = t.replace("<w:rPr>", '<w:rPr><w:sz w:val="19"/><w:szCs w:val="19"/>')
    t = re.sub(r"<w:r>(?!<w:rPr>)", '<w:r><w:rPr><w:sz w:val="19"/><w:szCs w:val="19"/></w:rPr>', t)
    return t


def postprocess(path: pathlib.Path) -> None:
    """Centre images (kept with their caption) and captions; size body tables."""
    with zipfile.ZipFile(path) as z:
        files = {n: z.read(n) for n in z.namelist()}
    d = files["word/document.xml"].decode("utf-8")

    def centre(m):
        p = m.group(0)
        if "<w:numPr>" in p or "<w:jc " in p:          # list items (e.g. the list of figures) stay as they are
            return p
        text = "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", p))
        if "<w:drawing>" in p and not text.strip():
            return _add_ppr(p, '<w:keepNext/><w:jc w:val="center"/>')
        if re.match(r"Figure \d+:", text):
            return _add_ppr(p, '<w:jc w:val="center"/>')
        return p
    d = re.sub(r"<w:p(?: [^>]*)?>.*?</w:p>", centre, d, flags=re.S)
    d = re.sub(r"<w:tbl>.*?</w:tbl>", _table, d, flags=re.S)
    # code listings (Appendix F, Appendix A): 8 pt so that long lines wrap less
    d = re.sub(r'<w:p><w:pPr><w:pStyle w:val="SourceCode" ?/>.*?</w:p>',
               lambda m: m.group(0).replace("<w:rPr>", '<w:rPr><w:sz w:val="16"/><w:szCs w:val="16"/>')
               .replace("<w:r><w:t", '<w:r><w:rPr><w:sz w:val="16"/><w:szCs w:val="16"/></w:rPr><w:t'), d, flags=re.S)
    files["word/document.xml"] = d.encode("utf-8")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n, b in files.items():
            z.writestr(n, b)


def update_fields_with_word(path: pathlib.Path) -> bool:
    if sys.platform != "win32":
        return False
    # DisplayAlerts=0 and an explicit read-write Open: otherwise a hidden "update fields?" prompt can
    # swallow the update and the saved table of contents stays stale.
    ps = (f"$w = New-Object -ComObject Word.Application; $w.Visible = $false; $w.DisplayAlerts = 0; "
          f"try {{ $d = $w.Documents.Open('{path}', $false, $false); "
          f"foreach ($t in $d.TablesOfContents) {{ $t.Update() }}; $d.Save(); $d.Close() }} finally {{ $w.Quit() }}")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=300)
    return r.returncode == 0


def main() -> None:
    md = prepare(SRC.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        (tmp / "report.md").write_text(md, encoding="utf-8")
        ref = tmp / "reference.docx"
        reference_docx(ref)
        out = tmp / "out.docx"
        subprocess.run(["pandoc", str(tmp / "report.md"), "-f", "markdown-implicit_figures", "-o", str(out),
                        f"--reference-doc={ref}", f"--resource-path={REP}"], check=True)
        postprocess(out)
        shutil.copy(out, OUT)
    ok = update_fields_with_word(OUT)
    print(f"{OUT.relative_to(ROOT)}  (table of contents {'updated by Word' if ok else 'updates when opened in Word'})")


if __name__ == "__main__":
    main()
