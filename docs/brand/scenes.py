"""Flat illustrations, one per kind of insurance, as SVG. Rendered to PNG for the app by render_scenes.py.

Each scene is 300 x 200 with its own sky, so it works in light and dark themes alike.
"""

SKY = '<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{top}"/><stop offset="1" stop-color="{bottom}"/></linearGradient></defs><rect width="300" height="200" fill="url(#sky)"/>'
SUN = '<circle cx="{x}" cy="{y}" r="{r}" fill="#fff3c4" opacity="0.95"/><circle cx="{x}" cy="{y}" r="{halo}" fill="#fff3c4" opacity="0.25"/>'
CLOUD = '<g fill="#ffffff" opacity="{o}"><ellipse cx="{x}" cy="{y}" rx="22" ry="9"/><ellipse cx="{x2}" cy="{y2}" rx="14" ry="10"/></g>'


def svg(body):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 200">{body}</svg>'


def cloud(x, y, o=0.8):
    return CLOUD.format(x=x, y=y, x2=x + 10, y2=y - 6, o=o)


def wheat(x, base, h):
    grains = "".join(f'<ellipse cx="{x + (3 if i % 2 else -3)}" cy="{base - h + i * 6}" rx="3" ry="5" fill="#f2b632" transform="rotate({20 if i % 2 else -20} {x} {base - h + i * 6})"/>' for i in range(5))
    return f'<path d="M{x} {base}V{base - h + 6}" stroke="#c99a1e" stroke-width="2"/>{grains}'


CROP = svg(
    SKY.format(top="#ffd98a", bottom="#fff4dc")
    + SUN.format(x=230, y=58, r=24, halo=40)
    + cloud(70, 45) + cloud(160, 30, 0.6)
    + '<path d="M0 120 Q80 92 160 116 T300 108 V200 H0z" fill="#9ccc4a"/>'
    + '<path d="M0 140 Q90 118 190 140 T300 132 V200 H0z" fill="#6aa832"/>'
    + "".join(f'<path d="M{-20 + i * 40} 200 L{100 + i * 14} 140" stroke="#5a9228" stroke-width="3" opacity="0.6"/>' for i in range(9))
    + "".join(wheat(30 + i * 22, 196, 46 + (i % 3) * 6) for i in range(12))
)

COW = (
    '<g transform="translate(118 96)">'
    '<rect x="0" y="22" width="86" height="44" rx="20" fill="#ffffff" stroke="#3d2c1e" stroke-width="2.5"/>'
    '<path d="M18 26 q10 10 0 22 q-12 -6 0 -22z" fill="#3d2c1e"/><path d="M52 30 q14 4 8 18 q-14 0 -8 -18z" fill="#3d2c1e"/>'
    '<rect x="8" y="58" width="9" height="26" rx="4" fill="#ffffff" stroke="#3d2c1e" stroke-width="2.5"/>'
    '<rect x="66" y="58" width="9" height="26" rx="4" fill="#ffffff" stroke="#3d2c1e" stroke-width="2.5"/>'
    '<path d="M86 36 q14 -4 18 10" stroke="#3d2c1e" stroke-width="2.5" fill="none"/>'
    '<g transform="translate(-30 4)"><rect x="0" y="6" width="34" height="34" rx="14" fill="#ffffff" stroke="#3d2c1e" stroke-width="2.5"/>'
    '<rect x="4" y="26" width="26" height="16" rx="8" fill="#f9b8a8" stroke="#3d2c1e" stroke-width="2.5"/>'
    '<circle cx="11" cy="20" r="2.6" fill="#3d2c1e"/><circle cx="24" cy="20" r="2.6" fill="#3d2c1e"/>'
    '<path d="M4 10 q-10 -10 -4 -16 M30 10 q10 -10 4 -16" stroke="#3d2c1e" stroke-width="2.5" fill="none"/></g>'
    '</g>'
)
LIVESTOCK = svg(
    SKY.format(top="#ffc796", bottom="#fff1e2")
    + SUN.format(x=60, y=60, r=20, halo=34) + cloud(210, 40)
    + '<path d="M0 130 Q100 104 200 126 T300 118 V200 H0z" fill="#8bc34a"/>'
    + '<path d="M0 156 Q120 140 300 158 V200 H0z" fill="#6ea23a"/>'
    + "".join(f'<rect x="{12 + i * 26}" y="118" width="5" height="40" fill="#b07a45"/>' for i in range(4))
    + '<rect x="8" y="126" width="88" height="5" fill="#b07a45"/><rect x="8" y="142" width="88" height="5" fill="#b07a45"/>'
    + COW
)

HEALTH = svg(
    SKY.format(top="#ffc2cf", bottom="#fff0f3")
    + cloud(60, 40) + cloud(230, 52, 0.7)
    + '<circle cx="150" cy="110" r="70" fill="#ffffff" opacity="0.5"/>'
    + '<path d="M150 168 C 96 130 82 104 92 82 C 102 60 132 58 150 82 C 168 58 198 60 208 82 C 218 104 204 130 150 168z" fill="#f43f5e"/>'
    + '<path d="M86 112 H122 L132 92 L146 132 L158 100 L166 112 H214" stroke="#ffffff" stroke-width="6" fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
    + '<g transform="translate(222 120)"><rect x="-20" y="-20" width="40" height="40" rx="12" fill="#ffffff"/><path d="M0 -11 V11 M-11 0 H11" stroke="#22c55e" stroke-width="7" stroke-linecap="round"/></g>'
    + '<path d="M40 190 q10 -30 30 -36 q-6 24 -30 36z M60 196 q24 -16 40 -10 q-20 16 -40 10z" fill="#22c55e" opacity="0.8"/>'
)

PROPERTY = svg(
    SKY.format(top="#ffd27a", bottom="#fff6df")
    + SUN.format(x=240, y=52, r=20, halo=34) + cloud(80, 38)
    + '<path d="M0 150 Q150 128 300 150 V200 H0z" fill="#86b84a"/>'
    + '<g transform="translate(92 70)">'
      '<rect x="10" y="50" width="110" height="78" fill="#fff8ec"/>'
      '<path d="M0 56 L65 6 L130 56z" fill="#d9513b"/><path d="M0 56 L65 6 L130 56" stroke="#a63a28" stroke-width="4" fill="none" stroke-linejoin="round"/>'
      '<rect x="52" y="82" width="26" height="46" rx="4" fill="#b45309"/><circle cx="72" cy="106" r="2" fill="#ffd27a"/>'
      '<rect x="22" y="70" width="22" height="20" rx="3" fill="#7dd3fc"/><rect x="86" y="70" width="22" height="20" rx="3" fill="#7dd3fc"/>'
      '<rect x="96" y="14" width="12" height="26" fill="#a63a28"/></g>'
    + '<g transform="translate(40 108)"><rect x="-4" y="20" width="8" height="34" fill="#8b5a2b"/><circle cx="0" cy="12" r="22" fill="#4d7c0f"/><circle cx="-10" cy="2" r="14" fill="#65a30d"/></g>'
    + '<path d="M150 200 Q156 176 157 162 H173 Q174 176 180 200z" fill="#e8d5b0"/>'
)

VEHICLE = svg(
    SKY.format(top="#9fdcff", bottom="#e9f7ff")
    + SUN.format(x=56, y=52, r=18, halo=30) + cloud(200, 40) + cloud(120, 60, 0.6)
    + '<path d="M0 128 Q90 110 180 126 T300 120 V200 H0z" fill="#93c86a"/>'
    + '<rect x="0" y="160" width="300" height="40" fill="#5b6475"/>'
    + "".join(f'<rect x="{10 + i * 48}" y="178" width="26" height="4" rx="2" fill="#ffffff"/>' for i in range(7))
    + '<g transform="translate(78 92)">'
      '<rect x="40" y="18" width="62" height="46" rx="8" fill="#e11d48"/>'
      '<rect x="50" y="26" width="38" height="24" rx="4" fill="#bae6fd"/>'
      '<rect x="0" y="44" width="110" height="30" rx="10" fill="#be123c"/>'
      '<rect x="102" y="30" width="6" height="18" rx="2" fill="#374151"/>'
      '<circle cx="84" cy="74" r="24" fill="#1f2937"/><circle cx="84" cy="74" r="10" fill="#fbbf24"/>'
      '<circle cx="18" cy="80" r="14" fill="#1f2937"/><circle cx="18" cy="80" r="6" fill="#fbbf24"/></g>'
)

PERSON = '<g transform="translate({x} {y}) scale({s})"><circle cx="0" cy="0" r="14" fill="{head}"/><path d="M-22 58 q0 -36 22 -36 q22 0 22 36z" fill="{body}"/></g>'
LIFE = svg(
    SKY.format(top="#cdb8ff", bottom="#f4efff")
    + cloud(60, 36) + cloud(236, 50, 0.7)
    + '<path d="M0 156 Q150 134 300 156 V200 H0z" fill="#a78bfa" opacity="0.45"/>'
    + '<ellipse cx="150" cy="176" rx="110" ry="10" fill="#6d28d9" opacity="0.18"/>'
    + PERSON.format(x=110, y=96, s=1.25, head="#f4b183", body="#6d28d9")
    + PERSON.format(x=190, y=96, s=1.25, head="#e8a074", body="#e8553e")
    + PERSON.format(x=150, y=124, s=0.9, head="#f4b183", body="#f59e0b")
    + '<path d="M150 64 C 136 52 126 44 130 34 C 134 26 146 26 150 34 C 154 26 166 26 170 34 C 174 44 164 52 150 64z" fill="#f43f5e"/>'
)

RULES = svg(
    SKY.format(top="#b4bdff", bottom="#eef0ff")
    + cloud(70, 40) + cloud(230, 30, 0.6)
    + '<g transform="translate(150 40)"><rect x="-4" y="10" width="8" height="120" rx="3" fill="#2a3790"/>'
      '<rect x="-60" y="22" width="120" height="7" rx="3" fill="#2a3790"/><rect x="-30" y="128" width="60" height="10" rx="4" fill="#2a3790"/>'
      '<path d="M-56 29 L-76 78 H-36z M56 29 L36 78 H76z" fill="none" stroke="#2a3790" stroke-width="3"/>'
      '<path d="M-80 78 a24 12 0 0 0 48 0z M32 78 a24 12 0 0 0 48 0z" fill="#f59e2a"/><circle cx="0" cy="8" r="9" fill="#f59e2a"/></g>'
)

SCENES = {"crop": CROP, "livestock": LIVESTOCK, "health": HEALTH, "property": PROPERTY, "vehicle": VEHICLE, "life": LIFE, "rules": RULES}
# Each scene gets its own gradient id, so several can share one web page.
SCENES = {name: body.replace('id="sky"', f'id="sky-{name}"').replace("url(#sky)", f"url(#sky-{name})") for name, body in SCENES.items()}


# ---------------------------------------------------------------- pictures in place of words
def soft(top, bottom, name):
    return (f'<defs><linearGradient id="bg-{name}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{top}"/>'
            f'<stop offset="1" stop-color="{bottom}"/></linearGradient></defs><rect width="300" height="200" fill="url(#bg-{name})"/>'
            '<circle cx="250" cy="30" r="60" fill="#ffffff" opacity="0.25"/><circle cx="40" cy="190" r="50" fill="#ffffff" opacity="0.2"/>')


STEP_SPEAK = svg(
    soft("#dfe4ff", "#f3f0ff", "speak")
    + '<rect x="110" y="30" width="80" height="150" rx="16" fill="#2a3790"/><rect x="117" y="44" width="66" height="118" rx="8" fill="#ffffff"/>'
    + '<rect x="125" y="56" width="44" height="16" rx="8" fill="#e9ecfd"/><rect x="135" y="80" width="40" height="16" rx="8" fill="#ffb648"/>'
    + '<rect x="125" y="104" width="50" height="16" rx="8" fill="#e9ecfd"/>'
    + '<circle cx="150" cy="140" r="11" fill="#e8553e"/><rect x="147" y="133" width="6" height="11" rx="3" fill="#ffffff"/>'
    + '<path d="M70 80 q-14 20 0 40 M56 70 q-24 30 0 60 M230 80 q14 20 0 40 M244 70 q24 30 0 60" stroke="#6b78e5" stroke-width="5" fill="none" stroke-linecap="round"/>'
)
STEP_PHOTO = svg(
    soft("#fff0d6", "#ffe3e3", "photo")
    + '<g transform="rotate(-8 120 110)"><rect x="70" y="40" width="96" height="124" rx="8" fill="#ffffff" stroke="#e5d3b3" stroke-width="2"/>'
    + "".join(f'<rect x="84" y="{62 + i * 16}" width="{68 - (i % 2) * 20}" height="6" rx="3" fill="#d8dcef"/>' for i in range(6))
    + '</g><g transform="translate(150 86)"><rect x="0" y="12" width="96" height="66" rx="14" fill="#1f2937"/><rect x="26" y="2" width="34" height="16" rx="5" fill="#1f2937"/>'
      '<circle cx="48" cy="45" r="22" fill="#374151"/><circle cx="48" cy="45" r="14" fill="#7dd3fc"/><circle cx="54" cy="39" r="4" fill="#ffffff"/>'
      '<circle cx="82" cy="26" r="4" fill="#ffb648"/></g>'
)
STEP_CHECK = svg(
    soft("#dcf7e8", "#eef9ff", "check")
    + '<rect x="90" y="30" width="110" height="140" rx="10" fill="#ffffff" stroke="#cfe9da" stroke-width="2"/>'
    + "".join(f'<rect x="106" y="{52 + i * 18}" width="{78 - (i % 3) * 18}" height="7" rx="3.5" fill="#d8dcef"/>' for i in range(6))
    + '<circle cx="196" cy="128" r="34" fill="none" stroke="#2a3790" stroke-width="9"/><path d="M220 152 L250 182" stroke="#2a3790" stroke-width="12" stroke-linecap="round"/>'
    + '<path d="M180 128 l11 11 l20 -22" stroke="#16a34a" stroke-width="8" fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
)
STEP_DECIDE = svg(
    soft("#ffe8d6", "#fff7e8", "decide")
    + '<circle cx="132" cy="70" r="26" fill="#f4b183"/><path d="M84 176 q0 -70 48 -70 q48 0 48 70z" fill="#2a3790"/>'
    + '<rect x="150" y="112" width="70" height="56" rx="8" fill="#ffffff" stroke="#e5d3b3" stroke-width="2"/>'
    + '<circle cx="212" cy="112" r="24" fill="#16a34a"/><path d="M200 112 l9 9 l15 -17" stroke="#ffffff" stroke-width="6" fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
)
LIBRARY = svg(
    soft("#e3e7ff", "#fff1dc", "library")
    + "".join(f'<rect x="{60 + i * 30}" y="{60 - (i % 2) * 14}" width="24" height="{120 + (i % 2) * 14}" rx="4" fill="{c}"/>'
              f'<rect x="{64 + i * 30}" y="{76 - (i % 2) * 14}" width="16" height="4" rx="2" fill="#ffffff" opacity="0.7"/>'
              for i, c in enumerate(["#2a3790", "#e8553e", "#f59e2a", "#16a34a", "#7c3aed", "#0ea5e9"]))
    + '<rect x="40" y="178" width="220" height="8" rx="4" fill="#8b5a2b"/>'
)
UMBRELLA = svg(
    soft("#d9f0e3", "#eef6ff", "umbrella")
    + '<path d="M60 96 Q150 10 240 96 Q225 84 210 96 Q195 84 180 96 Q165 84 150 96 Q135 84 120 96 Q105 84 90 96 Q75 84 60 96z" fill="#426734"/>'
    + '<path d="M150 30 V58" stroke="#426734" stroke-width="4"/><path d="M150 96 V160 q0 14 -14 12" stroke="#1f2937" stroke-width="5" fill="none" stroke-linecap="round"/>'
    + PERSON.format(x=112, y=118, s=1.0, head="#f4b183", body="#e8553e")
    + PERSON.format(x=190, y=118, s=1.0, head="#e8a074", body="#2a3790")
    + PERSON.format(x=150, y=140, s=0.7, head="#f4b183", body="#f59e0b")
    + '<path d="M30 40 l4 10 M60 24 l4 10 M250 30 l4 10 M270 60 l4 10 M40 80 l4 10" stroke="#7dd3fc" stroke-width="3" stroke-linecap="round"/>'
)

SCENES.update({"step-speak": STEP_SPEAK, "step-photo": STEP_PHOTO, "step-check": STEP_CHECK, "step-decide": STEP_DECIDE,
               "library": LIBRARY, "umbrella": UMBRELLA})
