"""Chart details pptxgenjs can't write: 95% interval bars on the Q2 charts, no monthly ticks.

Run: python src/finish_slides.py <deck.pptx>
"""

import json
import pathlib
import re
import sys
import zipfile

path = sys.argv[1]
Q2 = json.loads((pathlib.Path(__file__).resolve().parents[1] / "presentation/slide_data.json").read_text())["q2"]


def err_bars(first: str) -> str:
    lags = next(v for v in Q2.values() if abs(v["1"]["b"] - float(first)) < 0.006)  # which driver's chart
    lit = lambda vals: f'<c:numLit><c:formatCode>General</c:formatCode><c:ptCount val="{len(vals)}"/>' + "".join(
        f'<c:pt idx="{i}"><c:v>{v:.3f}</c:v></c:pt>' for i, v in enumerate(vals)) + "</c:numLit>"
    up, down = [v["hi"] - v["b"] for v in lags.values()], [v["b"] - v["lo"] for v in lags.values()]
    return ('<c:errBars><c:errDir val="y"/><c:errBarType val="both"/><c:errValType val="cust"/><c:noEndCap val="1"/>'
            f"<c:plus>{lit(up)}</c:plus><c:minus>{lit(down)}</c:minus>"
            '<c:spPr><a:ln w="28575" cap="rnd"><a:solidFill><a:schemeClr val="accent1"/></a:solidFill></a:ln></c:spPr></c:errBars>')


with zipfile.ZipFile(path) as z:
    parts = [(i.filename, z.read(i)) for i in z.infolist()]
n_err = n_year = 0
with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
    for name, data in parts:
        if re.fullmatch(r"ppt/charts/chart\d+\.xml", name):
            x = data.decode()
            if "<c:v>Estimate</c:v>" in x:
                first = re.search(r"<c:val>.*?<c:v>(.*?)</c:v>", x, re.S).group(1)
                x, k = re.subn(r"<c:cat>", err_bars(first) + "<c:cat>", x, count=1)
                n_err += k
            elif "<c:v>Jan 2021</c:v>" in x:  # monthly chart: no tick for every month
                cat = re.search(r"<c:catAx>.*?</c:catAx>", x, re.S).group(0)
                new = re.sub(r"<c:tick(Lbl|Mark)Skip [^>]*/>", "", cat).replace('<c:majorTickMark val="out"/>', '<c:majorTickMark val="none"/>')
                x = x.replace(cat, new)
                n_year += 'majorTickMark val="none"' in new
            data = x.encode()
        z.writestr(name, data)
assert (n_err, n_year) == (2, 3), (n_err, n_year)
