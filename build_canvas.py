#!/usr/bin/env python3
"""
build_canvas.py: builds the site straight from your Obsidian vault and canvas.

  python3 build_canvas.py "/path/to/your/vault"     first run: tells it where the vault is
  python3 build_canvas.py                           later runs: remembers the vault
  python3 build_canvas.py --watch                   rebuilds whenever a note or the canvas changes
  python3 build_canvas.py --canvas "Name.canvas"    only needed if the vault has more than one canvas

It writes pages.js and copies the images it uses into media/. Refresh the browser afterwards.
Nothing in your vault is changed.

HOW THE CANVAS IS READ
  * Card colour decides the layer:   1 = parchment page,   2 = slate page,
    no colour (the dark cards) = left out of the site.        (change COLOR_* below if needed)
  * Each heading card (## <center>Ordines</center> and so on) becomes a basket. A card
    belongs to the basket it is connected to by arrows, even through other cards.
  * Stacked notes called "X", "X 2", "X 3" become one page with the excerpts one after another.
  * An image card with an arrow to a page is shown at the bottom of that page.
    Images with no arrow are listed in the report so you can decide what to do with them.
  * Subcategories: a heading card one level DEEPER than the basket headings (### Name if your
    baskets are ##) is a subcategory. Draw an arrow from the basket heading to it, and arrows from
    it to its pages. Those pages then sit under that name inside the basket, as a collapsible group.
    Pages connected straight to the basket heading stay loose at the top of the basket. A page
    connected to both goes in the subcategory.
  * Pages in a basket are ordered top to bottom as they sit on the canvas.
  * The big text card in the middle (# Mutum Divini and its subtitle) is the title card the
    site opens on, with the Reliquiae note as a page card under it. Esc or a click on the bare table returns to it.

HOW EACH NOTE IS CONVERTED
  * The file name is the title (ALL CAPS names are tidied to Title Case).
  * A heading on the first line becomes the subtitle; other headings become small headings.
  * Slate pages: every line is its own line on the slab. Lines in capitals are Latin,
    the rest is the translation. [  ] with only spaces inside, or [gap], becomes a real gap.
    A line starting "Translated from" becomes the footer.
  * Parchment pages: a blank line starts a new paragraph.
  * Obsidian syntax: [[links]] become plain text, ![[images]] are embedded, %%comments%% are
    removed, <center> and <small> tags are understood (a line in <small> is a translation, a <small> first line is the subtitle). Optional properties (title, subtitle, foot) are honoured.
"""
import collections, html, json, math, os, re, shutil, sys, time
from urllib.parse import quote

COLOR_PARCHMENT = "1"
COLOR_SLATE = "2"
# The Reliquiae card under the title is read from Reliquiae.md. TITLE_LINES and
# RELIQUIAE_FALLBACK are only used if that note can't be found. RELIQUIAE_TYPE can be "parchment" or "slate".
RELIQUIAE_TYPE = "parchment"
RELIQUIAE_FALLBACK = ("Reliquiae", "What Remains")
TITLE_LINES = [
    "The universe is mostly dead, Humanity its only sentient species, gods dwindling.",
    "Dissolutio Universi is near.",
]
IMG_EXT = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg")

ROOT = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(ROOT, ".build_canvas.json")
MEDIA = os.path.join(ROOT, "media")
OUT = os.path.join(ROOT, "pages.js")

# ---------------------------------------------------------------- helpers
def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "page"

def strip_markup(s):
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"^#+\s*", "", s.strip())
    return re.sub(r"[*_]+", "", s).strip()

def tidy_title(s):
    return s.title() if s.isupper() else s

GAP_TOKEN = "\x00GAP\x00"
GAP_RE = re.compile(r"\[(?:\s|&nbsp;|\u00a0)*\]|\[gap\]", re.I)

def inline(s):
    s = GAP_RE.sub(GAP_TOKEN, s)
    s = re.sub(r"</?small>", "", s, flags=re.I)
    s = s.replace("&nbsp;", " ").replace("\u00a0", " ")
    s = html.escape(s, quote=False)
    s = re.sub(r"==(.+?)==", r"\1", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\*(.+?)\*", r"<em>\1</em>", s)
    s = re.sub(r"(?<![\w])_(.+?)_(?![\w])", r"<em>\1</em>", s)
    return s.replace(GAP_TOKEN, '<span class="gap"></span>')

class Vault:
    def __init__(self, root):
        self.root = root
        self.by_name = {}
        for dp, dn, fn in os.walk(root):
            dn[:] = [d for d in dn if not d.startswith(".")]
            for f in fn:
                self.by_name.setdefault(f.lower(), os.path.join(dp, f))
        self.copied = {}

    def find(self, ref):
        direct = os.path.join(self.root, ref)
        if os.path.isfile(direct): return direct
        return self.by_name.get(os.path.basename(ref).lower())

    def media_tag(self, ref, alt=""):
        if re.match(r"^https?:", ref):
            return '<img src="%s" alt="%s">' % (html.escape(ref, quote=True), html.escape(alt, quote=True))
        src = self.find(ref)
        if not src: print("  ! image not found:", ref); return ""
        name = os.path.basename(src)
        if name not in self.copied:
            os.makedirs(MEDIA, exist_ok=True)
            shutil.copyfile(src, os.path.join(MEDIA, name))
            self.copied[name] = True
        return '<img src="media/%s" alt="%s">' % (quote(name), html.escape(alt or os.path.splitext(name)[0], quote=True))

IMG_MD = re.compile(r"^!\[(.*?)\]\((.+?)\)$")
IMG_WIKI = re.compile(r"^!\[\[(.+?)(?:\|.*?)?\]\]$")
HEAD = re.compile(r"^(#{1,6})\s+(.*)$")
SMALL_LINE = re.compile(r"^<small>(.*)</small>$", re.I)

def convert(text, kind, title, vault):
    meta = {}
    text = text.lstrip("\ufeff")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1); meta[k.strip().lower()] = v.strip().strip("\"'")
        text = m.group(2)
    text = re.sub(r"%%.*?%%", "", text, flags=re.S)
    text = re.sub(r"</center>[ \t]*", "\n", text, flags=re.I)
    text = re.sub(r"<center>", "", text, flags=re.I)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"(?<!!)\[\[([^\]|#]*)(?:#[^\]|]*)?(?:\|([^\]]*))?\]\]", lambda m: m.group(2) or m.group(1), text)

    lines = text.splitlines()
    subtitle, foot, out = meta.get("subtitle"), meta.get("foot"), []
    i = 0
    while i < len(lines) and not lines[i].strip(): i += 1
    if i < len(lines):
        h = HEAD.match(lines[i].strip())
        if h:
            first = strip_markup(h.group(2))
            if first.lower() != title.lower() and not subtitle: subtitle = first
            i += 1
        else:
            sm = SMALL_LINE.match(lines[i].strip())
            if sm and not subtitle:
                subtitle = strip_markup(sm.group(1)); i += 1
    body = lines[i:]

    def block(line):
        line = line.strip()
        mm = IMG_WIKI.match(line)
        if mm: return vault.media_tag(mm.group(1))
        mm = IMG_MD.match(line)
        if mm: return vault.media_tag(mm.group(2), mm.group(1))
        return None

    if kind == "slate":
        for line in body:
            line = re.sub(r"^>\s?", "", line.strip())
            if not line: continue
            t = block(line)
            if t: out.append(t); continue
            h = HEAD.match(line)
            if h: out.append("<h2>%s</h2>" % inline(h.group(2))); continue
            if re.match(r"^translated from", line, re.I) and not foot:
                foot = line; continue
            cls = None
            sm = SMALL_LINE.match(line)
            if sm: cls, line = "en", sm.group(1)
            mm = re.match(r"^(la|en):\s*(.*)$", line, re.I)
            if mm: cls, line = mm.group(1).lower(), mm.group(2)
            if cls is None:
                letters = [c for c in GAP_RE.sub("", line) if c.isalpha()]
                cls = "la" if letters and all(c.isupper() for c in letters) else "en"
            out.append('<p class="%s">%s</p>' % (cls, inline(line)))
    else:
        for para in re.split(r"\n\s*\n", "\n".join(body)):
            para = para.strip()
            if not para: continue
            t = block(para)
            if t: out.append(t); continue
            h = HEAD.match(para)
            if h and "\n" not in para: out.append("<h2>%s</h2>" % inline(h.group(2))); continue
            para = " ".join(re.sub(r"^>\s?", "", l.strip()) for l in para.splitlines())
            out.append("<p>%s</p>" % inline(para))
    return {"subtitle": subtitle, "foot": foot, "body": "\n".join(out)}

# ---------------------------------------------------------------- build
def build(vault_root, canvas_name=None):
    vault = Vault(vault_root)
    if not canvas_name:
        found = sorted(f for f in os.listdir(vault_root) if f.endswith(".canvas"))
        if not found: sys.exit("No .canvas file found in " + vault_root)
        if len(found) > 1: sys.exit("Several canvases found, pick one with --canvas: " + ", ".join(found))
        canvas_name = found[0]
    with open(os.path.join(vault_root, canvas_name), encoding="utf-8") as fh:
        canvas = json.load(fh)
    nodes = {n["id"]: n for n in canvas["nodes"]}
    adj = collections.defaultdict(set)
    for e in canvas.get("edges", []):
        adj[e["fromNode"]].add(e["toNode"]); adj[e["toNode"]].add(e["fromNode"])

    centre = {i for i, n in nodes.items() if n["type"] == "text" and re.match(r"^#\s", n["text"].strip())}
    hubs = {i for i, n in nodes.items() if n["type"] == "text" and i not in centre and n["text"].strip().startswith("#")}
    if centre:
        cx = sum(nodes[i]["x"] for i in centre) / len(centre); cy = sum(nodes[i]["y"] for i in centre) / len(centre)
    else:
        cx = cy = 0
    for i, n in nodes.items():
        if n["type"] == "file" and n["file"].lower() == "reliquiae.md": centre.add(i)   # the hub card itself
    title_card = None
    for i in sorted(centre, key=lambda i: nodes[i]["y"]):
        if nodes[i]["type"] == "text":
            ls = [strip_markup(l) for l in nodes[i]["text"].splitlines() if strip_markup(l)]
            if ls: title_card = {"title": ls[0], "subtitle": ls[1] if len(ls) > 1 else "",
                                 "card": read_reliquiae(vault, nodes, centre) or {
                                     "title": RELIQUIAE_FALLBACK[0], "subtitle": RELIQUIAE_FALLBACK[1],
                                     "type": RELIQUIAE_TYPE,
                                     "body": "\n".join("<p>%s</p>" % html.escape(l, quote=False) for l in TITLE_LINES)}}
            break
    # Heading cards: the shallowest level are baskets, anything deeper is a subcategory of one
    def hub_level(h):
        t = nodes[h]["text"].strip()
        return len(t) - len(t.lstrip("#"))
    base_level = min((hub_level(h) for h in hubs), default=2)
    basket_hubs = {h for h in hubs if hub_level(h) == base_level}
    sub_hubs = hubs - basket_hubs

    order = sorted(basket_hubs, key=lambda h: math.atan2(nodes[h]["y"] - cy, nodes[h]["x"] - cx))
    baskets = [{"id": slug(strip_markup(nodes[h]["text"])), "label": strip_markup(nodes[h]["text"]), "_hub": h} for h in order]

    def explore(h):
        """Cards reachable from heading h without passing through another heading, and the headings met on the way."""
        seen, stack, met = {h}, [h], set()
        while stack:
            x = stack.pop()
            for y in adj[x]:
                if y in seen or y in centre: continue
                if y in hubs: met.add(y); continue
                seen.add(y); stack.append(y)
        return seen - {h}, met
    explored = {h: explore(h) for h in hubs}

    owner = {}
    for b in baskets:
        for s in explored[b["_hub"]][0]:
            owner.setdefault(s, b["id"])

    by_hub = {b["_hub"]: b["id"] for b in baskets}
    subs, sub_owner, sub_parent, orphan_subs, taken = collections.OrderedDict(), {}, {}, [], set()
    for h in sorted(sub_hubs, key=lambda h: (nodes[h]["y"], nodes[h]["x"])):
        label = strip_markup(nodes[h]["text"])
        sid, k = slug(label), 2
        while sid in taken: sid = "%s-%d" % (slug(label), k); k += 1
        taken.add(sid)
        for s in explored[h][0]:
            sub_owner.setdefault(s, sid)
        # which basket is it under? follow heading-to-heading links until a basket heading turns up
        parent, seen_h, queue = None, {h}, collections.deque([h])
        while queue and parent is None:
            for y in explored[queue.popleft()][1]:
                if y in by_hub: parent = by_hub[y]; break
                if y not in seen_h: seen_h.add(y); queue.append(y)
        if parent is None and baskets:
            parent = baskets[0]["id"]; orphan_subs.append(label)
        sub_parent[sid] = parent
        subs[h] = {"id": sid, "label": label}

    # collect included notes
    members, left_out, images = [], [], []
    for i, n in nodes.items():
        if n["type"] != "file": continue
        f = n["file"]
        if f.lower().endswith(IMG_EXT): images.append(n); continue
        if not f.lower().endswith(".md") or i in centre: continue
        color = str(n.get("color", ""))
        if color not in (COLOR_PARCHMENT, COLOR_SLATE):
            left_out.append(f); continue
        stem = os.path.splitext(os.path.basename(f))[0]
        m = re.match(r"^(.*?)(?:\s+(\d+))?$", stem)
        members.append({"id": i, "node": n, "base": m.group(1), "num": int(m.group(2) or 1),
                        "kind": "slate" if color == COLOR_SLATE else "parchment", "stem": stem})

    groups = collections.OrderedDict()
    for m in sorted(members, key=lambda m: (m["base"].lower(), m["num"])):
        groups.setdefault(m["base"].lower(), []).append(m)

    pages, used, missing, no_basket = [], set(), [], []
    labels = {b["label"].lower(): b["id"] for b in baskets}
    node_to_page = {}
    for key, ms in groups.items():
        first = ms[0]
        title = tidy_title(first["base"])
        sid = next((sub_owner[m["id"]] for m in ms if m["id"] in sub_owner), None)
        bid = sub_parent[sid] if sid else next((owner[m["id"]] for m in ms if m["id"] in owner), None)
        if not bid:
            folder = os.path.dirname(first["node"]["file"]).split("/")[0].lower()
            bid = labels.get(folder)
        if not bid and baskets:
            bid = baskets[0]["id"]; no_basket.append(title)
        subtitle, foot, parts = None, None, []
        for m in ms:
            path = vault.find(m["node"]["file"])
            if not path: missing.append(m["node"]["file"]); continue
            with open(path, encoding="utf-8") as fh:
                r = convert(fh.read(), first["kind"], title, vault)
            if subtitle is None: subtitle = r["subtitle"]
            elif r["subtitle"] and r["subtitle"] != subtitle:
                r["body"] = '<p class="sub">%s</p>\n' % inline(r["subtitle"]) + r["body"]
            foot = foot or r["foot"]
            parts.append(r["body"])
        if not parts: continue
        pid, n = slug(title), 2
        while pid in used: pid = "%s-%d" % (slug(title), n); n += 1
        used.add(pid)
        page = {"id": pid, "basket": bid, "title": title, "type": first["kind"],
                "body": "\n<hr>\n".join(parts), "_y": min(m["node"]["y"] for m in ms)}
        if sid: page["sub"] = sid
        if subtitle: page["subtitle"] = subtitle
        if foot: page["foot"] = inline(foot)
        pages.append(page)
        for m in ms: node_to_page[m["id"]] = page

    unplaced = []
    for n in images:
        targets = [node_to_page[j] for j in adj[n["id"]] if j in node_to_page]
        tag = vault.media_tag(n["file"])
        if targets and tag: targets[0]["body"] += "\n" + tag
        elif not targets: unplaced.append(n["file"])

    pages.sort(key=lambda p: p["_y"])
    used_baskets = {p["basket"] for p in pages}
    out_baskets = []
    for b in baskets:
        if b["id"] not in used_baskets: continue
        entry = {"id": b["id"], "label": b["label"]}
        mine = [s for s in subs.values() if sub_parent[s["id"]] == b["id"] and any(p.get("sub") == s["id"] for p in pages)]
        if mine: entry["subs"] = mine
        out_baskets.append(entry)
    for p in pages: p.pop("_y")
    js = ("/* GENERATED by build_canvas.py from your canvas. Edit the notes in Obsidian, not this file. */\n"
          "const TITLE = %s;\n\nconst BASKETS = %s;\n\nconst PAGES = %s;\n") % (
          json.dumps(title_card, ensure_ascii=False),
          json.dumps(out_baskets, indent=2, ensure_ascii=False), json.dumps(pages, indent=2, ensure_ascii=False))
    with open(OUT, "w", encoding="utf-8") as fh: fh.write(js)

    print("built: %d basket(s), %d page(s) from %s" % (len(out_baskets), len(pages), canvas_name))
    print("  subcategories: %d" % sum(len(b.get("subs", [])) for b in out_baskets))
    print("  left out (dark cards): %d" % len(left_out))
    if orphan_subs: print("  subcategory heading not connected to a basket (put in the first one):", ", ".join(orphan_subs))
    if unplaced: print("  images with no arrow to a page (not on the site):", ", ".join(unplaced))
    if missing: print("  notes in the canvas but not found in the vault:", ", ".join(missing))
    if no_basket: print("  not connected to any basket (put in the first one):", ", ".join(no_basket))

def read_reliquiae(vault, nodes, centre):
    """The page card under the title, from the Reliquiae note (the file card in the middle)."""
    for i in centre:
        n = nodes[i]
        if n["type"] == "file" and n["file"].lower().endswith(".md"):
            path = vault.find(n["file"])
            if not path: return None
            with open(path, encoding="utf-8") as fh: text = fh.read().lstrip("\ufeff")
            text = re.sub(r"^---\s*\n.*?\n---\s*\n?", "", text, flags=re.S)
            text = re.sub(r"%%.*?%%", "", text, flags=re.S)
            paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
            subtitle = None
            if paras and HEAD.match(paras[0]) and "\n" not in paras[0]:
                subtitle = strip_markup(paras[0]); paras = paras[1:]
            body = []
            for p in paras:
                t = html.escape(strip_markup(" ".join(p.split())), quote=False)
                if not t: continue
                if "**" in p: t = "<strong>%s</strong>" % t
                body.append('<p class="c">%s</p>' % t if re.search(r"<center", p, re.I) else "<p>%s</p>" % t)
            title = tidy_title(os.path.splitext(os.path.basename(n["file"]))[0])
            return {"title": title, "subtitle": subtitle, "body": "\n".join(body), "type": RELIQUIAE_TYPE}
    return None

def snapshot(root):
    snap = []
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if not d.startswith(".")]
        for f in fn:
            if f.endswith((".md", ".canvas")):
                p = os.path.join(dp, f); snap.append((p, os.path.getmtime(p)))
    return sorted(snap)

if __name__ == "__main__":
    args = [a for a in sys.argv[1:]]
    canvas = None
    if "--canvas" in args:
        k = args.index("--canvas"); canvas = args[k + 1]; del args[k:k + 2]
    watch = "--watch" in args
    args = [a for a in args if a != "--watch"]
    cfg = {}
    if os.path.exists(CONFIG):
        with open(CONFIG) as fh: cfg = json.load(fh)
    if args: cfg["vault"] = os.path.expanduser(args[0])
    if canvas: cfg["canvas"] = canvas
    if not cfg.get("vault") or not os.path.isdir(cfg["vault"]):
        sys.exit('Tell me where the vault is, e.g.  python3 build_canvas.py "/path/to/your/vault"')
    with open(CONFIG, "w") as fh: json.dump(cfg, fh)
    build(cfg["vault"], cfg.get("canvas"))
    if watch:
        print("watching the vault ... (Ctrl+C to stop)")
        last = snapshot(cfg["vault"])
        while True:
            time.sleep(2)
            now = snapshot(cfg["vault"])
            if now != last:
                last = now
                try: build(cfg["vault"], cfg.get("canvas"))
                except Exception as e: print("error:", e)
