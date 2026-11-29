"""Render the Mermaid diagrams of docs/report/FINAL_REPORT.md to PNG with headless Edge (or Chrome).

Each ```mermaid block is matched to the "*Figure N: ...*" caption that follows it and written to
docs/report/figures/figNN_mermaid.png (2x scale, white margins cropped). Needs Pillow and internet
access for the Mermaid script (jsdelivr).

    python tools/render_mermaid.py            # all diagrams
    python tools/render_mermaid.py 1 12 13    # only these figure numbers
"""
import pathlib
import re
import subprocess
import sys
import tempfile
from html import escape

from PIL import Image, ImageChops

ROOT = pathlib.Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "report" / "FINAL_REPORT.md"
OUT = ROOT / "docs" / "report" / "figures"
BROWSERS = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe"]

PAGE = """<!doctype html><html><head><meta charset="utf-8">
<style>body{{margin:0;background:#fff;font-family:Arial}} #d{{padding:16px}}</style>
<script src="https://cdn.jsdelivr.net/npm/mermaid@10.9.1/dist/mermaid.min.js"></script></head>
<body><div id="d"><pre class="mermaid">{code}</pre></div>
<script>mermaid.initialize({{startOnLoad:true,theme:'neutral',flowchart:{{useMaxWidth:true,htmlLabels:true}}}});</script>
</body></html>"""


def diagrams(text: str) -> list[tuple[int, str]]:
    """(figure number, mermaid code) for every block, using the first caption after the block."""
    out = []
    for m in re.finditer(r"```mermaid\n(.*?)```", text, re.S):
        cap = re.search(r"^\*Figure (\d+):", text[m.end():], re.M)
        out.append((int(cap.group(1)), m.group(1)))
    return out


def out_path(num: int) -> pathlib.Path:
    return OUT / f"fig{num:02d}_mermaid.png"


def render(num: int, code: str, browser: str, tmp: pathlib.Path) -> pathlib.Path:
    html = tmp / f"fig{num}.html"
    # escape: "<<protocol>>" in a class diagram would otherwise be parsed as an HTML tag
    html.write_text(PAGE.format(code=escape(code)), encoding="utf-8")
    png = out_path(num)
    subprocess.run([browser, "--headless", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2",
                    f"--screenshot={png}", "--window-size=1400,2600", "--virtual-time-budget=15000",
                    html.as_uri()], capture_output=True, timeout=180)
    im = Image.open(png).convert("RGB")
    box = ImageChops.difference(im, Image.new("RGB", im.size, (255, 255, 255))).getbbox()
    if box:
        im = im.crop((max(box[0] - 20, 0), max(box[1] - 20, 0), min(box[2] + 20, im.width), min(box[3] + 20, im.height)))
    im.save(png)
    return png


def main() -> None:
    browser = next((b for b in BROWSERS if pathlib.Path(b).exists()), None)
    if not browser:
        sys.exit("Edge or Chrome not found")
    wanted = {int(a) for a in sys.argv[1:]}
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for num, code in diagrams(REPORT.read_text(encoding="utf-8")):
            if wanted and num not in wanted:
                continue
            png = render(num, code, browser, pathlib.Path(tmp))
            print(f"Figure {num}: {png.relative_to(ROOT)} {Image.open(png).size}")


if __name__ == "__main__":
    main()
