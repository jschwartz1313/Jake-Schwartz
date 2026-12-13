"""Accessible static version of the alert allocation chart."""


def graphic(rows):
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 860 600" width="860" height="600" role="img" aria-labelledby="title desc">',
        '<title id="title">PJM alert allocation across three summers</title>',
        '<desc id="desc">At eight alerts per summer pacing caught eleven of fifteen peak hours. At twelve it tied monthly and made one extra false call.</desc>',
        '<rect width="860" height="600" fill="#faf9f4"/>',
        '<g font-family="Arial, sans-serif" fill="#172f3a">',
    ]

    def label(x, y, value, size=17, weight=400, color="#172f3a"):
        parts.append(
            f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{color}">{value}</text>'
        )

    label(
        28,
        34,
        "PJM    /    2024–2026     •     THREE SUMMERS, 15 PEAK HOURS",
        14,
        700,
        "#007369",
    )
    label(28, 77, "What did each alert budget buy?", 34, 700)
    label(28, 111, "Each block represents one slot. Counts combine three summers.", 18)
    colors = ["#007369", "#c46829", "#c4cdcc"]
    for x, t in zip([28, 105, 612, 692, 774], ["Cap", "Rule", "Hits", "False", "Idle"]):
        label(x, 157, t, 16, 700)
    for i, r in enumerate(rows):
        y = 193 + 36 * i + 15 * (i // 3)
        if i % 3 == 0:
            parts.append(f'<path d="M28 {y - 25}h800" stroke="#bcc9c7"/>')
            label(28, y, r["budget"], 19, 700)
        label(105, y, r["rule"].title())
        x = 207
        for k, c, col in zip(
            ["hits", "false_calls", "unused"], colors, [616, 698, 780]
        ):
            label(col, y, r[k], 18, 700)
            for _ in range(r[k]):
                parts.append(
                    f'<rect x="{x}" y="{y - 14}" width="9" height="16" rx="2" fill="{c}"/>'
                )
                x += 11
    label(
        28,
        558,
        "At eight, pacing beat monthly by one hour. All of that edge came in 2026.",
        18,
        700,
    )
    label(
        28,
        584,
        "Source  ·  U.S. EIA-930 (Dec 2026) and PJM 5CP   /   Noon ET replay, availability assumed",
        14,
    )
    return "\n".join(parts + ["</g></svg>", ""])
