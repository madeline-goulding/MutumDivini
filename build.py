#!/usr/bin/env python3
"""
build.py: turns the content/ folder into pages.js for the site.

  content/
    Ordines/                    <- each top-level folder becomes a basket
      Silentium Nostrum.md      <- each .md file becomes a scroll or slab
      On Missing Words.md
    Deitas/
      ...

Run it whenever you change something in content/:
    python3 build.py            (builds once)
    python3 build.py --watch    (leave running, rebuilds when files change)
Then refresh the browser. No libraries needed.

ORDER: folders and files sort by name. Put numbers in front to control order
("1 Realitas mundi", "02 Deitas"). The numbers are removed from the labels.

EACH .md FILE starts with a short header between two lines of ---:

    ---
    title: Silentium Nostrum
    type: slate                 (slate or parchment; parchment if left out)
    subtitle: Our Silence
    foot: Translated from etchings found in Spira Muta.
    ---

then the text. All header lines are optional; the title defaults to the file name.

PARCHMENT text: blank line = new paragraph. *italic*, **bold**.
SLATE text: every line is its own line on the slab. A line in capitals is
  treated as Latin, anything else as the translation. To force it, start the
  line with  la:  or  en:
  A real gap in the etching: write [gap]
IMAGES: put the image file in the same folder as the .md and write
    ![description](picture.png)
Files directly in content/ (not in a folder) go in a basket called Elsewhere.
Folders inside folders are merged into the basket of the top-level folder.
"""
import html, json, os, re, sys, time

ROOT = os.path.dirname(os.path.abspath(__file__))
CONTENT = os.path.join(ROOT, "content")
OUT = os.path.join(ROOT, "pages.js")

def natkey(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]

def clean_name(s):
    s = re.sub(r"^\d+[\s._-]+", "", s)
    return s.replace("_", " ").strip() or s

def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "page"

def inline(s):
    s = html.escape(s, quote=False)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\*(.+?)\*", r"<em>\1</em>", s)
    return s.replace("[gap]", '<span class="gap"></span>')

def parse(text):
    meta, body = {}, text
    m = re.match(r"^\ufeff?---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip().lower()] = v.strip()
        body = m.group(2)
    return meta, body.strip("\n")

IMG = re.compile(r"^!\[(.*?)\]\((.+?)\)$")

def img_tag(line, folder_rel):
    m = IMG.match(line.strip())
    if not m: return None
    src = m.group(2)
    if not re.match(r"^(https?:|/)", src):
        src = "/".join(["content"] + folder_rel + [src])
    return '<img src="%s" alt="%s">' % (html.escape(src, quote=True), html.escape(m.group(1), quote=True))

def render(body, kind, folder_rel):
    out = []
    if kind == "slate":
        for line in body.splitlines():
            line = line.strip()
            if not line: continue
            tag = img_tag(line, folder_rel)
            if tag: out.append(tag); continue
            cls = None
            m = re.match(r"^(la|en):\s*(.*)$", line, re.I)
            if m: cls, line = m.group(1).lower(), m.group(2)
            if cls is None:
                letters = [c for c in line.replace("[gap]", "") if c.isalpha()]
                cls = "la" if letters and all(c.isupper() for c in letters) else "en"
            out.append('<p class="%s">%s</p>' % (cls, inline(line)))
    else:
        for para in re.split(r"\n\s*\n", body):
            para = para.strip()
            if not para: continue
            tag = img_tag(para, folder_rel)
            if tag: out.append(tag); continue
            out.append("<p>%s</p>" % inline(" ".join(l.strip() for l in para.splitlines())))
    return "\n".join(out)

def build():
    baskets, pages, used = [], [], set()
    def add_basket(label, key):
        bid = slug(key)
        n, base = 2, bid
        while any(b["id"] == bid for b in baskets):
            bid = "%s-%d" % (base, n); n += 1
        baskets.append({"id": bid, "label": label})
        return bid

    def add_files(folder_abs, folder_rel, bid):
        for root, dirs, files in os.walk(folder_abs):
            dirs.sort(key=natkey)
            rel = folder_rel + os.path.relpath(root, folder_abs).replace(os.sep, "/").split("/")
            rel = [r for r in rel if r not in ("", ".")]
            for f in sorted(files, key=natkey):
                if not f.lower().endswith(".md") or f.startswith("."): continue
                with open(os.path.join(root, f), encoding="utf-8") as fh:
                    meta, body = parse(fh.read())
                title = meta.get("title") or clean_name(os.path.splitext(f)[0])
                kind = "slate" if meta.get("type", "").lower() == "slate" else "parchment"
                pid, n = slug(title), 2
                while pid in used:
                    pid = "%s-%d" % (slug(title), n); n += 1
                used.add(pid)
                page = {"id": pid, "basket": bid, "title": title, "type": kind,
                        "body": render(body, kind, rel)}
                if meta.get("subtitle"): page["subtitle"] = meta["subtitle"]
                if meta.get("foot"): page["foot"] = inline(meta["foot"])
                pages.append(page)

    if not os.path.isdir(CONTENT):
        os.makedirs(CONTENT)
    entries = sorted(os.listdir(CONTENT), key=natkey)
    for name in entries:
        p = os.path.join(CONTENT, name)
        if os.path.isdir(p) and not name.startswith("."):
            bid = add_basket(clean_name(name), clean_name(name))
            add_files(p, [name], bid)
    loose = [f for f in entries if f.lower().endswith(".md") and not f.startswith(".")]
    if loose:
        bid = add_basket("Elsewhere", "elsewhere")
        tmp = []
        for f in loose:
            with open(os.path.join(CONTENT, f), encoding="utf-8") as fh:
                meta, body = parse(fh.read())
            title = meta.get("title") or clean_name(os.path.splitext(f)[0])
            kind = "slate" if meta.get("type", "").lower() == "slate" else "parchment"
            pid, n = slug(title), 2
            while pid in used:
                pid = "%s-%d" % (slug(title), n); n += 1
            used.add(pid)
            page = {"id": pid, "basket": bid, "title": title, "type": kind, "body": render(body, kind, [])}
            if meta.get("subtitle"): page["subtitle"] = meta["subtitle"]
            if meta.get("foot"): page["foot"] = inline(meta["foot"])
            pages.append(page)

    js = ("/* GENERATED by build.py from the content/ folder. Edit the .md files, not this file. */\n"
          "const BASKETS = %s;\n\nconst PAGES = %s;\n") % (
          json.dumps(baskets, indent=2, ensure_ascii=False),
          json.dumps(pages, indent=2, ensure_ascii=False))
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(js)
    print("built: %d basket(s), %d page(s)" % (len(baskets), len(pages)))

def snapshot():
    snap = []
    for root, dirs, files in os.walk(CONTENT):
        for f in files:
            if f.lower().endswith(".md"):
                p = os.path.join(root, f)
                snap.append((p, os.path.getmtime(p)))
        snap.append((root, len(files) + len(dirs)))
    return sorted(snap)

if __name__ == "__main__":
    build()
    if "--watch" in sys.argv:
        print("watching content/ ... (Ctrl+C to stop)")
        last = snapshot()
        while True:
            time.sleep(1)
            now = snapshot()
            if now != last:
                last = now
                try: build()
                except Exception as e: print("error:", e)
