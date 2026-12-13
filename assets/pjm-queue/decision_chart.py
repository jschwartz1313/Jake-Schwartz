"""Draw a self-contained, accessible SVG from the matched five-year summary."""

from math import ceil, isclose
from xml.etree import ElementTree as ET


def write_chart(path, summaries):
    """Render the fixed 2018–20 comparison. Never silently omit uncertain cases."""
    cuts = (10, 25, 50, 100)
    rows = {(r["cutoff_mw"], r["band"]): r for r in summaries
            if r["period"] == "2018-2020" and r["horizon"] == 5}
    total = rows[50, "all"]
    for cut in cuts:
        low, high = rows[cut, "below"], rows[cut, "at_or_above"]
        if low["ambiguous"] or high["ambiguous"]:
            raise ValueError("Chart requires complete outcomes. Show bounds for ambiguous cases.")
        for field in ("requests", "timely", "proposed_mw", "timely_mw"):
            if not isclose(low[field] + high[field], total[field], abs_tol=1e-6):
                raise ValueError(f"Inconsistent {field} across size bands at {cut} MW")

    ink, muted, blue, teal = "#122f43", "#415d6d", "#225c80", "#006c63"
    line, pale = "#c7d9df", "#eaf2f5"
    svg = ET.Element("svg", {
        "xmlns": "http://www.w3.org/2000/svg", "viewBox": "0 0 1152 804",
        "width": "1152", "height": "804", "role": "img",
        "aria-labelledby": "title desc", "lang": "en",
        "font-family": "Arial, Helvetica, sans-serif",
        "style": "font-variant-numeric:tabular-nums",
    })
    ET.SubElement(svg, "title", id="title").text = (
        "Standalone PJM battery requests entering in 2018–2020. "
        "Commercial operation confirmed within five years, by count and proposed MW."
    )
    description = ET.SubElement(svg, "desc", id="desc")
    alt = []

    def rect(x, y, width, height, fill):
        ET.SubElement(svg, "rect", x=str(x), y=str(y), width=f"{width:.2f}",
                      height=str(height), fill=fill)

    def label(x, y, words, size=18, color=ink, bold=False, anchor="start", serif=False):
        attrs = {"x": str(x), "y": str(y), "font-size": str(size), "fill": color,
                 "text-anchor": anchor, "font-weight": "700" if bold else "400"}
        if serif:
            attrs["font-family"] = "Georgia, serif"
        ET.SubElement(svg, "text", attrs).text = words

    def rates(r):
        return 100 * r["timely"] / r["requests"], 100 * r["timely_mw"] / r["proposed_mw"]

    def fractions(r):
        return (f'{r["timely"]:,} / {r["requests"]:,}',
                f'{r["timely_mw"]:,.2f} / {r["proposed_mw"]:,.2f}')

    rect(0, 0, 1152, 804, "#ffffff")
    rect(0, 0, 1152, 6, teal)
    label(44, 44, "PJM   /   STANDALONE BATTERIES", 16, teal, True)
    label(1108, 44, "2018–2020 ENTRIES   ·   THROUGH DEC 2025", 16, muted, True, "end")
    label(44, 102, "Which requests reached operation within five years?", 36, bold=True, serif=True)
    label(44, 141, "The first bar counts requests in commercial operation. The second weights each request by its proposed MW.", 20, muted)

    # Both bars share a zero baseline and the same percentage scale.
    scale = max(0.5, ceil(max(rates(total)) * 2) / 2)
    for tick in range(6):
        x = 220 + tick * 102
        rect(x, 179, 1, 115, line)
        label(x, 319, f"{scale * tick / 5:g}%", 16, muted, anchor="middle")
    for i, (name, color) in enumerate((("Requests", blue), ("Proposed MW", teal))):
        y = 207 + i * 60
        value, fraction = rates(total)[i], fractions(total)[i]
        label(44, y + 7, name, 21, color, True)
        rect(220, y - 13, 510 * value / scale, 26, color)
        label(871, y + 9, f"{value:.2f}%", 28, color, True, "end")
        label(1108, y + 7, fraction, 20, ink, anchor="end")
        alt.append(f"{name} totaled {fraction}, or {value:.2f}%.")
    rect(44, 348, 1064, 1, line)

    first = next((c for c in cuts if not rows[c, "at_or_above"]["timely"]), None)
    title = (f'All {total["timely"]} timely requests were below {first} MW'
             if first and total["timely"] else "How the comparison changes with the size cutoff")
    label(44, 393, title, 30, bold=True, serif=True)
    label(44, 426, "Each row splits the same cohort at a different cutoff. Every fraction shows timely entries divided by the group total.", 18, muted)
    label(359, 472, "BELOW CUTOFF", 16, muted, True, "middle")
    label(864, 472, "AT OR ABOVE CUTOFF", 16, muted, True, "middle")
    label(44, 505, "Cutoff", 17, muted, True)
    for offset in (0, 504):
        label(158 + offset, 505, "Requests", 17, blue, True)
        label(379 + offset, 505, "Proposed MW", 17, teal, True)
    for i, cut in enumerate(cuts):
        top = 518 + 41 * i
        if cut == 50:
            rect(32, top, 1088, 41, pale)
        rect(32, top, 1088, 1, line)
        label(44, top + 27, f"{cut} MW", 18, bold=True)
        for offset, band in ((0, "below"), (504, "at_or_above")):
            row = rows[cut, band]
            count, mw = fractions(row)
            nr, mr = rates(row)
            label(offset + 158, top + 27, count)
            label(offset + 339, top + 27, f"{nr:.2f}%", 17, blue, True, "end")
            label(offset + 379, top + 27, mw)
            label(offset + 604, top + 27, f"{mr:.2f}%", 17, teal, True, "end")
            group = "Below" if not offset else "At or above"
            alt.append(f"{group} {cut} MW, {count} requests and {mw} proposed MW reached operation within five years.")
    rect(32, 682, 1088, 1, line)
    rect(632, 453, 1, 230, line)
    label(44, 720, "Check project milestones before including large requests in a near-term capacity plan.", 21, ink, True)
    caution = "These historical shares do not predict future outcomes. Installed capacity can differ from proposed MW."
    label(44, 750, caution, 17, muted)
    label(44, 781, "Adapted from Lawrence Berkeley National Laboratory and GridTracker, Queued Up 2026   ·   emp.lbl.gov/queues   ·   CC BY 4.0", 15, muted)
    description.text = " ".join(alt + [caution])
    ET.SubElement(svg, "metadata").text = (
        "Data from https://emp.lbl.gov/queues under https://creativecommons.org/licenses/by/4.0/. "
        "Requests filtered to PJM standalone batteries, grouped by size, and scored at five years."
    )
    ET.indent(svg)
    ET.ElementTree(svg).write(path, encoding="utf-8", xml_declaration=True)
