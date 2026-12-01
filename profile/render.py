#!/usr/bin/env python3
"""
profile/render.py — animated SVG cards for a GitHub profile README.

Writes every card into profile/cards/.  Run from anywhere:

    GITHUB_TOKEN=... python profile/render.py           # live data
    STATIC=1 python profile/render.py                   # final frame, no animation
    OFFLINE=1 python profile/render.py                  # skip network, sample data
    python profile/render.py --readme                   # also regenerate README.md

Everything works inside GitHub's image sandbox: no JavaScript, one inline
<style> block (CSS keyframes) plus SMIL, fonts subset per card and embedded as
base64 WOFF, text measured from the font's hmtx table.

Only dependencies: fonttools, pillow.
"""
from __future__ import annotations

import base64
import datetime as dt
import io
import json
import math
import os
import random
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CARDS = ROOT / "cards"
FONT_DIR = ROOT / "fonts"
REPO = ROOT.parent
STATIC = os.environ.get("STATIC") == "1"
OFFLINE = os.environ.get("OFFLINE") == "1"
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
try:                                     # count days in your timezone, like GitHub's calendar does
    from zoneinfo import ZoneInfo
    TODAY = dt.datetime.now(ZoneInfo(os.environ.get("PROFILE_TZ", "Asia/Kolkata"))).date()
except Exception:                        # noqa: BLE001
    TODAY = dt.date.today()

# ════════════════════════════════════════════════════════════════════════════
#  YOUR DETAILS — edit this block. Anything marked TODO is a placeholder.
# ════════════════════════════════════════════════════════════════════════════
PROFILE = {
    "name": "Mandeep Singh",
    # In the Action this is filled from the repo owner automatically.
    "username": os.environ.get("GH_USER") or os.environ.get("GITHUB_REPOSITORY_OWNER") or "mandeepaps",
    "roles": [                                   # typewriter, 4 lines  — TODO confirm
        "Full-stack web developer",
        "Chrome extension builder",
        "Data wrangler & automator",
        "Designer who ships code",
    ],
    "location": "Mohali, Punjab, India",
    "work": [                                    # (designation, companies) — shown in the header
        ("Head of Operations", "FinnishLine · Sabar Social"),
        ("Founder", "Elfix.in"),
    ],
    "learning": "Three.js, WebRTC & system design",  # TODO
    "status": "shipping chrome extensions",
    "email": "hey@itsmandeep.in",
    "website": "https://itsmandeep.in",
    # 8 logos orbiting the avatar (simple-icons slugs from icons.json)
    "orbit": ["python", "javascript", "react", "nodedotjs", "figma", "git", "tailwindcss", "supabase"],
    # 3 rings × 12 tools
    "stack": [
        ("LANGUAGES", "#FF8A3D", ["python", "javascript", "typescript", "html5", "css", "cplusplus",
                                  "openjdk", "php", "gnubash", "sqlite", "json", "markdown"]),
        ("FRAMEWORKS & WEB", "#FFD45C", ["react", "nextdotjs", "nodedotjs", "express", "tailwindcss", "vite",
                                         "threedotjs", "greensock", "socketdotio", "webrtc", "mediapipe", "framer"]),
        ("DATA, CLOUD & TOOLS", "#8FD694", ["pandas", "numpy", "jupyter", "mongodb", "postgresql", "supabase",
                                            "firebase", "cloudflare", "vercel", "git", "docker", "figma"]),
    ],
    # About-as-chat: 4 question/answer pairs
    "chat": [
        ("hey — who's this?",
         "Mandeep Singh. I build web apps, Chrome extensions and data tools from Mohali, Punjab."),
        ("what are you building right now?",
         "Chaupal Chess — a 2–4 player multiplayer chess game with bots and online rooms."),
        ("favourite kind of problem?",
         "Messy data. Turning a hundred loose CSV exports into one clean, structured database."),
        ("how do I reach you?",
         "hey@itsmandeep.in — or open an issue. I usually reply in a commit."),
    ],
    "projects": [  # name, description, language, tech slugs, url
        {"name": "chaupal-chess", "desc": "Multiplayer chess for 2–4 players with bots and online rooms where friends create and join tables.",
         "lang": "JavaScript", "tech": ["threedotjs", "socketdotio", "nodedotjs", "javascript"], "url": "https://github.com/USERNAME/chaupal-chess"},
        {"name": "dust-snap", "desc": "Chrome extension for Google Meet: snap your fingers to dissolve into dust and mute, snap again to return.",
         "lang": "JavaScript", "tech": ["mediapipe", "webgl", "googlechrome", "javascript"], "url": "https://github.com/USERNAME/dust-snap"},
        {"name": "every-angle", "desc": "All-in-one Chrome extension: media grabber, EOD maker, task recorder and UI/UX inspection tools.",
         "lang": "JavaScript", "tech": ["chromewebstore", "javascript", "html5", "css"], "url": "https://github.com/USERNAME/every-angle"},
        {"name": "ad-transparency-explorer", "desc": "Search political and issue ads in India through the Meta Ad Library API, with a clean explorer UI.",
         "lang": "TypeScript", "tech": ["meta", "react", "nodedotjs", "tailwindcss"], "url": "https://github.com/USERNAME/ad-transparency-explorer"},
    ],
    "coding": [  # TODO — usernames and counts
        {"platform": "LeetCode", "icon": "leetcode", "user": "@username", "solved": 250, "goal": 500, "meta": "Contest 1650 · Knight path"},
        {"platform": "CodeChef", "icon": "codechef", "user": "@username", "solved": 120, "goal": 300, "meta": "3-star · Max 1650"},
        {"platform": "GeeksforGeeks", "icon": "geeksforgeeks", "user": "@username", "solved": 180, "goal": 400, "meta": "Coding score 520"},
        {"platform": "HackerRank", "icon": "hackerrank", "user": "@username", "solved": 90, "goal": 150, "meta": "5-star Problem Solving"},
    ],
    "links": [  # label, icon key (simple-icons slug or a drawn glyph: mail, linkedin, globe), url
        {"label": "Email", "icon": "gmail", "url": "mailto:hey@itsmandeep.in"},
        {"label": "LinkedIn", "icon": "linkedin", "url": "https://www.linkedin.com/in/USERNAME"},           # TODO
        {"label": "LeetCode", "icon": "leetcode", "url": "https://leetcode.com/u/USERNAME"},              # TODO
        {"label": "CodeChef", "icon": "codechef", "url": "https://www.codechef.com/users/USERNAME"},      # TODO
        {"label": "GfG", "icon": "geeksforgeeks", "url": "https://www.geeksforgeeks.org/user/USERNAME"},  # TODO
        {"label": "HackerRank", "icon": "hackerrank", "url": "https://www.hackerrank.com/profile/USERNAME"},  # TODO
        {"label": "Portfolio", "icon": "globe", "url": "https://itsmandeep.in"},
    ],
    "footer": "Thanks for stopping by — let's build something that scales.",
}

# ════════════════════════════════════════════════════════════════════════════
#  Design tokens
# ════════════════════════════════════════════════════════════════════════════
BG, BORDER, TEXT, MUTED = "#0F1012", "#26292E", "#F3EEE6", "#A29C94"
TANGERINE, BUTTER, SAGE, BLUSH = "#FF8A3D", "#FFD45C", "#8FD694", "#FF9EB1"
HEAT = ["#1C1E22", "#2E4429", "#4C7A38", "#8FD694", "#FFD45C", "#FF8A3D"]
PANEL = "#16181B"          # raised surface inside a card
INK = "#0F1012"            # dark text on solid colour cards
ACCENTS = [TANGERINE, BUTTER, SAGE, BLUSH]
W_FULL, W_HALF, RADIUS = 1280, 630, 18


# ════════════════════════════════════════════════════════════════════════════
#  Small helpers
# ════════════════════════════════════════════════════════════════════════════
def esc(s) -> str:
    """Escape text for XML. Every & becomes &amp;."""
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;").replace("'", "&#39;"))


def f(v) -> str:
    """Compact number formatting for coordinates."""
    if isinstance(v, int):
        return str(v)
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def rgb(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def hexc(c):
    return "#%02X%02X%02X" % tuple(max(0, min(255, round(x))) for x in c)


def mix(a, b, t):
    ra, rb = rgb(a), rgb(b)
    return hexc([ra[i] + (rb[i] - ra[i]) * t for i in range(3)])


def lum(h):
    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(c) for c in rgb(h))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def on_dark(h):
    """Brand colour readable on the charcoal card."""
    c = h
    for _ in range(8):
        if contrast(c, BG) >= 3.2:
            return c
        c = mix(c, TEXT, 0.25)
    return TEXT


def on_light(h, base="#E9E2D6"):
    """Brand colour readable on a cream ball: darken very light colours."""
    c = h
    for _ in range(10):
        if contrast(c, base) >= 2.6:
            return c
        c = mix(c, "#1A1A1A", 0.18)
    return c


def fmt_num(n):
    n = int(n)
    if n >= 1_000_000:
        return f"{n / 1e6:.1f}M".replace(".0M", "M")
    if n >= 10_000:
        return f"{n / 1e3:.1f}k".replace(".0k", "k")
    return f"{n:,}"


def fmt_date(d, year=True):
    if d is None:
        return "—"
    return d.strftime("%b %-d, %Y") if year else d.strftime("%b %-d")


def pct(t, total):
    return f"{100 * t / total:.3f}%"


def rrect_path(x, y, w, h, r):
    """Rounded rect with per-corner radii (tl, tr, br, bl)."""
    tl, tr, br, bl = r if isinstance(r, (tuple, list)) else (r, r, r, r)
    return (f"M{f(x + tl)} {f(y)}H{f(x + w - tr)}Q{f(x + w)} {f(y)} {f(x + w)} {f(y + tr)}"
            f"V{f(y + h - br)}Q{f(x + w)} {f(y + h)} {f(x + w - br)} {f(y + h)}"
            f"H{f(x + bl)}Q{f(x)} {f(y + h)} {f(x)} {f(y + h - bl)}V{f(y + tl)}Q{f(x)} {f(y)} {f(x + tl)} {f(y)}Z")


# ════════════════════════════════════════════════════════════════════════════
#  Fonts — load @fontsource WOFFs, measure with hmtx, subset per card
# ════════════════════════════════════════════════════════════════════════════
FONT_FILES = {
    "b5": ("bricolage-grotesque", 500, "bricolage-grotesque-latin-500-normal.woff"),
    "b7": ("bricolage-grotesque", 700, "bricolage-grotesque-latin-700-normal.woff"),
    "b8": ("bricolage-grotesque", 800, "bricolage-grotesque-latin-800-normal.woff"),
    "fm": ("fragment-mono", 400, "fragment-mono-latin-400-normal.woff"),
}


def ensure_fonts():
    FONT_DIR.mkdir(parents=True, exist_ok=True)
    for pkg, _w, name in FONT_FILES.values():
        p = FONT_DIR / name
        if p.exists() and p.stat().st_size > 1000:
            continue
        url = f"https://cdn.jsdelivr.net/npm/@fontsource/{pkg}/files/{name}"
        print(f"  downloading {url}")
        p.write_bytes(http_get(url))


class Font:
    def __init__(self, key):
        from fontTools.ttLib import TTFont
        self.key = key
        self.file = FONT_DIR / FONT_FILES[key][2]
        self.tt = TTFont(str(self.file))
        self.cmap = self.tt.getBestCmap()
        self.hmtx = self.tt["hmtx"].metrics
        self.upm = self.tt["head"].unitsPerEm
        os2 = self.tt["OS/2"]
        self.cap = getattr(os2, "sCapHeight", 0) or int(self.upm * 0.7)
        self.fallback = self.cmap.get(0x3F) or ".notdef"

    def adv(self, ch):
        g = self.cmap.get(ord(ch), self.fallback)
        return self.hmtx.get(g, (self.upm // 2, 0))[0]

    def width(self, text, size, ls=0.0):
        return sum(self.adv(c) for c in text) * size / self.upm + ls * len(text)

    def cap_h(self, size):
        return self.cap * size / self.upm

    def subset_uri(self, chars):
        from fontTools import subset
        from fontTools.ttLib import TTFont
        opts = subset.Options()
        opts.flavor = "woff"
        opts.layout_features = []
        opts.hinting = False
        opts.name_IDs = [0, 1, 2]
        opts.notdef_outline = True
        opts.desubroutinize = True
        sub = subset.Subsetter(opts)
        text = "".join(sorted(set(chars) | {" "}))
        sub.populate(text=text)
        font = TTFont(str(self.file))
        sub.subset(font)
        font.flavor = "woff"
        buf = io.BytesIO()
        font.save(buf)
        return "data:font/woff;base64," + base64.b64encode(buf.getvalue()).decode()


FONTS: dict[str, Font] = {}


def font(key) -> Font:
    if key not in FONTS:
        FONTS[key] = Font(key)
    return FONTS[key]


def tw(text, key="b5", size=16, ls=0.0):
    return font(key).width(text, size, ls)


def wrap(text, key, size, max_w):
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if tw(trial, key, size) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def fit_size(text, key, size, max_w, min_size=8):
    while size > min_size and tw(text, key, size) > max_w:
        size -= 0.5
    return size


# ════════════════════════════════════════════════════════════════════════════
#  Icons — simple-icons path data stored in icons.json
# ════════════════════════════════════════════════════════════════════════════
ICONS = json.loads((ROOT / "icons.json").read_text())["icons"]

# Original drawn glyphs (24×24) for things simple-icons does not carry.
DRAWN = {
    "linkedin": ("LinkedIn", "0A66C2",
                 "M3.5 1.5h17a2 2 0 0 1 2 2v17a2 2 0 0 1-2 2h-17a2 2 0 0 1-2-2v-17a2 2 0 0 1 2-2Z"
                 "M5.2 9.3v9.4h3V9.3ZM6.7 4.6a1.75 1.75 0 1 0 0 3.5 1.75 1.75 0 0 0 0-3.5Z"
                 "M10.4 9.3v9.4h3v-5c0-1.4.6-2.3 1.8-2.3 1.1 0 1.6.8 1.6 2.3v5h3v-5.7c0-2.7-1.5-3.9-3.4-3.9-1.5 0-2.5.7-3 1.6V9.3Z"),
    "globe": ("Website", "F3EEE6",
              "M12 1.8a10.2 10.2 0 1 0 0 20.4 10.2 10.2 0 1 0 0-20.4ZM1.8 12h20.4M12 1.8c2.9 2.8 4.3 6.2 4.3 10.2S14.9 19.4 12 22.2"
              "M12 1.8C9.1 4.6 7.7 8 7.7 12s1.4 7.4 4.3 10.2M3.4 6.6h17.2M3.4 17.4h17.2", "stroke"),
    "mail": ("Email", "FF8A3D",
             "M3 4.5h18A1.5 1.5 0 0 1 22.5 6v12a1.5 1.5 0 0 1-1.5 1.5H3A1.5 1.5 0 0 1 1.5 18V6A1.5 1.5 0 0 1 3 4.5Z"
             "m.5 2.3v.4l8.5 6 8.5-6v-.4Zm0 2.8V17.5h17V9.6l-8.5 6Z"),
}


def icon_info(slug):
    if slug in ICONS:
        i = ICONS[slug]
        return i["title"], "#" + i["hex"], i["path"]
    t, h, p = DRAWN[slug][:3]
    return t, "#" + h, p


def icon_mode(slug):
    return DRAWN[slug][3] if slug in DRAWN and len(DRAWN[slug]) > 3 else "fill"


# ════════════════════════════════════════════════════════════════════════════
#  Card builder
# ════════════════════════════════════════════════════════════════════════════
class Card:
    def __init__(self, name, w, h, title="", bg=BG, border=BORDER, sample=False):
        self.name, self.w, self.h, self.title = name, w, h, title
        self.bg, self.border, self.sample = bg, border, sample
        self.defs, self.css, self.acss, self.body = [], [], [], []
        self.used = {k: set() for k in FONT_FILES}
        self.icon_ids = set()
        self._n = 0

    # ids unique inside this card
    def uid(self, p="x"):
        self._n += 1
        return f"{p}{self._n}"

    # ---- styles -----------------------------------------------------------
    def s(self, rule):                      # always present
        self.css.append(rule)

    def a(self, rule):                      # animation only — dropped in STATIC mode
        if not STATIC:
            self.acss.append(rule)

    def smil(self, markup):
        return "" if STATIC else markup

    def add(self, *markup):
        self.body.extend(markup)

    # ---- text -------------------------------------------------------------
    def text(self, x, y, s, key="b5", size=16, fill=TEXT, anchor="start", ls=0, cls="", extra=""):
        s = str(s)
        self.used[key].update(s)
        a = "" if anchor == "start" else f' text-anchor="{anchor}"'
        l = f' letter-spacing="{f(ls)}"' if ls else ""
        c = f"{key} {cls}".strip()
        return (f'<text x="{f(x)}" y="{f(y)}" class="{c}" font-size="{f(size)}" fill="{fill}"{a}{l}{extra}>'
                f"{esc(s)}</text>")

    def tspan_text(self, x, y, parts, key="fm", size=16, anchor="start", extra=""):
        """parts: list of (text, fill)"""
        inner = ""
        for s, fill in parts:
            self.used[key].update(s)
            inner += f'<tspan fill="{fill}">{esc(s)}</tspan>'
        a = "" if anchor == "start" else f' text-anchor="{anchor}"'
        return f'<text x="{f(x)}" y="{f(y)}" class="{key}" font-size="{f(size)}"{a}{extra} xml:space="preserve">{inner}</text>'

    # ---- icons ------------------------------------------------------------
    def icon(self, slug, cx, cy, size, fill=None, extra=""):
        title, hexcol, path = icon_info(slug)
        iid = f"i-{slug}"
        if iid not in self.icon_ids:
            self.icon_ids.add(iid)
            rule = ' fill-rule="evenodd"' if slug in DRAWN else ""
            self.defs.append(f'<path id="{iid}" d="{path}"{rule}/>')
        k = size / 24
        paint = (f'fill="none" stroke="{fill or hexcol}" stroke-width="1.8" stroke-linecap="round"'
                 if icon_mode(slug) == "stroke" else f'fill="{fill or hexcol}"')
        return (f'<use href="#{iid}" transform="translate({f(cx - size / 2)} {f(cy - size / 2)}) scale({f(k)})" '
                f'{paint}{extra}/>')

    # ---- common chrome ----------------------------------------------------
    def heading(self, x, y, num, title, sub=""):
        out = [self.text(x, y, num, "fm", 13, TANGERINE, ls=1),
               self.text(x + tw(num, "fm", 13, 1) + 12, y + 1, title, "b7", 24, TEXT)]
        if sub:
            sx = x + tw(num, "fm", 13, 1) + 12 + tw(title, "b7", 24) + 14
            out.append(self.text(sx, y, sub, "fm", 13, MUTED))
        return "".join(out)

    def sample_chip(self):
        if not self.sample:
            return ""
        label = "SAMPLE DATA"
        w = tw(label, "fm", 11, 1.2) + 20
        x, y = self.w - w - 22, 20
        return (f'<g><rect x="{f(x)}" y="{y}" width="{f(w)}" height="22" rx="11" fill="none" stroke="{BUTTER}" '
                f'stroke-opacity=".7"/>' + self.text(x + w / 2, y + 15, label, "fm", 11, BUTTER, "middle", 1.2) + "</g>")

    # ---- output -----------------------------------------------------------
    def svg(self):
        faces = []
        for key, chars in self.used.items():
            if not chars:
                continue
            missing = sorted(ch for ch in chars if ord(ch) not in font(key).cmap and ch not in "\n")
            if missing:
                print(f"  ! {self.name}: {key} lacks glyphs {''.join(missing)!r} — they will fall back")
            faces.append(f"@font-face{{font-family:'{key.upper()}';src:url({font(key).subset_uri(chars)}) format('woff');"
                         f"font-display:block}}")
            faces.append(f".{key}{{font-family:'{key.upper()}',ui-monospace,monospace;font-kerning:none;"
                         f"font-variant-ligatures:none}}")
        css = "\n".join(faces + self.css + self.acss)
        css += "\n@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}"
        frame = ""
        if self.bg:
            frame = (f'<rect x=".5" y=".5" width="{self.w - 1}" height="{self.h - 1}" rx="{RADIUS}" '
                     f'fill="{self.bg}" stroke="{self.border}"/>')
        label = esc(self.title or self.name)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
                f'viewBox="0 0 {self.w} {self.h}" role="img" aria-label="{label}">'
                f"<title>{label}</title><style>{css}</style><defs>{''.join(self.defs)}</defs>"
                f"{frame}{''.join(self.body)}{self.sample_chip()}</svg>")

    def save(self):
        CARDS.mkdir(parents=True, exist_ok=True)
        out = self.svg()
        assert "&" not in re.sub(r"&(amp|lt|gt|quot|#39|#x[0-9a-fA-F]+);", "", out), f"unescaped & in {self.name}"
        (CARDS / f"{self.name}.svg").write_text(out, encoding="utf-8")
        print(f"  ✓ {self.name}.svg  {len(out) / 1024:.0f} KB")


# ════════════════════════════════════════════════════════════════════════════
#  Data — GitHub GraphQL, achievements page, avatar; sample fallback
# ════════════════════════════════════════════════════════════════════════════
def http_get(url, data=None, headers=None, timeout=30):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "profile-cards/1.0", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def gql(query, variables):
    if not TOKEN:
        raise RuntimeError("no GITHUB_TOKEN")
    body = json.dumps({"query": query, "variables": variables}).encode()
    raw = http_get("https://api.github.com/graphql", body,
                   {"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"})
    res = json.loads(raw)
    if res.get("errors"):
        raise RuntimeError(res["errors"][0].get("message"))
    return res["data"]


Q_USER = """
query($login:String!,$cursor:String){
  user(login:$login){
    name login avatarUrl createdAt
    followers{totalCount}
    pullRequests{totalCount}
    issues{totalCount}
    repositoriesContributedTo(contributionTypes:[COMMIT,ISSUE,PULL_REQUEST,REPOSITORY]){totalCount}
    repositories(first:100,after:$cursor,ownerAffiliations:OWNER,isFork:false){
      totalCount pageInfo{hasNextPage endCursor}
      nodes{ stargazerCount
        languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name color}}} }
    }
  }
}"""

CAL = "contributionCalendar{totalContributions weeks{contributionDays{date contributionCount weekday}}}"


def fetch_live(user):
    d = gql(Q_USER, {"login": user, "cursor": None})["user"]
    if d is None:
        raise RuntimeError(f"user {user} not found")
    repos = d["repositories"]
    nodes = list(repos["nodes"])
    cursor, more = repos["pageInfo"]["endCursor"], repos["pageInfo"]["hasNextPage"]
    while more:
        r = gql(Q_USER, {"login": user, "cursor": cursor})["user"]["repositories"]
        nodes += r["nodes"]
        cursor, more = r["pageInfo"]["endCursor"], r["pageInfo"]["hasNextPage"]

    created = dt.datetime.fromisoformat(d["createdAt"].replace("Z", "+00:00")).date()
    years = list(range(created.year, TODAY.year + 1))
    parts = [f'last: contributionsCollection{{ {CAL} }}']
    for y in years:
        parts.append(f'y{y}: contributionsCollection(from:"{y}-01-01T00:00:00Z",to:"{y}-12-31T23:59:59Z")'
                     f'{{ totalCommitContributions restrictedContributionsCount {CAL} }}')
    q = "query($login:String!){ user(login:$login){ " + " ".join(parts) + " } }"
    cc = gql(q, {"login": user})["user"]

    all_days = {}
    commits = 0
    total_all = 0
    for y in years:
        c = cc[f"y{y}"]
        commits += c["totalCommitContributions"] + c["restrictedContributionsCount"]
        total_all += c["contributionCalendar"]["totalContributions"]
        for w in c["contributionCalendar"]["weeks"]:
            for day in w["contributionDays"]:
                all_days[dt.date.fromisoformat(day["date"])] = day["contributionCount"]
    weeks = [[(dt.date.fromisoformat(x["date"]), x["contributionCount"]) for x in w["contributionDays"]]
             for w in cc["last"]["contributionCalendar"]["weeks"]]

    langs = {}
    for n in nodes:
        for e in n["languages"]["edges"]:
            langs[e["node"]["name"]] = langs.get(e["node"]["name"], 0) + e["size"]

    return {
        "name": d["name"] or user, "login": d["login"], "avatar_url": d["avatarUrl"], "created": created,
        "followers": d["followers"]["totalCount"], "prs": d["pullRequests"]["totalCount"],
        "issues": d["issues"]["totalCount"], "contributed": d["repositoriesContributedTo"]["totalCount"],
        "repos": repos["totalCount"], "stars": sum(n["stargazerCount"] for n in nodes),
        "commits": commits, "total_all": total_all,
        "year_total": cc["last"]["contributionCalendar"]["totalContributions"],
        "weeks": weeks, "days": all_days, "languages": langs,
    }


ACH_GLYPHS = {"pull-shark", "starstruck", "pair-extraordinaire", "galaxy-brain", "yolo", "quickdraw",
              "arctic-code-vault-contributor", "public-sponsor", "heart-on-your-sleeve", "open-sourcerer", "mars-2020-contributor"}


def fetch_achievements(user):
    html = http_get(f"https://github.com/{user}?tab=achievements", headers={"Accept": "text/html"}).decode("utf-8", "replace")
    found, order = {}, []
    for m in re.finditer(r'achievement=([a-z0-9-]+)', html):
        slug = m.group(1)
        if slug in found:
            continue
        nxt = re.search(r'achievement=(?!' + re.escape(slug) + r')[a-z0-9-]+', html[m.end():])
        chunk = html[m.end(): m.end() + (nxt.start() if nxt else 4000)]
        tier = re.search(r'achievement-tier-label[^>]*>\s*x(\d)', chunk)
        found[slug] = int(tier.group(1)) if tier else 1
        order.append(slug)
    return [(s, found[s]) for s in order]


def fetch_avatar(url):
    from PIL import Image
    sep = "&" if "?" in url else "?"
    raw = http_get(url + f"{sep}s=320")
    return Image.open(io.BytesIO(raw)).convert("RGB")


# ---- sample data (clearly labelled on every card that uses it) ------------------
def sample_avatar():
    """A neutral illustrated placeholder portrait (not a real person)."""
    from PIL import Image, ImageDraw
    n = 320
    im = Image.new("RGB", (n, n), "#2A2622")
    d = ImageDraw.Draw(im)
    for y in range(n):                                   # warm background gradient
        d.line([(0, y), (n, y)], fill=mix("#FFB26B", "#3B2A22", y / n))
    for i in range(14):                                  # sun rings
        r = 150 - i * 9
        d.ellipse([n * .62 - r, n * .28 - r, n * .62 + r, n * .28 + r], outline=mix(BUTTER, "#FFB26B", i / 14), width=2)
    d.ellipse([n * .5 - 150, n * .78, n * .5 + 150, n * 1.4], fill="#2B3A2A")      # shoulders
    d.rounded_rectangle([n * .5 - 26, n * .52, n * .5 + 26, n * .82], 16, fill="#C98B62")  # neck
    d.ellipse([n * .5 - 66, n * .2, n * .5 + 66, n * .66], fill="#D89A6E")          # head
    d.chord([n * .5 - 74, n * .08, n * .5 + 74, n * .46], 180, 360, fill="#3A2A1E")  # hair / turban
    d.ellipse([n * .5 - 74, n * .1, n * .5 + 74, n * .34], fill="#FF8A3D")
    d.ellipse([n * .5 - 34, n * .38, n * .5 - 18, n * .44], fill="#2A1E16")
    d.ellipse([n * .5 + 18, n * .38, n * .5 + 34, n * .44], fill="#2A1E16")
    d.arc([n * .5 - 26, n * .46, n * .5 + 26, n * .58], 20, 160, fill="#7A3E2A", width=4)
    return im


def sample_data():
    rnd = random.Random(42)
    start = TODAY - dt.timedelta(days=(TODAY.weekday() + 1) % 7 + 52 * 7)   # Sunday, 53 weeks back
    days = {}
    d = TODAY - dt.timedelta(days=5 * 365)
    streak_boost = 0
    while d <= TODAY:
        age = (TODAY - d).days
        base = 0.35 + 0.5 * (1 - min(age, 1500) / 1500)
        if rnd.random() < 0.02:
            streak_boost = rnd.randint(8, 30)
        active = rnd.random() < base or streak_boost > 0
        wk = d.weekday() < 5
        days[d] = (rnd.randint(1, 6) + (rnd.randint(0, 9) if wk and rnd.random() < .3 else 0)) if active else 0
        streak_boost = max(0, streak_boost - 1)
        d += dt.timedelta(days=1)
    for i in range(23):                                  # an ongoing streak
        days[TODAY - dt.timedelta(days=i)] = max(days[TODAY - dt.timedelta(days=i)], rnd.randint(1, 7))
    weeks, cur = [], start
    while cur <= TODAY:
        wk = []
        for i in range(7):
            x = cur + dt.timedelta(days=i)
            if x <= TODAY:
                wk.append((x, days.get(x, 0)))
        weeks.append(wk)
        cur += dt.timedelta(days=7)
    year_total = sum(c for w in weeks for _, c in w)
    return {
        "name": PROFILE["name"], "login": PROFILE["username"], "avatar_url": None,
        "created": TODAY.replace(year=TODAY.year - 5), "followers": 48, "prs": 64, "issues": 23,
        "contributed": 17, "repos": 34, "stars": 112, "commits": 1834,
        "total_all": sum(days.values()), "year_total": year_total, "weeks": weeks, "days": days,
        "languages": {"JavaScript": 4_200_000, "TypeScript": 1_900_000, "Python": 1_500_000, "HTML": 900_000,
                      "CSS": 650_000, "Jupyter Notebook": 300_000, "Shell": 80_000},
    }


SAMPLE_ACH = [("pull-shark", 2), ("starstruck", 1), ("quickdraw", 1), ("yolo", 1), ("pair-extraordinaire", 1),
              ("galaxy-brain", 1)]


def streaks(days):
    """current & longest streak with date ranges, from {date: count}."""
    if not days:
        return (0, None, None), (0, None, None)
    ds = sorted(days)
    longest, cur_len, cur_start = (0, None, None), 0, None
    prev = None
    for d in ds:
        if days[d] > 0:
            if prev is not None and (d - prev).days == 1 and cur_len:
                cur_len += 1
            else:
                cur_len, cur_start = 1, d
            if cur_len > longest[0]:
                longest = (cur_len, cur_start, d)
        else:
            cur_len = 0
        prev = d
    # current: ending today, or yesterday if nothing yet today
    end = TODAY if days.get(TODAY, 0) > 0 else TODAY - dt.timedelta(days=1)
    n, d = 0, end
    while days.get(d, 0) > 0:
        n += 1
        d -= dt.timedelta(days=1)
    current = (n, d + dt.timedelta(days=1) if n else None, end if n else None)
    return current, longest


def load_data():
    user = PROFILE["username"]
    data, sample = None, set()
    if not OFFLINE and user != "USERNAME":
        try:
            data = fetch_live(user)
            print(f"  live data for @{user}")
        except Exception as e:                       # noqa: BLE001
            print(f"  ! GraphQL failed ({e}); using sample data")
    if data is None:
        data = sample_data()
        sample.add("github")
    try:
        if OFFLINE or user == "USERNAME":
            raise RuntimeError("offline")
        data["achievements"] = fetch_achievements(user)
    except Exception as e:                           # noqa: BLE001
        if "github" in sample:                       # offline / preview build
            print(f"  ! achievements: {e}; using sample")
            data["achievements"] = SAMPLE_ACH
            sample.add("achievements")
        else:                                        # live build: never show fake badges
            print(f"  ! achievements page unavailable ({e}); showing empty state")
            data["achievements"] = []
    try:
        local = next((p for p in (ROOT / "avatar.jpg", ROOT / "avatar.jpeg", ROOT / "avatar.png") if p.exists()), None)
        if local:                                    # your own photo wins over the GitHub avatar
            from PIL import Image, ImageOps
            data["avatar"] = ImageOps.exif_transpose(Image.open(local)).convert("RGB")
            print(f"  avatar from {local.name}")
        elif not data.get("avatar_url") or OFFLINE:
            raise RuntimeError("no avatar url")
        else:
            data["avatar"] = fetch_avatar(data["avatar_url"])
    except Exception as e:                           # noqa: BLE001
        print(f"  ! avatar: {e}; using placeholder")
        data["avatar"] = sample_avatar()
        sample.add("avatar")
    data["sample"] = sample
    data["current"], data["longest"] = streaks(data["days"])
    data["age_years"] = (TODAY - data["created"]).days / 365.25
    return data


def rank_of(d):
    """github-readme-stats style percentile → S … B."""
    def exp_cdf(x):
        return 1 - 2 ** -x

    def log_cdf(x):
        return x / (1 + x)
    w = {"c": 2, "p": 3, "i": 1, "s": 4, "f": 1}
    score = (w["c"] * exp_cdf(d["commits"] / 250) + w["p"] * exp_cdf(d["prs"] / 50) +
             w["i"] * exp_cdf(d["issues"] / 25) + w["s"] * log_cdf(d["stars"] / 50) +
             w["f"] * log_cdf(d["followers"] / 10))
    p = 100 * (1 - score / sum(w.values()))
    for th, lv in [(1, "S"), (12.5, "A+"), (25, "A"), (37.5, "A-"), (50, "B+")]:
        if p <= th:
            return lv, p
    return "B", p


def heat_level(c, thresholds):
    if c <= 0:
        return 0
    for i, t in enumerate(thresholds):
        if c <= t:
            return i + 1
    return 5


def heat_thresholds(values):
    v = sorted(x for x in values if x > 0)
    if not v:
        return [1, 2, 3, 4]
    q = lambda p: v[min(len(v) - 1, int(p * len(v)))]   # noqa: E731
    return [q(.25), q(.5), q(.75), q(.92)]


# ════════════════════════════════════════════════════════════════════════════
#  (1) Header
# ════════════════════════════════════════════════════════════════════════════
GLYPH_PIN = "M9 1.5a6 6 0 0 0-6 6c0 4.5 6 9.5 6 9.5s6-5 6-9.5a6 6 0 0 0-6-6Zm0 3.6a2.4 2.4 0 1 1 0 4.8 2.4 2.4 0 0 1 0-4.8Z"
GLYPH_CASE = "M2.2 5.8h13.6v9.4H2.2ZM6.4 5.8V3.6h5.2v2.2M2.2 10h13.6"
GLYPH_SPARK = "M9 1.2l1.9 5.9 5.9 1.9-5.9 1.9L9 16.8l-1.9-5.9L1.2 9l5.9-1.9Z"
GLYPH_BOOK = "M1.8 3.2h4.8a2.4 2.4 0 0 1 2.4 2.4v10a1.8 1.8 0 0 0-1.8-1.8H1.8ZM16.2 3.2h-4.8A2.4 2.4 0 0 0 9 5.6v10a1.8 1.8 0 0 1 1.8-1.8h5.4Z"


def avatar_jpeg_uri(im, size=256):
    from PIL import Image
    w, h = im.size
    s = min(w, h)
    im = im.crop(((w - s) // 2, (h - s) // 2, (w - s) // 2 + s, (h - s) // 2 + s)).resize((size, size), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=86, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def card_header(D):
    W, H = W_FULL, 480
    c = Card("header", W, H, f"{PROFILE['name']} — GitHub profile header", sample=bool(D["sample"] & {"github", "avatar"}))
    cx, cy, R = 250, 240, 112
    rnd = random.Random(7)

    # --- avatar mosaic: 24×24 grid inside the circle ≈ 450 tiles ---------------
    from PIL import Image
    N = 24
    s = 2 * R / N
    im = D["avatar"]
    w0, h0 = im.size
    sq = min(w0, h0)
    small = im.crop(((w0 - sq) // 2, (h0 - sq) // 2, (w0 - sq) // 2 + sq, (h0 - sq) // 2 + sq)).resize((N, N), Image.BOX)
    tiles = []
    for j in range(N):
        for i in range(N):
            tx, ty = cx - R + (i + .5) * s, cy - R + (j + .5) * s
            dist = math.hypot(tx - cx, ty - cy)
            if dist > R - s * .2:
                continue
            col = hexc(small.getpixel((i, j)))
            ang = math.atan2(ty - cy, tx - cx) + rnd.uniform(-.9, .9)
            far = rnd.uniform(150, 320)
            dx, dy, rot = math.cos(ang) * far, math.sin(ang) * far, rnd.uniform(-200, 200)
            delay = dist / R * .9 + rnd.uniform(0, .45)
            style = "" if STATIC else f' style="--dx:{dx:.0f}px;--dy:{dy:.0f}px;--r:{rot:.0f}deg;animation-delay:{delay:.2f}s"'
            tiles.append(f'<rect class="tl" x="{f(tx - s / 2 + .45)}" y="{f(ty - s / 2 + .45)}" width="{f(s - .9)}" '
                         f'height="{f(s - .9)}" rx="1.6" fill="{col}"{style}/>')
    c.tiles = len(tiles)
    c.s(".tl{transform-box:fill-box;transform-origin:center}")
    c.a(".tl{animation:tl 14s cubic-bezier(.2,.75,.25,1) infinite both}"
        "@keyframes tl{0%{transform:translate(var(--dx),var(--dy)) rotate(var(--r)) scale(.2);opacity:0}"
        "14%,76%{transform:none;opacity:1}"
        "88%,100%{transform:translate(var(--dx),var(--dy)) rotate(var(--r)) scale(.2);opacity:0}}")
    c.a(".ph{animation:ph 14s ease-in-out infinite both}"
        "@keyframes ph{0%,24%{opacity:0}33%,71%{opacity:1}79%,100%{opacity:0}}")
    c.a(".scan{animation:scan 14s linear infinite both}"
        f"@keyframes scan{{0%,37%{{transform:translateY(0);opacity:0}}39%,52%{{opacity:1}}"
        f"54%,100%{{transform:translateY({2 * R + 60}px);opacity:0}}}}")
    c.s(".scan{opacity:0}")

    c.defs.append(f'<clipPath id="avc"><circle cx="{cx}" cy="{cy}" r="{R}"/></clipPath>')
    c.defs.append('<linearGradient id="ringg" x1="0" y1="0" x2="1" y2="1">'
                  f'<stop offset="0" stop-color="{TANGERINE}"/><stop offset=".5" stop-color="{BUTTER}"/>'
                  f'<stop offset="1" stop-color="{SAGE}"/></linearGradient>')
    c.defs.append('<linearGradient id="scang" x1="0" y1="0" x2="0" y2="1">'
                  '<stop offset="0" stop-color="#FFF" stop-opacity="0"/><stop offset=".5" stop-color="#FFF6E8" stop-opacity=".55"/>'
                  '<stop offset="1" stop-color="#FFF" stop-opacity="0"/></linearGradient>')

    # --- halo: 52 radial bars = weekly contributions -----------------------
    weeks = D["weeks"][-52:]
    wsum = [sum(x for _, x in w) for w in weeks]
    while len(wsum) < 52:
        wsum.insert(0, 0)
    mx = max(wsum) or 1
    th = heat_thresholds(wsum)
    halo = []
    r0 = R + 22
    for i, v in enumerate(wsum):
        a = i * 360 / 52
        ln = 5 + 30 * (v / mx) ** .8
        col = HEAT[heat_level(v, th)] if v else "#2A2D32"
        halo.append(f'<g transform="rotate({f(a)} {cx} {cy})"><rect class="hb" x="{f(cx - 1.8)}" y="{f(cy - r0 - ln)}" '
                    f'width="3.6" height="{f(ln)}" rx="1.8" fill="{col}"'
                    + ("" if STATIC else f' style="animation-delay:{i * .06:.2f}s"') + "/></g>")
    c.s(".hb{transform-box:fill-box;transform-origin:50% 100%}")
    c.a(".hb{animation:hb 3.1s ease-in-out infinite alternate both}@keyframes hb{0%{transform:scaleY(.35)}100%{transform:scaleY(1)}}")

    # --- orbit of 8 tech logos ---------------------------------------------
    ro = 188
    chips = []
    for k, slug in enumerate(PROFILE["orbit"][:8]):
        a = -math.pi / 2 + k * 2 * math.pi / 8
        x, y = cx + ro * math.cos(a), cy + ro * math.sin(a)
        _t, col, _p = icon_info(slug)
        chips.append(f'<g class="cr"><circle cx="{f(x)}" cy="{f(y)}" r="19" fill="{PANEL}" stroke="{BORDER}"/>'
                     + c.icon(slug, x, y, 20, on_dark(col)) + "</g>")
    c.s(f".orb{{transform-origin:{cx}px {cy}px}}.cr{{transform-box:fill-box;transform-origin:center}}")
    c.a(".orb{animation:spin 48s linear infinite}.cr{animation:spin 48s linear infinite reverse}"
        "@keyframes spin{to{transform:rotate(360deg)}}")
    c.s(".ring{transform-box:fill-box;transform-origin:center}")
    c.a(".ring{animation:spin 9s linear infinite}.ring2{animation:spin 30s linear infinite reverse}")

    c.add(f'<circle cx="{cx}" cy="{cy}" r="{ro}" fill="none" stroke="{BORDER}" stroke-width="1.2" stroke-dasharray="3 7"/>',
          "".join(halo),
          f'<circle cx="{cx}" cy="{cy}" r="{R + 6}" fill="{PANEL}"/>',
          f'<g clip-path="url(#avc)">{"".join(tiles)}'
          f'<image class="ph" href="{avatar_jpeg_uri(D["avatar"])}" x="{cx - R}" y="{cy - R}" width="{2 * R}" height="{2 * R}" '
          f'preserveAspectRatio="xMidYMid slice"/>'
          f'<rect class="scan" x="{cx - R}" y="{cy - R - 60}" width="{2 * R}" height="60" fill="url(#scang)"/></g>',
          f'<circle class="ring" cx="{cx}" cy="{cy}" r="{R + 9}" fill="none" stroke="url(#ringg)" stroke-width="5" '
          f'stroke-linecap="round" stroke-dasharray="150 18 60 18 210 18"/>',
          f'<circle class="ring ring2" cx="{cx}" cy="{cy}" r="{R + 16}" fill="none" stroke="{MUTED}" stroke-opacity=".35" '
          f'stroke-width="1" stroke-dasharray="1 5"/>',
          f'<g class="orb">{"".join(chips)}</g>')

    # --- status bubble -----------------------------------------------------
    st = PROFILE["status"]
    bw = tw(st, "fm", 12) + 40
    bx, by = cx + 22, cy + R - 4
    c.s(".bub{transform-box:fill-box;transform-origin:0 100%}")
    c.a(".bub{animation:bub 4s ease-in-out infinite}@keyframes bub{50%{transform:translateY(-4px)}}"
        ".pulse{transform-box:fill-box;transform-origin:center;animation:pulse 1.6s ease-out infinite}"
        "@keyframes pulse{0%{transform:scale(1);opacity:.7}100%{transform:scale(2.6);opacity:0}}")
    c.add(f'<g class="bub"><rect x="{f(bx)}" y="{f(by)}" width="{f(bw)}" height="30" rx="15" fill="#1B1D21" stroke="{BORDER}"/>'
          f'<circle class="pulse" cx="{f(bx + 17)}" cy="{f(by + 15)}" r="4" fill="{SAGE}"/>'
          f'<circle cx="{f(bx + 17)}" cy="{f(by + 15)}" r="4" fill="{SAGE}"/>'
          + c.text(bx + 29, by + 19.5, st, "fm", 12, TEXT) + "</g>")

    # --- right column ------------------------------------------------------
    x0 = 548
    c.add(c.tspan_text(x0, 96, [("~/github", SAGE), (" $ ", TANGERINE), ("whoami", TEXT)], "fm", 18))
    nsize = fit_size(PROFILE["name"], "b8", 70, W - x0 - 50)
    c.add(c.text(x0 - 3, 172, PROFILE["name"], "b8", nsize, TEXT, ls=-1.2, cls="fade", extra=' style="--d:.1s"'))

    # typewriter: 4 roles, 16 s cycle, bg-coloured cover + block cursor stepping right
    roles = PROFILE["roles"][:4]
    size = 24
    pre = "> "
    pw = tw(pre, "fm", size)
    cw = tw("M", "fm", size)
    ty = 226
    c.add(c.text(x0, ty, pre, "fm", size, MUTED))
    tx = x0 + pw
    T, slot = 16, 4
    c.a(".blink{animation:blink 1s steps(2,jump-none) infinite}@keyframes blink{0%{opacity:1}100%{opacity:0}}")
    for i, role in enumerate(roles):
        n = len(role)
        wid = tw(role, "fm", size)
        s0 = i * slot
        t_type0, t_type1 = s0 + .25, s0 + .25 + n * .055
        t_del0, t_del1 = s0 + 3.25, s0 + 3.65
        win0, win1 = s0, s0 + 3.8
        P = lambda t: f"{100 * t / T:.2f}%"    # noqa: E731
        c.a(f".tw{i}{{animation:tw{i} {T}s linear infinite}}"
            f"@keyframes tw{i}{{0%,{P(t_type0)}{{transform:translateX(0);animation-timing-function:steps({n},end)}}"
            f"{P(t_type1)}{{transform:translateX({wid:.1f}px)}}"
            f"{P(t_del0)}{{transform:translateX({wid:.1f}px);animation-timing-function:steps({n},end)}}"
            f"{P(t_del1)},100%{{transform:translateX(0)}}}}")
        vis = (f"0%{{opacity:1}}{P(win1)}{{opacity:1}}{P(win1 + .02)},100%{{opacity:0}}" if i == 0 else
               f"0%,{P(win0 - .02)}{{opacity:0}}{P(win0)},{P(win1)}{{opacity:1}}{P(win1 + .02)},100%{{opacity:0}}")
        c.a(f".tv{i}{{animation:tv{i} {T}s linear infinite}}@keyframes tv{i}{{{vis}}}")
        shown = i == 0
        mv = f' transform="translate({wid:.1f} 0)"' if shown else ""
        c.add(f'<g class="tv{i}" opacity="{1 if shown else 0}">'
              + c.text(tx, ty, role, "fm", size, TEXT)
              + f'<g class="tw{i}"{mv}><rect class="blink" x="{f(tx + 1)}" y="{ty - 21}" width="{f(cw - 2)}" height="27" fill="{TANGERINE}"/>'
              f'<rect x="{f(tx + cw)}" y="{ty - 26}" width="{f(wid + 40)}" height="36" fill="{BG}"/></g></g>')

    # info lines with drawn icons
    lines = [(GLYPH_PIN, TANGERINE, "", PROFILE["location"], True)]
    for (role, org), g, col, filled in zip(PROFILE["work"][:2], [GLYPH_CASE, GLYPH_SPARK], [BUTTER, BLUSH], [False, True]):
        lines.append((g, col, role + "  ", org, filled))
    lines.append((GLYPH_BOOK, SAGE, "Learning  ", PROFILE["learning"], False))
    step = 33 if len(lines) <= 3 else 29
    for k, (g, col, lab, val, filled) in enumerate(lines):
        y = 268 + k * step
        style = f'fill="{col}"' if filled else f'fill="none" stroke="{col}" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round"'
        c.add(f'<g class="fade" style="--d:{.35 + k * .12:.2f}s"><path transform="translate({x0} {y - 14})" d="{g}" {style}/>'
              + c.tspan_text(x0 + 30, y, [(lab, MUTED), (val, TEXT)], "b5", 18) + "</g>")

    # stats row
    c.add(f'<line x1="{x0}" y1="380" x2="{W - 52}" y2="380" stroke="{BORDER}"/>')
    stats = [(fmt_num(D["followers"]), "FOLLOWERS", TANGERINE), (fmt_num(D["stars"]), "STARS EARNED", BUTTER),
             (fmt_num(D["repos"]), "REPOSITORIES", SAGE), (fmt_num(D["year_total"]), "CONTRIBUTIONS / YR", BLUSH)]
    colw = (W - 52 - x0) / 4
    for k, (v, lab, col) in enumerate(stats):
        x = x0 + k * colw
        c.add(f'<g class="fade" style="--d:{.7 + k * .1:.2f}s">'
              f'<rect x="{f(x)}" y="402" width="4" height="40" rx="2" fill="{col}"/>'
              + c.text(x + 16, 432, v, "b8", 32, TEXT) + c.text(x + 16, 456, lab, "fm", 11, MUTED, ls=1.1) + "</g>")
    c.s(".fade{transform-box:fill-box}")
    c.a(".fade{animation:fade .9s cubic-bezier(.2,.8,.2,1) var(--d,0s) both}"
        "@keyframes fade{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}")
    return c


# ════════════════════════════════════════════════════════════════════════════
#  (2) About — chat app
# ════════════════════════════════════════════════════════════════════════════
def card_about(D):
    W = W_FULL
    msgs = []
    for q, a in PROFILE["chat"][:4]:
        msgs += [("q", q), ("a", a)]
    size, lh, padx, pady, maxw = 18, 26, 20, 14, 600
    y = 132
    layout = []
    for side, text in msgs:
        lines = wrap(text, "b5", size, maxw)
        tw_ = max(tw(l, "b5", size) for l in lines)
        bw, bh = tw_ + 2 * padx, len(lines) * lh + 2 * pady - 6
        x = 48 if side == "q" else W - 48 - bw
        layout.append((side, lines, x, y, bw, bh))
        y += bh + 16
    H = int(y + 34)
    c = Card("about", W, H, "About me — chat")

    # header bar
    c.defs.append('<clipPath id="mav"><circle cx="70" cy="60" r="24"/></clipPath>')
    c.add(f'<rect x="1" y="1" width="{W - 2}" height="104" rx="17" fill="{PANEL}"/>'
          f'<rect x="1" y="80" width="{W - 2}" height="25" fill="{PANEL}"/>'
          f'<line x1="1" y1="105" x2="{W - 1}" y2="105" stroke="{BORDER}"/>'
          f'<image href="{avatar_jpeg_uri(D["avatar"], 96)}" x="46" y="36" width="48" height="48" clip-path="url(#mav)"/>'
          f'<circle cx="70" cy="60" r="24" fill="none" stroke="url(#ringg2)" stroke-width="2"/>'
          f'<circle cx="89" cy="79" r="7" fill="{PANEL}"/><circle cx="89" cy="79" r="4.6" fill="#3FB950"/>',
          c.text(110, 56, PROFILE["name"], "b7", 21, TEXT),
          c.tspan_text(110, 80, [("online", "#3FB950"), (" · usually replies in a commit", MUTED)], "fm", 13),
          c.text(W - 48, 66, "~/about", "fm", 13, MUTED, "end"))
    c.defs.append('<linearGradient id="ringg2" x1="0" y1="0" x2="1" y2="1">'
                  f'<stop offset="0" stop-color="{TANGERINE}"/><stop offset="1" stop-color="{BUTTER}"/></linearGradient>')
    # header icons (call / more) — simple drawn
    c.add(f'<g fill="none" stroke="{MUTED}" stroke-width="1.6" stroke-linecap="round">'
          f'<circle cx="{W - 150}" cy="61" r="2" fill="{MUTED}"/><circle cx="{W - 140}" cy="61" r="2" fill="{MUTED}"/>'
          f'<circle cx="{W - 130}" cy="61" r="2" fill="{MUTED}"/></g>')

    T = 22.0
    P = lambda t: f"{100 * t / T:.2f}%"     # noqa: E731
    c.s(".bb,.ty{transform-box:fill-box}")
    c.a(".dot{animation:dot .9s ease-in-out infinite}@keyframes dot{0%,60%,100%{transform:translateY(0);opacity:.45}30%{transform:translateY(-5px);opacity:1}}")
    for k, (side, lines, x, y, bw, bh) in enumerate(layout):
        t0 = .5 + k * 2.4
        t1 = t0 + 1.05
        end0, end1 = 20.6, 21.3
        q = side == "q"
        fill = "#202227" if q else TANGERINE
        tcol = TEXT if q else INK
        rad = (6, 18, 18, 18) if q else (18, 6, 18, 18)
        # typing indicator in the bubble's spot
        tiw, tih = 72, 40
        tix = x if q else x + bw - tiw
        c.a(f".ty{k}{{animation:ty{k} {T}s linear infinite}}@keyframes ty{k}{{0%,{P(t0 - .01)}{{opacity:0;transform:scale(.6)}}"
            f"{P(t0 + .2)}{{opacity:1;transform:scale(1)}}{P(t1 - .05)}{{opacity:1;transform:scale(1)}}{P(t1)},100%{{opacity:0;transform:scale(.6)}}}}")
        c.s(f".ty{k}{{transform-origin:{'0% 0%' if q else '100% 0%'}}}")
        dots = "".join(f'<circle class="dot" cx="{f(tix + 22 + d * 14)}" cy="{f(y + tih / 2)}" r="4" fill="{TEXT if q else INK}"'
                       + ("" if STATIC else f' style="animation-delay:{d * .15:.2f}s"') + "/>" for d in range(3))
        c.add(f'<g class="ty ty{k}" opacity="0"><path d="{rrect_path(tix, y, tiw, tih, rad)}" fill="{fill}"/>{dots}</g>')
        # bubble
        c.a(f".bb{k}{{animation:bb{k} {T}s cubic-bezier(.3,1.4,.5,1) infinite}}@keyframes bb{k}{{0%,{P(t1 - .02)}{{opacity:0;transform:translateY(10px) scale(.86)}}"
            f"{P(t1 + .45)}{{opacity:1;transform:none}}{P(end0)}{{opacity:1;transform:none}}{P(end1)},100%{{opacity:0;transform:translateY(-6px)}}}}")
        c.s(f".bb{k}{{transform-origin:{'0% 0%' if q else '100% 0%'}}}")
        body = "".join(c.text(x + padx, y + pady + 15 + i * lh, ln, "b5", size, tcol) for i, ln in enumerate(lines))
        tick = ""
        if not q:
            tick = c.text(x + bw - 10, y + bh + 13, "read", "fm", 10, MUTED, "end")
        c.add(f'<g class="bb bb{k}"><path d="{rrect_path(x, y, bw, bh, rad)}" fill="{fill}"/>{body}{tick}</g>')
    return c


# ════════════════════════════════════════════════════════════════════════════
#  (3) Tech stack — three tilted 3D rings of glossy balls
# ════════════════════════════════════════════════════════════════════════════
def card_stack(D):
    W, H = W_FULL, 520
    c = Card("stack", W, H, "Tech stack")
    c.add(c.heading(48, 58, "03", "Tech Stack", "36 tools · 3 orbits"))
    c.defs.append('<radialGradient id="ball" cx=".36" cy=".3" r=".75">'
                  '<stop offset="0" stop-color="#FFFFFF"/><stop offset=".35" stop-color="#F4EEE4"/>'
                  '<stop offset=".8" stop-color="#D2C9BB"/><stop offset="1" stop-color="#B7AD9E"/></radialGradient>'
                  '<radialGradient id="rim" cx=".5" cy=".5" r=".5">'
                  '<stop offset=".72" stop-color="#5A4A38" stop-opacity="0"/><stop offset="1" stop-color="#5A4A38" stop-opacity=".38"/></radialGradient>'
                  '<radialGradient id="spec" cx=".5" cy=".5" r=".5">'
                  '<stop offset="0" stop-color="#FFF" stop-opacity=".95"/><stop offset="1" stop-color="#FFF" stop-opacity="0"/></radialGradient>'
                  '<radialGradient id="shd" cx=".5" cy=".5" r=".5">'
                  '<stop offset="0" stop-color="#000" stop-opacity=".55"/><stop offset="1" stop-color="#000" stop-opacity="0"/></radialGradient>'
                  '<radialGradient id="hubg" cx=".5" cy=".5" r=".5">'
                  '<stop offset="0" stop-color="#FFFFFF" stop-opacity=".07"/><stop offset="1" stop-color="#FFFFFF" stop-opacity="0"/></radialGradient>')
    BR = 24
    for _, _, slugs in PROFILE["stack"]:
        for slug in slugs:
            bid = f"ball-{slug}"
            if any(f'id="{bid}"' in d for d in c.defs):
                continue
            _t, col, _p = icon_info(slug)
            c.defs.append(f'<g id="{bid}"><ellipse cx="0" cy="{BR + 5}" rx="{BR * .85}" ry="5" fill="url(#shd)"/>'
                          f'<circle r="{BR}" fill="url(#ball)"/><circle r="{BR}" fill="url(#rim)"/>'
                          + c.icon(slug, 0, 1, 25, on_light(col))
                          + '<ellipse cx="-8" cy="-11" rx="9" ry="5.5" fill="url(#spec)" transform="rotate(-28 -8 -11)"/></g>')

    rx, ry = 168, 64
    cy = 300
    centers = [215, 640, 1065]
    tilts = [-9, 8, -9]
    STEPS, DUR = 36, 24
    for r_i, ((title, col, slugs), cx, tilt) in enumerate(zip(PROFILE["stack"], centers, tilts)):
        direction = 1 if r_i % 2 == 0 else -1
        c.add(c.text(cx, 160, title, "fm", 12.5, col, "middle", 2))
        c.add(f'<line x1="{cx - 16}" y1="172" x2="{cx + 16}" y2="172" stroke="{col}" stroke-width="2" stroke-linecap="round"/>')
        back, front = [], []
        for k, slug in enumerate(slugs):
            th0 = k * 2 * math.pi / len(slugs)
            vals_t, vals_s, vals_o = [], [], []
            for st in range(STEPS + 1):
                th = th0 + direction * 2 * math.pi * st / STEPS
                x, y = rx * math.cos(th), ry * math.sin(th)
                d = (math.sin(th) + 1) / 2
                vals_t.append(f"{x:.1f},{y:.1f}")
                vals_s.append(f"{.52 + .48 * d:.3f}")
                vals_o.append(f"{.42 + .58 * d:.2f}")
            kt = ";".join(f"{st / STEPS:.4f}" for st in range(STEPS + 1))
            smil = c.smil(f'<animateTransform attributeName="transform" type="translate" values="{";".join(vals_t)}" keyTimes="{kt}" dur="{DUR}s" repeatCount="indefinite"/>'
                          f'<animate attributeName="opacity" values="{";".join(vals_o)}" keyTimes="{kt}" dur="{DUR}s" repeatCount="indefinite"/>')
            smil_s = c.smil(f'<animateTransform attributeName="transform" type="scale" values="{";".join(vals_s)}" keyTimes="{kt}" dur="{DUR}s" repeatCount="indefinite"/>')
            x0, y0 = vals_t[0].split(",")
            item = (f'<g transform="translate({x0} {y0})" opacity="{vals_o[0]}">{smil}'
                    f'<g transform="scale({vals_s[0]})">{smil_s}<use href="#ball-{slug}"/></g></g>')
            back.append(item)
            front.append(item)
        clip_b, clip_f = c.uid("cb"), c.uid("cf")
        c.defs.append(f'<clipPath id="{clip_b}"><rect x="-260" y="-200" width="520" height="200"/></clipPath>'
                      f'<clipPath id="{clip_f}"><rect x="-260" y="0" width="520" height="200"/></clipPath>')
        track_back = f'<path d="M{-rx} 0A{rx} {ry} 0 0 1 {rx} 0" fill="none" stroke="{col}" stroke-opacity=".22" stroke-width="1.4" stroke-dasharray="2 6"/>'
        track_front = f'<path d="M{rx} 0A{rx} {ry} 0 0 1 {-rx} 0" fill="none" stroke="{col}" stroke-opacity=".55" stroke-width="1.6"/>'
        hub = (f'<ellipse rx="{rx - 30}" ry="{ry - 12}" fill="url(#hubg)"/>'
               + c.text(0, 2, str(len(slugs)), "b8", 30, TEXT, "middle")
               + c.text(0, 20, "TOOLS", "fm", 10, MUTED, "middle", 2))
        c.add(f'<g transform="translate({cx} {cy}) rotate({tilt})">{track_back}'
              f'<g clip-path="url(#{clip_b})">{"".join(back)}</g>'
              f'<g transform="rotate({-tilt})">{hub}</g>{track_front}'
              f'<g clip-path="url(#{clip_f})">{"".join(front)}</g></g>')
    # legend of names under rings
    for (title, col, slugs), cx in zip(PROFILE["stack"], centers):
        names = [icon_info(s)[0] for s in slugs]
        line1, line2 = " · ".join(names[:6]), " · ".join(names[6:])
        sz = min(fit_size(line1, "b5", 13, 380), fit_size(line2, "b5", 13, 380))
        c.add(c.text(cx, 452, line1, "b5", sz, MUTED, "middle"), c.text(cx, 472, line2, "b5", sz, MUTED, "middle"))
    return c


# ════════════════════════════════════════════════════════════════════════════
#  (4a) GitHub stats — isometric bars + flipping rank coin
# ════════════════════════════════════════════════════════════════════════════
def iso_box(x, y_floor, w, d, h, col, cls=""):
    """Isometric bar: front face w wide, depth d going up-right. Returns svg group."""
    dx, dy = d, -d * .55
    top = y_floor - h
    front = f"M{f(x)} {f(y_floor)}V{f(top)}H{f(x + w)}V{f(y_floor)}Z"
    side = f"M{f(x + w)} {f(y_floor)}V{f(top)}L{f(x + w + dx)} {f(top + dy)}V{f(y_floor + dy)}Z"
    roof = f"M{f(x)} {f(top)}L{f(x + dx)} {f(top + dy)}H{f(x + w + dx)}L{f(x + w)} {f(top)}Z"
    return (f'<g class="{cls}"><path d="{front}" fill="url(#bf-{col[1:]})"/><path d="{side}" fill="{mix(col, "#000", .45)}"/>'
            f'<path d="{roof}" fill="{mix(col, "#FFF", .35)}"/></g>')


def card_stats(D):
    W, H = W_HALF, 360
    c = Card("stats", W, H, "GitHub stats", sample="github" in D["sample"])
    c.add(c.heading(32, 52, "04", "GitHub Stats"))
    metrics = [("COMMITS", D["commits"], TANGERINE), ("PRS", D["prs"], BUTTER), ("ISSUES", D["issues"], SAGE),
               ("STARS", D["stars"], BLUSH), ("CONTRIB", D["contributed"], TEXT)]
    mx = max(v for _, v, _ in metrics) or 1
    floor_y, x0, bw, dep, gap = 292, 52, 34, 18, 66
    # floor plane
    fl_x1 = x0 - 16
    fl_x2 = x0 + gap * (len(metrics) - 1) + bw + 16
    dx, dy = 40, -22
    c.add(f'<path d="M{fl_x1} {floor_y + 6}L{fl_x1 + dx} {floor_y + 6 + dy}H{fl_x2 + dx}L{fl_x2} {floor_y + 6}Z" fill="#15171A" stroke="{BORDER}"/>')
    for k in range(1, 6):
        xx = fl_x1 + (fl_x2 - fl_x1) * k / 6
        c.add(f'<line x1="{f(xx)}" y1="{floor_y + 6}" x2="{f(xx + dx)}" y2="{floor_y + 6 + dy}" stroke="{BORDER}" stroke-width=".8"/>')
    c.s(".bar{transform-box:fill-box;transform-origin:50% 100%}.val{transform-box:fill-box}")
    c.a(".bar{animation:grow 1.3s cubic-bezier(.2,.9,.25,1.05) var(--d) both}@keyframes grow{from{transform:scaleY(0)}to{transform:scaleY(1)}}"
        ".val{animation:pop .5s cubic-bezier(.3,1.6,.5,1) var(--d) both}@keyframes pop{from{opacity:0;transform:translateY(8px) scale(.6)}to{opacity:1;transform:none}}")
    for k, (lab, v, col) in enumerate(metrics):
        c.defs.append(f'<linearGradient id="bf-{col[1:]}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{col}"/>'
                      f'<stop offset="1" stop-color="{mix(col, "#000", .3)}"/></linearGradient>')
        h = 18 + 158 * math.log10(1 + v) / math.log10(1 + mx)
        x = x0 + k * gap
        d = .15 + k * .12
        c.add(f'<g class="bar" style="--d:{d:.2f}s">{iso_box(x, floor_y, bw, dep, h, col)}</g>')
        c.add(c.text(x + bw / 2 + dep / 2, floor_y - h - dep * .55 - 10, fmt_num(v), "b7", 17, TEXT, "middle",
                     cls="val", extra=f' style="--d:{d + 1.0:.2f}s"'))
        c.add(c.text(x + bw / 2, floor_y + 32, lab, "fm", 10.5, MUTED, "middle", 1))

    # rank coin
    rank, p = rank_of(D)
    ccx, ccy, cr = 498, 178, 70
    c.defs.append('<radialGradient id="gold" cx=".38" cy=".32" r=".8"><stop offset="0" stop-color="#FFF4C8"/>'
                  '<stop offset=".45" stop-color="#FFD45C"/><stop offset="1" stop-color="#B9822A"/></radialGradient>'
                  '<linearGradient id="goldr" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#FFE8A0"/>'
                  '<stop offset=".5" stop-color="#C99236"/><stop offset="1" stop-color="#7A5216"/></linearGradient>')
    c.s(".coin{transform-box:fill-box;transform-origin:center}")
    c.a(".coin{animation:flip 6s ease-in-out infinite}@keyframes flip{0%,72%{transform:scaleX(1)}79%{transform:scaleX(.04)}"
        "86%{transform:scaleX(1)}93%{transform:scaleX(.04)}100%{transform:scaleX(1)}}"
        ".shine2{animation:shine2 6s ease-in-out infinite}@keyframes shine2{0%,70%{opacity:0}80%{opacity:.9}100%{opacity:0}}")
    ticks = "".join(f'<line x1="{f(ccx + (cr - 6) * math.cos(a))}" y1="{f(ccy + (cr - 6) * math.sin(a))}" '
                    f'x2="{f(ccx + (cr - 2) * math.cos(a))}" y2="{f(ccy + (cr - 2) * math.sin(a))}" stroke="#8A5E1C" stroke-width="1.4"/>'
                    for a in [i * math.pi / 18 for i in range(36)])
    rs = 58 if len(rank) == 1 else 46
    c.add(f'<ellipse cx="{ccx}" cy="{ccy + cr + 26}" rx="{cr * .8}" ry="8" fill="#000" opacity=".45"/>'
          f'<g class="coin"><circle cx="{ccx + 5}" cy="{ccy + 3}" r="{cr}" fill="#7A5216"/>'
          f'<circle cx="{ccx}" cy="{ccy}" r="{cr}" fill="url(#goldr)"/>{ticks}'
          f'<circle cx="{ccx}" cy="{ccy}" r="{cr - 11}" fill="url(#gold)" stroke="#9A6A22" stroke-width="1.5"/>'
          + c.text(ccx + 1.5, ccy + rs * .36 + 1.5, rank, "b8", rs, "#FFF3C2", "middle", -1)
          + c.text(ccx, ccy + rs * .36, rank, "b8", rs, "#6B4310", "middle", -1)
          + f'<ellipse class="shine2" cx="{ccx - 22}" cy="{ccy - 28}" rx="22" ry="10" fill="#FFF" opacity="0" transform="rotate(-30 {ccx - 22} {ccy - 28})"/>'
          + "</g>")
    c.add(c.text(ccx, 296, "RANK", "fm", 11, MUTED, "middle", 2),
          c.text(ccx, 322, f"top {max(p, .1):.1f}%" if p <= 50 else "just getting started", "b7", 18 if p <= 50 else 15, BUTTER, "middle"))
    return c


# ════════════════════════════════════════════════════════════════════════════
#  (4b) Most used languages — tilted 3D donut
# ════════════════════════════════════════════════════════════════════════════
LANG_COLORS = [TANGERINE, BUTTER, SAGE, BLUSH, "#F3EEE6", "#C8A27A", "#6E8F5A"]


def card_languages(D):
    W, H = W_HALF, 360
    c = Card("languages", W, H, "Most used languages", sample="github" in D["sample"])
    c.add(c.heading(32, 52, "04", "Most Used Languages"))
    langs = sorted(D["languages"].items(), key=lambda kv: -kv[1])
    total = sum(v for _, v in langs) or 1
    top = langs[:6]
    other = total - sum(v for _, v in top)
    if other / total > .005:
        top.append(("Other", other))
    cx, cy, rx, ry, depth, inner = 178, 196, 132, 74, 22, .56
    irx, iry = rx * inner, ry * inner

    def pt(a, sx, sy, dyy=0):
        return cx + sx * math.cos(a), cy + sy * math.sin(a) + dyy

    def arc(a0, a1, sx, sy, dyy=0, sweep=1):
        x1, y1 = pt(a1, sx, sy, dyy)
        large = 1 if abs(a1 - a0) > math.pi else 0
        return f"A{f(sx)} {f(sy)} 0 {large} {sweep} {f(x1)} {f(y1)}"

    def clip_iv(a0, a1, lo, hi):
        out = []
        for off in (0, 2 * math.pi, -2 * math.pi):
            s, e = max(a0, lo + off), min(a1, hi + off)
            if e - s > 1e-4:
                out.append((s, e))
        return out

    c.s(".sl,.lift{transform-box:fill-box}")
    c.a(".sl{animation:drop 1s cubic-bezier(.25,1.5,.5,1) var(--d) both}@keyframes drop{from{opacity:0;transform:translateY(-70px)}to{opacity:1;transform:none}}"
        ".lift{animation:lift 5s ease-in-out 2.4s infinite}@keyframes lift{0%,55%,100%{transform:none}70%,85%{transform:translateY(-12px)}}"
        ".lg{animation:lg .6s ease-out var(--d) both}@keyframes lg{from{opacity:0;transform:translateX(12px)}to{opacity:1;transform:none}}")
    c.add(f'<ellipse cx="{cx}" cy="{cy + depth + 16}" rx="{rx * .95}" ry="{ry * .5}" fill="#000" opacity=".4"/>')
    a = -math.pi / 2 - .35
    slices = []
    for i, (name, v) in enumerate(top):
        span = 2 * math.pi * v / total
        a0, a1 = a, a + span
        a = a1
        col = LANG_COLORS[i % len(LANG_COLORS)]
        dark, darker = mix(col, "#000", .38), mix(col, "#000", .55)
        parts = []
        for s, e in clip_iv(a0, a1, math.pi, 2 * math.pi):          # inner back wall (seen through hole)
            x0_, y0_ = pt(s, irx, iry)
            x1_, y1_ = pt(e, irx, iry, depth)
            parts.append(f'<path d="M{f(x0_)} {f(y0_)}{arc(s, e, irx, iry)}L{f(x1_)} {f(y1_)}{arc(e, s, irx, iry, depth, 0)}Z" fill="{darker}"/>')
        for s, e in clip_iv(a0, a1, 0, math.pi):                    # outer front wall
            x0_, y0_ = pt(s, rx, ry)
            x1_, y1_ = pt(e, rx, ry, depth)
            parts.append(f'<path d="M{f(x0_)} {f(y0_)}{arc(s, e, rx, ry)}L{f(x1_)} {f(y1_)}{arc(e, s, rx, ry, depth, 0)}Z" fill="{dark}"/>')
        if span > 2 * math.pi - 1e-3:
            a1 -= 1e-3
        ox0, oy0 = pt(a0, rx, ry)
        ix1, iy1 = pt(a1, irx, iry)
        top_d = (f"M{f(ox0)} {f(oy0)}{arc(a0, a1, rx, ry)}L{f(ix1)} {f(iy1)}{arc(a1, a0, irx, iry, 0, 0)}Z")
        parts.append(f'<path d="{top_d}" fill="{col}" stroke="{BG}" stroke-width="1.2" stroke-linejoin="round"/>')
        inner_g = "".join(parts)
        if i == 0:
            inner_g = f'<g class="lift">{inner_g}</g>'
        slices.append(f'<g class="sl" style="--d:{.1 + i * .14:.2f}s">{inner_g}</g>')
    c.add("".join(slices))
    # legend
    lx, ly = 352, 104
    for i, (name, v) in enumerate(top):
        col = LANG_COLORS[i % len(LANG_COLORS)]
        y = ly + i * 32
        pc = 100 * v / total
        nm = name if tw(name, "b5", 16) < 160 else name[:14] + "…"
        c.add(f'<g class="lg" style="--d:{.6 + i * .1:.2f}s"><rect x="{lx}" y="{y - 12}" width="14" height="14" rx="4" fill="{col}"/>'
              + c.text(lx + 26, y, nm, "b5", 16, TEXT)
              + c.text(W - 34, y, f"{pc:.1f}%", "fm", 14, MUTED, "end")
              + f'<rect x="{lx + 26}" y="{y + 7}" width="{f((W - 34 - lx - 26) * pc / 100)}" height="2" rx="1" fill="{col}" opacity=".55"/></g>')
    return c


# ════════════════════════════════════════════════════════════════════════════
#  (5) Streak
# ════════════════════════════════════════════════════════════════════════════
FLAME = ("M0 -30C6 -20 16 -14 16 0C16 10 9 17 0 17C-9 17-16 10-16 0C-16-8-11-12-8-18C-7-11-4-8-1-7C-3-15-2-23 0-30Z")
FLAME_IN = "M0 -10C3 -5 8 -2 8 4C8 9 4 12 0 12C-4 12-8 9-8 4C-8 0-5-3-3-6C-2-3 0-2 1-2C0-5 0-8 0-10Z"


def card_streak(D):
    W, H = W_FULL, 300
    c = Card("streak", W, H, "Contribution streak", sample="github" in D["sample"])
    c.add(c.heading(48, 58, "05", "Streak", "since " + fmt_date(D["created"])))
    (cn, cs, ce), (ln, ls_, le) = D["current"], D["longest"]
    cols = [213, 640, 1067]
    c.add(f'<line x1="426" y1="100" x2="426" y2="268" stroke="{BORDER}"/><line x1="853" y1="100" x2="853" y2="268" stroke="{BORDER}"/>')
    c.s(".fade{transform-box:fill-box}")
    c.a(".fade{animation:fade .9s cubic-bezier(.2,.8,.2,1) var(--d,0s) both}"
        "@keyframes fade{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}")
    for x, num, lab, rng, col, d in [(cols[0], fmt_num(D["total_all"]), "Total Contributions",
                                      f"{fmt_date(D['created'])} – Present", TEXT, .1),
                                     (cols[2], f"{ln}", "Longest Streak",
                                      f"{fmt_date(ls_)} – {fmt_date(le)}" if ln else "—", TEXT, .3)]:
        c.add(f'<g class="fade" style="--d:{d}s">' + c.text(x, 178, num, "b8", 50, col, "middle", -1)
              + c.text(x, 214, lab, "b7", 18, TEXT, "middle") + c.text(x, 242, rng, "fm", 13, MUTED, "middle") + "</g>")
    # current streak: progress ring + flame
    rcx, rcy, rr = 640, 156, 52
    ratio = 1 if not ln else min(1, cn / ln)
    circ = 2 * math.pi * rr
    c.defs.append(f'<linearGradient id="fl" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="{TANGERINE}"/>'
                  f'<stop offset="1" stop-color="{BUTTER}"/></linearGradient>')
    c.s(".flame{transform-box:fill-box;transform-origin:50% 100%}")
    c.a(f".prog{{animation:prog 1.8s cubic-bezier(.3,.8,.2,1) .3s both}}@keyframes prog{{from{{stroke-dashoffset:{circ:.1f}}}}}"
        ".flame{animation:flick 1.4s ease-in-out infinite alternate}"
        "@keyframes flick{0%{transform:scale(1,1) skewX(0)}35%{transform:scale(.94,1.07) skewX(3deg)}70%{transform:scale(1.04,.95) skewX(-3deg)}100%{transform:scale(.97,1.04) skewX(1deg)}}")
    c.add(f'<circle cx="{rcx}" cy="{rcy}" r="{rr}" fill="none" stroke="#1E2024" stroke-width="7"/>'
          f'<circle class="prog" cx="{rcx}" cy="{rcy}" r="{rr}" fill="none" stroke="{TANGERINE}" stroke-width="7" stroke-linecap="round" '
          f'stroke-dasharray="{circ:.1f}" stroke-dashoffset="{circ * (1 - ratio):.1f}" transform="rotate(-90 {rcx} {rcy})"/>'
          f'<circle cx="{rcx}" cy="{rcy - rr}" r="17" fill="{BG}"/>'
          f'<g transform="translate({rcx} {rcy - rr + 6}) scale(.78)"><g class="flame"><path d="{FLAME}" fill="url(#fl)"/>'
          f'<path d="{FLAME_IN}" fill="#FFF3C9" opacity=".85"/></g></g>'
          + c.text(rcx, rcy + 16, str(cn), "b8", 44, TEXT, "middle", -1)
          + c.text(rcx, 242, "Current Streak", "b7", 18, TANGERINE, "middle")
          + c.text(rcx, 266, f"{fmt_date(cs)} – {fmt_date(ce, False) if ce == TODAY else fmt_date(ce)}" if cn else "start one today",
                   "fm", 13, MUTED, "middle"))
    return c


# ════════════════════════════════════════════════════════════════════════════
#  (6) Contribution Tetris
# ════════════════════════════════════════════════════════════════════════════
def card_tetris(D):
    W, H = W_FULL, 380
    c = Card("tetris", W, H, "Contribution Tetris", sample="github" in D["sample"])
    weeks = D["weeks"][-53:]
    cells = []
    for ci, wk in enumerate(weeks):
        for day, cnt in wk:
            cells.append((ci, (day.weekday() + 1) % 7, day, cnt))
    ncol = len(weeks)
    th = heat_thresholds([x[3] for x in cells])
    step, cs = 20, 16
    gw = ncol * step - (step - cs)
    x0, gy = (W - gw) // 2 + 14, 172
    total = sum(x[3] for x in cells)
    c.add(c.heading(48, 58, "06", "Contribution Tetris", f"{fmt_num(total)} contributions · last 12 months"))

    T = 16.0
    P = lambda t: f"{100 * t / T:.3f}%"     # noqa: E731
    tc = lambda ci: .35 + ci * (7.0 / max(1, ncol - 1))   # noqa: E731
    # ---- crane ---------------------------------------------------------------
    rail_y, claw_y = 106, 150
    rx1, rx2 = x0 - 34, x0 + gw + 34
    c.add(f'<rect x="{rx1}" y="{rail_y - 4}" width="{rx2 - rx1}" height="8" rx="4" fill="#1C1E22" stroke="{BORDER}"/>')
    for k in range(0, ncol + 1, 4):
        xx = x0 + k * step - 2
        c.add(f'<line x1="{xx}" y1="{rail_y - 4}" x2="{xx}" y2="{rail_y + 4}" stroke="{BORDER}"/>')
    c.add(f'<rect x="{rx1 - 6}" y="{rail_y - 9}" width="8" height="18" rx="2" fill="#2A2D32"/>'
          f'<rect x="{rx2 - 2}" y="{rail_y - 9}" width="8" height="18" rx="2" fill="#2A2D32"/>')
    cx0 = x0 + cs / 2
    span = (ncol - 1) * step
    c.a(f".crane{{animation:crane {T}s linear infinite}}@keyframes crane{{0%,{P(tc(0))}{{transform:translateX(0)}}"
        f"{P(tc(ncol - 1))},{P(8.0)}{{transform:translateX({span}px)}}{P(12.4)},100%{{transform:translateX(0)}}}}"
        f".held{{animation:held {T}s linear infinite}}@keyframes held{{0%,{P(tc(ncol - 1) + .3)}{{opacity:1}}{P(tc(ncol - 1) + .4)},{P(15.6)}{{opacity:0}}{P(15.7)},100%{{opacity:1}}}}"
        f".cable{{transform-box:fill-box;transform-origin:50% 0;animation:cable .27s ease-in-out infinite alternate}}"
        f"@keyframes cable{{to{{transform:scaleY(.82)}}}}")
    # static position = last column (final frame: grid full, crane parked at the end)
    park = f' transform="translate({span} 0)"' if STATIC else ""
    c.add(f'<g class="crane"{park}>'
          f'<rect x="{f(cx0 - 19)}" y="{rail_y - 11}" width="38" height="16" rx="4" fill="{BUTTER}"/>'
          f'<rect x="{f(cx0 - 15)}" y="{rail_y - 7}" width="30" height="3" rx="1.5" fill="#B8912C"/>'
          f'<circle cx="{f(cx0 - 11)}" cy="{rail_y + 6}" r="3.4" fill="#2A2D32" stroke="{BUTTER}" stroke-width="1.4"/>'
          f'<circle cx="{f(cx0 + 11)}" cy="{rail_y + 6}" r="3.4" fill="#2A2D32" stroke="{BUTTER}" stroke-width="1.4"/>'
          f'<g class="cable"><line x1="{f(cx0)}" y1="{rail_y + 5}" x2="{f(cx0)}" y2="{claw_y - 8}" stroke="{MUTED}" stroke-width="1.6"/></g>'
          f'<path d="M{f(cx0 - 12)} {claw_y - 8}H{f(cx0 + 12)}M{f(cx0 - 10)} {claw_y - 8}L{f(cx0 - 13)} {claw_y + 6}L{f(cx0 - 9)} {claw_y + 12}'
          f'M{f(cx0 + 10)} {claw_y - 8}L{f(cx0 + 13)} {claw_y + 6}L{f(cx0 + 9)} {claw_y + 12}" fill="none" stroke="{BUTTER}" '
          f'stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>'
          f'<rect class="held" x="{f(cx0 - 7)}" y="{claw_y - 4}" width="14" height="14" rx="3" fill="{TANGERINE}"/></g>')

    # ---- well (static faint slots) -------------------------------------------
    well = "".join(f'<rect x="{x0 + ci * step}" y="{gy + r * step}" width="{cs}" height="{cs}" rx="3.5" fill="none" stroke="#1C1E22"/>'
                   for ci, r, _d, _n in cells)
    c.add(f"<g>{well}</g>")
    # ---- columns drop -----------------------------------------------------
    c.s(".cl{transform-box:fill-box;transform-origin:center}")
    for r in range(7):
        t0 = 12.0 + r * .11
        c.a(f".r{r}{{animation:r{r} {T}s linear infinite}}@keyframes r{r}{{0%,{P(t0)}{{transform:none;opacity:1}}"
            f"{P(t0 + .2)}{{transform:scale(1.45);opacity:1}}{P(t0 + .42)},100%{{transform:scale(.1);opacity:0}}}}")
    cols = {}
    for ci, r, day, cnt in cells:
        lv = heat_level(cnt, th)
        cols.setdefault(ci, []).append(
            f'<rect class="cl r{r}" x="{x0 + ci * step}" y="{gy + r * step}" width="{cs}" height="{cs}" rx="3.5" fill="{HEAT[lv]}"/>')
    for ci in range(ncol):
        t = tc(ci)
        c.a(f".c{ci}{{animation:c{ci} {T}s linear infinite}}@keyframes c{ci}{{0%,{P(t)}{{opacity:0;transform:translateY(-34px);"
            f"animation-timing-function:cubic-bezier(.55,0,1,.6)}}{P(t + .05)}{{opacity:1}}"
            f"{P(t + .4)}{{transform:translateY(0);animation-timing-function:ease-out}}{P(t + .5)}{{transform:translateY(-5px);"
            f"animation-timing-function:ease-in}}{P(t + .6)},100%{{transform:translateY(0);opacity:1}}}}")
        c.add(f'<g class="c{ci}">{"".join(cols.get(ci, []))}</g>')

    # ---- light sweep through squares (mask) ---------------------------------
    mask_cells = "".join(f'<rect x="{x0 + ci * step}" y="{gy + r * step}" width="{cs}" height="{cs}" rx="3.5" fill="#FFF"/>'
                         for ci, r, _d, _n in cells)
    c.defs.append(f'<mask id="cm" maskUnits="userSpaceOnUse" x="0" y="0" width="{W}" height="{H}">{mask_cells}</mask>'
                  '<linearGradient id="swg" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#FFF" stop-opacity="0"/>'
                  '<stop offset=".5" stop-color="#FFF8EC" stop-opacity=".6"/><stop offset="1" stop-color="#FFF" stop-opacity="0"/></linearGradient>')
    c.a(f".sweep{{animation:sweep {T}s linear infinite}}@keyframes sweep{{0%,{P(8.1)}{{transform:translateX(0) skewX(-20deg);opacity:0}}"
        f"{P(8.3)}{{opacity:1}}{P(10.9)}{{opacity:1}}{P(11.1)},100%{{transform:translateX({gw + 260}px) skewX(-20deg);opacity:0}}}}")
    c.add(f'<g mask="url(#cm)"><rect class="sweep" x="{x0 - 200}" y="{gy - 10}" width="160" height="{7 * step + 20}" '
          f'fill="url(#swg)" opacity="0"/></g>')

    # ---- labels -------------------------------------------------------------
    for r, lab in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        c.add(c.text(x0 - 12, gy + r * step + 12.5, lab, "fm", 11.5, MUTED, "end"))
    last_x, last_m = -99, None
    for ci, wk in enumerate(weeks):
        first = wk[0][0]
        if first.month != last_m:
            xx = x0 + ci * step
            if xx - last_x > 34 and (ci == 0 or first.day <= 7):
                c.add(c.text(xx, gy + 7 * step + 18, first.strftime("%b"), "fm", 11.5, MUTED))
                last_x = xx
            last_m = first.month
    ly = H - 30
    c.add(c.text(x0, ly + 12, f"{fmt_num(D['year_total'])} contributions in the last year", "fm", 12, MUTED))
    lx = x0 + gw - 6 * 18 - tw("More", "fm", 12) - 8
    c.add(c.text(lx - 8, ly + 12, "Less", "fm", 12, MUTED, "end"))
    for k, col in enumerate(HEAT):
        c.add(f'<rect x="{lx + k * 18}" y="{ly}" width="14" height="14" rx="3" fill="{col}" stroke="#ffffff10"/>')
    c.add(c.text(lx + 6 * 18 + 4, ly + 12, "More", "fm", 12, MUTED))

    # ---- today pulse + busiest-day tooltip ----------------------------------
    by_day = {d: (ci, r, n) for ci, r, d, n in cells}
    if TODAY in by_day:
        ci, r, _n = by_day[TODAY]
        tx_, ty_ = x0 + ci * step, gy + r * step
        c.s(".today{transform-box:fill-box;transform-origin:center}")
        c.a(".today{animation:today 1.6s ease-out infinite}@keyframes today{0%{transform:scale(1);opacity:1}100%{transform:scale(1.9);opacity:0}}")
        c.add(f'<rect class="today" x="{tx_ - 1}" y="{ty_ - 1}" width="{cs + 2}" height="{cs + 2}" rx="4.5" fill="none" stroke="{TANGERINE}" stroke-width="2"/>'
              f'<rect x="{tx_ - 1}" y="{ty_ - 1}" width="{cs + 2}" height="{cs + 2}" rx="4.5" fill="none" stroke="{TANGERINE}" stroke-width="1.4"/>')
    best = max(cells, key=lambda x: x[3])
    if best[3] > 0:
        ci, r, day, n = best
        bx, byy = x0 + ci * step + cs / 2, gy + r * step
        label = f"{n} contributions · {day.strftime('%a, %b %-d')}"
        tw_ = tw(label, "fm", 12) + 22
        tx = min(max(bx - tw_ / 2, x0 - 4), x0 + gw + 4 - tw_)
        tyy = byy - 40
        c.a(f".tip{{animation:tip {T}s ease-out infinite}}@keyframes tip{{0%,{P(8.2)}{{opacity:0;transform:translateY(6px)}}"
            f"{P(8.6)},{P(11.7)}{{opacity:1;transform:none}}{P(12.0)},100%{{opacity:0;transform:translateY(6px)}}}}")
        c.add(f'<g class="tip"><path d="{rrect_path(tx, tyy, tw_, 28, 8)}" fill="{TEXT}"/>'
              f'<path d="M{f(bx - 6)} {f(tyy + 28)}L{f(bx)} {f(tyy + 35)}L{f(bx + 6)} {f(tyy + 28)}Z" fill="{TEXT}"/>'
              + c.text(tx + 11, tyy + 18.5, label, "fm", 12, INK) + "</g>")
    return c


# ════════════════════════════════════════════════════════════════════════════
#  (7) Contribution activity — 60-day 3D ribbon
# ════════════════════════════════════════════════════════════════════════════
def card_activity(D):
    W, H = W_FULL, 400
    c = Card("activity", W, H, "Contribution activity — last 60 days", sample="github" in D["sample"])
    days = [TODAY - dt.timedelta(days=59 - i) for i in range(60)]
    vals = [D["days"].get(d, 0) for d in days]
    mx = max(vals) or 1
    c.add(c.heading(48, 58, "07", "Contribution Activity", f"last 60 days · {sum(vals)} contributions"))
    xa, xb, floor = 104, 1150, 326
    hmax = 170
    ddx, ddy = 30, -18
    xs = [xa + (xb - xa) * i / 59 for i in range(60)]
    ys = [floor - hmax * v / mx for v in vals]
    # floor grid
    g = [f'<path d="M{xa} {floor}L{xa + ddx} {floor + ddy}H{xb + ddx}L{xb} {floor}Z" fill="#14161A" stroke="{BORDER}"/>']
    for i in range(0, 60, 5):
        g.append(f'<line x1="{f(xs[i])}" y1="{floor}" x2="{f(xs[i] + ddx)}" y2="{floor + ddy}" stroke="{BORDER}" stroke-width=".8"/>')
    for k in (1, 2):
        t = k / 3
        g.append(f'<line x1="{f(xa + ddx * t)}" y1="{f(floor + ddy * t)}" x2="{f(xb + ddx * t)}" y2="{f(floor + ddy * t)}" stroke="{BORDER}" stroke-width=".8"/>')
    for k in range(4):                                       # back wall guide lines
        yy = floor + ddy - hmax * k / 3
        g.append(f'<line x1="{xa + ddx}" y1="{f(yy)}" x2="{xb + ddx}" y2="{f(yy)}" stroke="{BORDER}" stroke-width=".7" stroke-dasharray="2 6"/>')
        g.append(c.text(xa - 14, floor - hmax * k / 3 + 4, str(round(mx * k / 3)), "fm", 11, MUTED, "end"))
    c.add("".join(g))
    # roof quads
    roof = []
    for i in range(59):
        h = (vals[i] + vals[i + 1]) / 2 / mx
        col = mix(BUTTER, TANGERINE, min(1, h * 1.15))
        shade = mix(col, "#000", .12 if ys[i + 1] < ys[i] else 0)
        roof.append(f'<path d="M{f(xs[i])} {f(ys[i])}L{f(xs[i + 1])} {f(ys[i + 1])}L{f(xs[i + 1] + ddx)} {f(ys[i + 1] + ddy)}'
                    f'L{f(xs[i] + ddx)} {f(ys[i] + ddy)}Z" fill="{shade}" stroke="{shade}" stroke-width=".6" stroke-linejoin="round"/>')
    side = (f'<path d="M{f(xs[-1])} {floor}V{f(ys[-1])}L{f(xs[-1] + ddx)} {f(ys[-1] + ddy)}V{floor + ddy}Z" fill="#8A4A1E"/>')
    line_pts = " ".join(f"{f(x)},{f(y)}" for x, y in zip(xs, ys))
    front = (f'<path d="M{xa} {floor}L' + "L".join(f"{f(x)} {f(y)}" for x, y in zip(xs, ys)) + f'L{xb} {floor}Z" fill="url(#ribf)"/>'
             f'<polyline points="{line_pts}" fill="none" stroke="#FFE7B0" stroke-width="1.6" stroke-linejoin="round"/>')
    c.defs.append(f'<linearGradient id="ribf" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{TANGERINE}"/>'
                  f'<stop offset=".6" stop-color="#C4581F"/><stop offset="1" stop-color="#3A1E10"/></linearGradient>')
    c.s(".rib{transform-box:fill-box;transform-origin:50% 100%}")
    c.a(".rib{animation:rise 1.6s cubic-bezier(.2,.9,.2,1.04) .2s both}@keyframes rise{from{transform:scaleY(0)}to{transform:scaleY(1)}}")
    c.add(f'<g class="rib">{"".join(roof)}{side}{front}</g>')
    # dot riding the ridge
    ridge = "M" + "L".join(f"{f(x + ddx / 2)} {f(y + ddy / 2)}" for x, y in zip(xs, ys))
    c.add(f'<path id="ridge" d="{ridge}" fill="none"/>')
    if STATIC:
        c.add(f'<circle cx="{f(xs[-1] + ddx / 2)}" cy="{f(ys[-1] + ddy / 2)}" r="6" fill="{TEXT}" stroke="{TANGERINE}" stroke-width="3"/>')
    else:
        c.add(f'<g opacity="0"><animate attributeName="opacity" values="0;1" begin="1.8s" dur=".3s" fill="freeze"/>'
              f'<circle r="11" fill="{BUTTER}" opacity=".25"/><circle r="6" fill="{TEXT}" stroke="{TANGERINE}" stroke-width="3"/>'
              f'<animateMotion dur="9s" begin="1.8s" repeatCount="indefinite" calcMode="linear"><mpath href="#ridge"/></animateMotion></g>')
    # peak tag
    pi = max(range(60), key=lambda i: vals[i])
    px, py = xs[pi] + ddx / 2, ys[pi] + ddy / 2
    label = f"peak · {vals[pi]} on {days[pi].strftime('%b %-d')}"
    lw = tw(label, "fm", 12) + 22
    lx = min(max(px - lw / 2, 60), W - 60 - lw)
    ly = max(py - 46, 78)
    c.a(".peak{animation:fade .6s ease-out 1.7s both}@keyframes fade{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}")
    c.add(f'<g class="peak"><line x1="{f(px)}" y1="{f(ly + 28)}" x2="{f(px)}" y2="{f(py - 8)}" stroke="{TEXT}" stroke-width="1.2" stroke-dasharray="2 3"/>'
          f'<path d="{rrect_path(lx, ly, lw, 28, 8)}" fill="{TEXT}"/>' + c.text(lx + 11, ly + 18.5, label, "fm", 12, INK)
          + f'<circle cx="{f(px)}" cy="{f(py)}" r="4" fill="{TEXT}"/></g>')
    # x labels
    for i in range(0, 60, 10):
        c.add(c.text(xs[i], floor + 26, days[i].strftime("%b %-d"), "fm", 11, MUTED, "middle"))
    c.add(c.text(xs[-1], floor + 26, "today", "fm", 11, TANGERINE, "middle"))
    return c


# ════════════════════════════════════════════════════════════════════════════
#  (8) Trophy cabinet
# ════════════════════════════════════════════════════════════════════════════
METALS = {
    "gold": ["#7A5216", "#C99236", "#FFE9A6", "#FFD45C", "#B9822A", "#7A5216"],
    "silver": ["#50555C", "#9AA1AA", "#FFFFFF", "#D9DDE2", "#8E949C", "#4D5258"],
    "bronze": ["#5E2E14", "#A45A2C", "#FFD0AA", "#E0915A", "#9A5428", "#5E2E14"],
    "steel": ["#2C2F34", "#4A4E55", "#8B9098", "#5D6168", "#3C3F45", "#2A2D31"],
}
CUP = ("M-30 -96H30V-70C30 -46 16 -33 0 -33C-16 -33 -30 -46 -30 -70Z")
CUP_STEM = "M-6 -34H6L9 -16H-9Z"
CUP_BASE = "M-21 -16H21A3 3 0 0 1 24 -13V-8H-24V-13A3 3 0 0 1 -21 -16ZM-28 -8H28A3 3 0 0 1 31 -5V0H-31V-5A3 3 0 0 1 -28 -8Z"


def card_trophies(D):
    W, H = W_FULL, 400
    c = Card("trophies", W, H, "Trophy cabinet", sample="github" in D["sample"])
    c.add(c.heading(48, 58, "08", "Trophy Cabinet", "auto-ranked"))
    spec = [("Commits", D["commits"], (100, 500, 1000), "commits"),
            ("Stars", D["stars"], (10, 50, 200), "stars"),
            ("Pull Requests", D["prs"], (10, 50, 200), "PRs"),
            ("Repositories", D["repos"], (10, 30, 60), "repos"),
            ("Followers", D["followers"], (10, 50, 200), "followers"),
            ("Issues", D["issues"], (5, 25, 100), "issues"),
            ("Experience", round(D["age_years"], 1), (1, 3, 5), "years")]
    rows = []
    for name, v, (b, s, g), unit in spec:
        if v >= g:
            tier, nxt, lo = "gold", None, g
        elif v >= s:
            tier, nxt, lo = "silver", g, s
        elif v >= b:
            tier, nxt, lo = "bronze", s, b
        else:
            tier, nxt, lo = "steel", b, 0
        prog = 1 if nxt is None else (v - lo) / (nxt - lo)
        rows.append((["steel", "bronze", "silver", "gold"].index(tier), prog, name, v, tier, nxt, unit))
    rows.sort(key=lambda r: (-r[0], -r[1]))
    for tier, cols in METALS.items():
        stops = "".join(f'<stop offset="{i / (len(cols) - 1):.2f}" stop-color="{cc}"/>' for i, cc in enumerate(cols))
        anim = c.smil('<animateTransform attributeName="gradientTransform" type="translate" values="0 0;2 0" dur="5s" repeatCount="indefinite"/>')
        c.defs.append(f'<linearGradient id="m-{tier}" x1="0" y1="0" x2="1" y2="0" spreadMethod="reflect">{stops}{anim}</linearGradient>')
    c.defs.append('<linearGradient id="spot" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#FFF4DD" stop-opacity=".22"/>'
                  '<stop offset="1" stop-color="#FFF4DD" stop-opacity="0"/></linearGradient>'
                  '<linearGradient id="ped" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#17191C"/><stop offset=".45" stop-color="#34373D"/>'
                  '<stop offset="1" stop-color="#141618"/></linearGradient>'
                  '<radialGradient id="pool" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#FFE6B0" stop-opacity=".5"/>'
                  '<stop offset="1" stop-color="#FFE6B0" stop-opacity="0"/></radialGradient>')
    c.s(".cup{transform-box:fill-box}.pool{transform-box:fill-box;transform-origin:center}")
    c.a(".cup{animation:float 3.2s ease-in-out var(--d) infinite}@keyframes float{0%,100%{transform:translateY(0)}50%{transform:translateY(-7px)}}"
        ".pool{animation:pool 3.2s ease-in-out var(--d) infinite}@keyframes pool{0%,100%{transform:scale(1);opacity:1}50%{transform:scale(.8);opacity:.6}}"
        ".spot{animation:spot 6s ease-in-out var(--d) infinite}@keyframes spot{0%,100%{opacity:1}50%{opacity:.7}}"
        ".pbar{animation:pbar 1.4s cubic-bezier(.2,.8,.2,1) var(--d) both}@keyframes pbar{from{transform:scaleX(0)}}")
    c.s(".pbar{transform-box:fill-box;transform-origin:0 50%}")
    n = len(rows)
    gap = (W - 120) / n
    for k, (_ti, prog, name, v, tier, nxt, unit) in enumerate(rows):
        cx = 60 + gap * (k + .5)
        d = f"{k * .25:.2f}s"
        mcol = METALS[tier]
        tier_col = {"gold": BUTTER, "silver": "#D9DDE2", "bronze": "#E0915A", "steel": MUTED}[tier]
        # spotlight + lamp
        c.add(f'<g class="spot" style="--d:{d}"><path d="M{f(cx - 12)} 86L{f(cx + 12)} 86L{f(cx + 62)} 270L{f(cx - 62)} 270Z" fill="url(#spot)"/></g>'
              f'<rect x="{f(cx - 14)}" y="80" width="28" height="7" rx="3.5" fill="#2A2D32"/><rect x="{f(cx - 8)}" y="86" width="16" height="2" fill="#FFF4DD" opacity=".8"/>')
        # pedestal (cylinder)
        c.add(f'<ellipse class="pool" style="--d:{d}" cx="{f(cx)}" cy="232" rx="40" ry="8" fill="url(#pool)"/>'
              f'<path d="M{f(cx - 44)} 236V270A44 9 0 0 0 {f(cx + 44)} 270V236Z" fill="url(#ped)"/>'
              f'<ellipse cx="{f(cx)}" cy="236" rx="44" ry="9" fill="#2B2E33" stroke="#3A3E44"/>'
              f'<ellipse cx="{f(cx)}" cy="236" rx="30" ry="5.5" fill="url(#pool)" opacity=".6"/>')
        # cup
        eng = f"#{k + 1}"
        hs = f'stroke="url(#m-{tier})" stroke-width="6" fill="none" stroke-linecap="round"'
        c.add(f'<g class="cup" style="--d:{d}"><g transform="translate({f(cx)} 222)">'
              f'<path d="M-29 -86C-48 -86 -49 -58 -24 -54" {hs}/><path d="M29 -86C48 -86 49 -58 24 -54" {hs}/>'
              f'<path d="{CUP}" fill="url(#m-{tier})"/><path d="{CUP_STEM}" fill="url(#m-{tier})"/>'
              f'<path d="{CUP_BASE}" fill="url(#m-{tier})"/>'
              f'<rect x="-30" y="-96" width="60" height="4" rx="2" fill="{mcol[2]}" opacity=".55"/>'
              + c.text(.8, -57.2, eng, "b8", 18, mcol[2], "middle") + c.text(0, -58, eng, "b8", 18, mcol[0], "middle")
              + "</g></g>")
        # labels + progress
        c.add(c.text(cx, 304, name, "b7", 16, TEXT, "middle"),
              c.text(cx, 324, f"{fmt_num(v) if isinstance(v, int) else v} {unit}", "fm", 12, MUTED, "middle"))
        bw = min(124, gap - 30)
        c.add(f'<rect x="{f(cx - bw / 2)}" y="340" width="{f(bw)}" height="6" rx="3" fill="#1E2024"/>'
              f'<rect class="pbar" style="--d:{d}" x="{f(cx - bw / 2)}" y="340" width="{f(max(6, bw * prog))}" height="6" rx="3" fill="{tier_col}"/>')
        nxt_lab = "max tier" if nxt is None else f"{round(100 * prog)}% to {['bronze', 'silver', 'gold'][['steel', 'bronze', 'silver'].index(tier)]}"
        c.add(c.text(cx, 368, f"{tier.upper() if tier != 'steel' else 'UNRANKED'} · {nxt_lab}", "fm", 10.5, tier_col, "middle", .5))
    return c


# ════════════════════════════════════════════════════════════════════════════
#  (9) GitHub achievements — hexagon badges with original glyphs
# ════════════════════════════════════════════════════════════════════════════
# (fill path, stroke path) in a 24×24 box — drawn for this profile, not GitHub's art
ACH_ART = {
    "pull-shark": ("M4 17.5C8 15.5 10 10.5 11 3.5c3.2 3 7 8.6 8 14Z",
                   "M2 21c2 0 2-1.6 4-1.6S8 21 10 21s2-1.6 4-1.6 2 1.6 4 1.6 2-1.6 4-1.6"),
    "starstruck": ("M12 2.5l2.9 6 6.6.9-4.8 4.6 1.2 6.5L12 17.4l-5.9 3.1 1.2-6.5L2.5 9.4l6.6-.9Z", ""),
    "pair-extraordinaire": ("M8.5 3.5a3.6 3.6 0 1 1 0 7.2 3.6 3.6 0 0 1 0-7.2Zm7 0a3.6 3.6 0 1 1 0 7.2 3.6 3.6 0 0 1 0-7.2Z"
                            "M2 20.5c0-4 2.9-7.2 6.5-7.2s6.5 3.2 6.5 7.2ZM16.5 13.3c3.6 0 5.5 3.2 5.5 7.2h-5.4c0-2.7-.8-5-2.3-6.6.6-.4 1.3-.6 2.2-.6Z", ""),
    "galaxy-brain": ("M12 10.6a1.4 1.4 0 1 1 0 2.8 1.4 1.4 0 0 1 0-2.8Z",
                     "M13.4 12a1.4 1.4 0 0 1-2.8 0 2.9 2.9 0 0 1 5.8 0 4.4 4.4 0 0 1-8.8 0 6 6 0 0 1 12 0 7.6 7.6 0 0 1-15.2 0"),
    "yolo": ("M13.6 2 4.8 13.6h6.1L9.4 22l9.8-12.6h-6.3Z", ""),
    "quickdraw": ("M10 1.5h4v2.2h-4ZM11 9h2v5.4h-2Z", "M12 5.5a7.8 7.8 0 1 0 0 15.6 7.8 7.8 0 0 0 0-15.6ZM18.2 6.4l1.6-1.6"),
    "arctic-code-vault-contributor": ("", "M12 2v20M3.3 7l17.4 10M3.3 17 20.7 7M9 3.6l3 2.2 3-2.2M9 20.4l3-2.2 3 2.2M2.6 10.8l3.4-.4-1.2-3.4M21.4 13.2l-3.4.4 1.2 3.4"),
    "public-sponsor": ("M12 21s-8.6-5.2-8.6-11.2A4.8 4.8 0 0 1 12 7.1a4.8 4.8 0 0 1 8.6 2.7C20.6 15.8 12 21 12 21Z", ""),
    "heart-on-your-sleeve": ("M12 21s-8.6-5.2-8.6-11.2A4.8 4.8 0 0 1 12 7.1a4.8 4.8 0 0 1 8.6 2.7C20.6 15.8 12 21 12 21Z", ""),
    "open-sourcerer": ("M17 1.8l1.1 2.7 2.7 1.1-2.7 1.1L17 9.4l-1.1-2.7-2.7-1.1 2.7-1.1Z", "M3.5 20.5 14 10M6.5 4.5v3M5 6h3"),
    "mars-2020-contributor": ("M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10Z", "M2.6 15.4c.9 2 7.2.6 11.7-2s7.8-5.6 7-7.6"),
}
ACH_DEFAULT = ("M12 2.2 20.5 7v10L12 21.8 3.5 17V7Z", "")


def card_achievements(D):
    ach = D["achievements"][:24]
    per_row = 8
    rows = math.ceil(len(ach) / per_row)
    W, H = W_FULL, (110 + rows * 178) if ach else 230
    c = Card("achievements", W, H, "GitHub achievements", sample="achievements" in D["sample"])
    c.add(c.heading(48, 58, "09", "GitHub Achievements", f"{len(ach)} unlocked"))
    if not ach:
        c.add(c.text(W / 2, 150, "No achievements unlocked yet", "b7", 22, TEXT, "middle"),
              c.text(W / 2, 182, "merge a first pull request to unlock Pull Shark", "fm", 13, MUTED, "middle"))
        return c
    R = 50
    gap = 140
    c.s(".hx,.hf{transform-box:fill-box;transform-origin:center}")
    c.a(".hx{animation:spinin 1.1s cubic-bezier(.3,1.5,.5,1) var(--d) both}@keyframes spinin{from{opacity:0;transform:rotate(-200deg) scale(0)}to{opacity:1;transform:none}}"
        ".hf{animation:hflip 9s ease-in-out var(--f) infinite}@keyframes hflip{0%,86%,100%{transform:scaleX(1)}90%{transform:scaleX(-1)}94%{transform:scaleX(1)}}")
    for i, (slug, tier) in enumerate(ach):
        row, col = divmod(i, per_row)
        in_row = min(per_row, len(ach) - row * per_row)
        x0 = (W - (in_row - 1) * gap) / 2
        cx, cy = x0 + col * gap, 158 + row * 178
        acc = ACCENTS[i % 4]
        gid = c.uid("hg")
        c.defs.append(f'<linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{mix(acc, "#FFF", .25)}"/>'
                      f'<stop offset="1" stop-color="{mix(acc, "#000", .25)}"/></linearGradient>')
        hexp = lambda r: "M" + "L".join(f"{f(cx + r * math.cos(math.radians(-90 + 60 * k)))} {f(cy + r * math.sin(math.radians(-90 + 60 * k)))}" for k in range(6)) + "Z"  # noqa: E731
        fp, sp = ACH_ART.get(slug, ACH_DEFAULT)
        k = 1.9
        art = ""
        if fp:
            art += f'<path d="{fp}" fill="{INK}"/>'
        if sp:
            art += f'<path d="{sp}" fill="none" stroke="{INK}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>'
        glyph = f'<g transform="translate({f(cx - 12 * k)} {f(cy - 12 * k)}) scale({k})">{art}</g>'
        chip = ""
        if tier > 1:
            lab = f"x{tier}"
            cw = tw(lab, "fm", 13) + 14
            chip = (f'<rect x="{f(cx + 20)}" y="{f(cy + 26)}" width="{f(cw)}" height="22" rx="11" fill="{BG}" stroke="{acc}" stroke-width="2"/>'
                    + c.text(cx + 20 + cw / 2, cy + 41.5, lab, "fm", 13, acc, "middle"))
        name = slug.replace("-contributor", "").replace("-", " ").title().replace("Yolo", "YOLO")
        d, fl = .15 + i * .12, 2 + (i * 1.7) % 7
        c.add(f'<g class="hx" style="--d:{d:.2f}s"><g class="hf" style="--f:{fl:.1f}s">'
              f'<path d="{hexp(R + 6)}" fill="{mix(acc, BG, .78)}" stroke="{mix(acc, BG, .5)}" stroke-linejoin="round"/>'
              f'<path d="{hexp(R - 2)}" fill="url(#{gid})" stroke="{mix(acc, "#FFF", .45)}" stroke-width="2" stroke-linejoin="round"/>'
              f'<path d="{hexp(R - 10)}" fill="none" stroke="{INK}" stroke-opacity=".18" stroke-width="1.5"/>'
              f'{glyph}</g>{chip}</g>')
        c.add(c.text(cx, cy + 82, name, "b5", fit_size(name, "b5", 14, gap - 12), TEXT, "middle"))
    return c


# ════════════════════════════════════════════════════════════════════════════
#  (10) Competitive programming
# ════════════════════════════════════════════════════════════════════════════
def shine_defs(c):
    if any('id="shine"' in d for d in c.defs):
        return
    c.defs.append('<linearGradient id="shine" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#FFF" stop-opacity="0"/>'
                  '<stop offset=".5" stop-color="#FFF" stop-opacity=".45"/><stop offset="1" stop-color="#FFF" stop-opacity="0"/></linearGradient>')
    c.s(".shn{transform-box:view-box}")
    c.a(".shn{animation:shn 6s ease-in-out var(--d) infinite}@keyframes shn{0%{transform:translateX(0) skewX(-20deg)}"
        "30%,100%{transform:translateX(var(--w)) skewX(-20deg)}}")


def card_competitive(D):
    W, H = W_FULL, 340
    c = Card("competitive", W, H, "Competitive programming")
    c.add(c.heading(48, 58, "10", "Competitive Programming"))
    shine_defs(c)
    c.s(".tile{transform-box:fill-box}")
    c.a(".tile{animation:float 4.5s ease-in-out var(--d) infinite}@keyframes float{0%,100%{transform:translateY(0)}50%{transform:translateY(-6px)}}"
        ".pb{animation:pb 1.6s cubic-bezier(.2,.8,.2,1) .4s both}@keyframes pb{from{transform:scaleX(0)}}")
    c.s(".pb{transform-box:fill-box;transform-origin:0 50%}")
    tw_, th_, g = (W - 96 - 3 * 20) / 4, 212, 20
    for i, p in enumerate(PROFILE["coding"][:4]):
        x, y = 48 + i * (tw_ + g), 96
        col = ACCENTS[[0, 3, 2, 1][i]]
        cid = c.uid("tc")
        c.defs.append(f'<clipPath id="{cid}"><path d="{rrect_path(x, y, tw_, th_, 16)}"/></clipPath>')
        prog = min(1, p["solved"] / max(1, p["goal"]))
        body = (f'<path d="{rrect_path(x, y, tw_, th_, 16)}" fill="{col}"/>'
                f'<g clip-path="url(#{cid})">' + c.icon(p["icon"], x + tw_ - 46, y + 80, 190, INK, ' opacity=".09"')
                + f'<rect class="shn" style="--d:{i * .8:.1f}s;--w:{tw_ + 260:.0f}px" x="{f(x - 160)}" y="{y - 20}" width="90" height="{th_ + 40}" fill="url(#shine)"/></g>'
                f'<circle cx="{f(x + 42)}" cy="{y + 44}" r="22" fill="{INK}"/>' + c.icon(p["icon"], x + 42, y + 44, 24, col)
                + c.text(x + 76, y + 40, p["platform"], "b7", fit_size(p["platform"], "b7", 20, tw_ - 96), INK)
                + c.text(x + 76, y + 60, p["user"], "fm", 12, mix(INK, col, .3))
                + c.text(x + 24, y + 138, fmt_num(p["solved"]), "b8", 54, INK, ls=-1.5)
                + c.text(x + 30 + tw(fmt_num(p["solved"]), "b8", 54, -1.5), y + 138, "solved", "b5", 16, mix(INK, col, .25))
                + c.text(x + 24, y + 166, p["meta"], "fm", 12, mix(INK, col, .2))
                + f'<rect x="{f(x + 24)}" y="{y + 182}" width="{f(tw_ - 92)}" height="8" rx="4" fill="{INK}" fill-opacity=".14"/>'
                f'<rect class="pb" x="{f(x + 24)}" y="{y + 182}" width="{f(max(8, (tw_ - 92) * prog))}" height="8" rx="4" fill="{INK}"/>'
                + c.text(x + tw_ - 24, y + 190, f"{round(100 * prog)}%", "fm", 12, INK, "end"))
        c.add(f'<g class="tile" style="--d:{i * .5:.1f}s">{body}</g>')
    return c


# ════════════════════════════════════════════════════════════════════════════
#  (11) Projects — pinned-repo style cards (one SVG each, linked in README)
# ════════════════════════════════════════════════════════════════════════════
GLYPH_REPO = ("M3 2.5A2.5 2.5 0 0 1 5.5 0H15v13H5.5a1 1 0 0 0 0 2H15v1.5H5.5A2.5 2.5 0 0 1 3 14Zm2.5-1A1 1 0 0 0 4.5 2.5v9.3"
              "c.3-.2.6-.3 1-.3h8V1.5ZM6 17.5h4V20l-2-1.3L6 20Z")
GLYPH_ARROW = "M7 17 17 7M9 7h8v8"


def card_project(D, i, p):
    W, H = W_HALF, 220
    col = ACCENTS[i % 4]
    c = Card(f"project-{i + 1}", W, H, f"Project: {p['name']}", bg=col, border=mix(col, "#000", .18))
    shine_defs(c)
    c.defs.append(f'<clipPath id="pc"><rect x="1" y="1" width="{W - 2}" height="{H - 2}" rx="17"/></clipPath>')
    c.add('<g clip-path="url(#pc)">' + c.icon(p["tech"][0], W - 70, 70, 210, INK, ' opacity=".07"')
          + f'<rect class="shn" style="--d:{i * 1.1:.1f}s;--w:{W + 300}px" x="-180" y="-20" width="110" height="{H + 40}" fill="url(#shine)"/></g>')
    c.add(f'<path transform="translate(32 26)" d="{GLYPH_REPO}" fill="{INK}"/>')
    ns = fit_size(p["name"], "b7", 24, W - 230)
    c.add(c.text(64, 47, p["name"], "b7", ns, INK))
    px = 64 + tw(p["name"], "b7", ns) + 14
    c.add(f'<rect x="{f(px)}" y="28" width="{f(tw("Public", "fm", 12) + 20)}" height="24" rx="12" fill="none" stroke="{INK}" stroke-opacity=".55" stroke-width="1.3"/>'
          + c.text(px + 10, 44.5, "Public", "fm", 12, INK))
    c.add(f'<path transform="translate({W - 56} 24)" d="{GLYPH_ARROW}" fill="none" stroke="{INK}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>')
    lines = wrap(p["desc"], "b5", 17, W - 64)
    if len(lines) > 2:
        lines = lines[:2]
        while tw(lines[1] + "…", "b5", 17) > W - 64:
            lines[1] = lines[1].rsplit(" ", 1)[0]
        lines[1] += "…"
    for k, ln in enumerate(lines):
        c.add(c.text(32, 94 + k * 25, ln, "b5", 17, mix(INK, col, .12)))
    c.add(f'<line x1="32" y1="152" x2="{W - 32}" y2="152" stroke="{INK}" stroke-opacity=".14"/>')
    c.add(f'<circle cx="40" cy="183" r="7" fill="{INK}"/>' + c.text(54, 188, p["lang"], "fm", 14, INK))
    for k, slug in enumerate(reversed(p["tech"][:4])):
        x = W - 32 - 38 - k * 46
        c.add(f'<rect x="{x}" y="164" width="38" height="38" rx="11" fill="{INK}" fill-opacity=".1"/>' + c.icon(slug, x + 19, 183, 20, INK))
    c.s(".enter{transform-box:fill-box}")
    return c


# ════════════════════════════════════════════════════════════════════════════
#  (12) Link buttons + typed footer
# ════════════════════════════════════════════════════════════════════════════
def card_button(D, i, l):
    W, H = 300, 96
    name = f"link-{l['label'].lower()}"
    c = Card(name, W, H, l["label"])
    _t, col, _p = icon_info(l["icon"])
    col = on_dark(col)
    size = fit_size(l["label"], "b7", 26, W - 120)
    lw = tw(l["label"], "b7", size)
    gx = (W - (34 + 16 + lw)) / 2
    c.add(c.icon(l["icon"], gx + 17, 46, 32, col))
    c.add(c.text(gx + 50, 55, l["label"], "b7", size, TEXT))
    c.defs.append('<filter id="glow" x="-50%" y="-300%" width="200%" height="700%"><feGaussianBlur stdDeviation="3"/></filter>')
    ux1, ux2 = gx + 50, gx + 50 + lw
    c.s(".ul{transform-box:fill-box;transform-origin:center}")
    c.a(f".ul{{animation:ul 3s ease-in-out {i * .25:.2f}s infinite}}@keyframes ul{{0%,100%{{transform:scaleX(.35);opacity:.6}}50%{{transform:scaleX(1);opacity:1}}}}")
    c.add(f'<g class="ul"><line x1="{f(ux1)}" y1="72" x2="{f(ux2)}" y2="72" stroke="{TANGERINE}" stroke-width="5" stroke-linecap="round" filter="url(#glow)" opacity=".9"/>'
          f'<line x1="{f(ux1)}" y1="72" x2="{f(ux2)}" y2="72" stroke="{TANGERINE}" stroke-width="2.6" stroke-linecap="round"/></g>')
    return c


def card_footer(D):
    W, H = W_FULL, 120
    c = Card("footer", W, H, "Footer")
    msg = PROFILE["footer"]
    size = 22
    pre = "> "
    full = pre + msg
    wid = tw(msg, "fm", size)
    cw = tw("M", "fm", size)
    x = (W - tw(full, "fm", size)) / 2
    tx = x + tw(pre, "fm", size)
    y = 64
    n = len(msg)
    T = 12
    P = lambda t: f"{100 * t / T:.2f}%"    # noqa: E731
    c.a(f".ft{{animation:ft {T}s linear infinite}}@keyframes ft{{0%,{P(.4)}{{transform:translateX(0);animation-timing-function:steps({n},end)}}"
        f"{P(.4 + n * .05)},{P(10.6)}{{transform:translateX({wid:.1f}px)}}{P(10.6)}{{animation-timing-function:steps({n},end)}}{P(11.3)},100%{{transform:translateX(0)}}}}"
        ".blink{animation:blink 1s steps(2,jump-none) infinite}@keyframes blink{0%{opacity:1}100%{opacity:0}}")
    mv = f' transform="translate({wid:.1f} 0)"'
    c.add(c.text(x, y, pre, "fm", size, TANGERINE), c.text(tx, y, msg, "fm", size, TEXT),
          f'<g class="ft"{mv}><rect class="blink" x="{f(tx + 1)}" y="{y - 19}" width="{f(cw - 2)}" height="25" fill="{TANGERINE}"/>'
          f'<rect x="{f(tx + cw)}" y="{y - 24}" width="{f(wid + 30)}" height="34" fill="{BG}"/></g>')
    c.add(c.text(W / 2, 96, f"cards regenerate daily via GitHub Actions · last build {TODAY.isoformat()}", "fm", 11.5, MUTED, "middle"))
    return c


# ════════════════════════════════════════════════════════════════════════════
#  README + main
# ════════════════════════════════════════════════════════════════════════════
def write_readme():
    u = PROFILE["username"]
    sub = lambda s: s.replace("USERNAME", u)   # noqa: E731
    img = lambda name, w, alt: f'<img src="profile/cards/{name}.svg" width="{w}" alt="{esc(alt)}">'   # noqa: E731
    full = lambda name, alt: f'<p align="center">\n  {img(name, "100%", alt)}\n</p>\n'   # noqa: E731
    out = ["<!-- Generated by profile/render.py --readme. Cards refresh daily via .github/workflows/profile-cards.yml -->\n"]
    out.append(full("header", f"{PROFILE['name']} — header"))
    out.append('<p align="center">\n  <img src="https://komarev.com/ghpvc/?username=' + esc(u)
               + '&amp;label=PROFILE%20VIEWS&amp;color=FF8A3D&amp;style=flat-square" alt="profile views">\n</p>\n')
    out.append(full("about", "About me"))
    out.append(full("stack", "Tech stack"))
    out.append('<p align="center">\n  ' + img("stats", "49%", "GitHub stats") + "\n  "
               + img("languages", "49%", "Most used languages") + "\n</p>\n")
    for n, alt in [("streak", "Contribution streak"), ("tetris", "Contribution Tetris"), ("activity", "Contribution activity"),
                   ("trophies", "Trophy cabinet"), ("achievements", "GitHub achievements"), ("competitive", "Competitive programming")]:
        out.append(full(n, alt))
    ps = PROFILE["projects"][:4]
    for k in range(0, len(ps), 2):
        row = []
        for i in range(k, min(k + 2, len(ps))):
            row.append(f'<a href="{esc(sub(ps[i]["url"]))}">{img(f"project-{i + 1}", "49%", ps[i]["name"])}</a>')
        out.append('<p align="center">\n  ' + "\n  ".join(row) + "\n</p>\n")
    btns = [f'<a href="{esc(sub(l["url"]))}">{img("link-" + l["label"].lower(), "13.4%", l["label"])}</a>' for l in PROFILE["links"][:7]]
    out.append('<p align="center">\n  ' + "\n  ".join(btns) + "\n</p>\n")
    out.append(full("footer", "Thanks for stopping by"))
    (REPO / "README.md").write_text("\n".join(out), encoding="utf-8")
    print("  ✓ README.md")


def build_all():
    ensure_fonts()
    D = load_data()
    cards = [card_header(D), card_about(D), card_stack(D), card_stats(D), card_languages(D), card_streak(D),
             card_tetris(D), card_activity(D), card_trophies(D), card_achievements(D), card_competitive(D)]
    cards += [card_project(D, i, p) for i, p in enumerate(PROFILE["projects"][:4])]
    cards += [card_button(D, i, l) for i, l in enumerate(PROFILE["links"][:7])]
    cards.append(card_footer(D))
    for c in cards:
        c.save()
    if D["sample"]:
        print(f"  note: sample data used for {', '.join(sorted(D['sample']))} (cards carry a SAMPLE DATA chip)")
    return cards


def main():
    print(f"rendering profile cards → {CARDS}{'  (STATIC)' if STATIC else ''}")
    build_all()
    if "--readme" in sys.argv:
        write_readme()


if __name__ == "__main__":
    main()
