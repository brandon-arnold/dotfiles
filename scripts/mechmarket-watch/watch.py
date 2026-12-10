#!/usr/bin/env python3
"""Filter DiscordChatExporter JSON exports of MechMarket sale channels.

usage: watch.py report <hours> <export.json>...   markdown report on stdout
       watch.py alerts <export.json>...           want-list hits, one block each
"""
import json, re, sys, os, datetime as dt

HERE = os.path.dirname(os.path.abspath(__file__))
# channels whose remaining for-sale lines are all listed in the daily report
NICHE = {"728013997521240064", "730083617828503554", "823022920476393482",  # MechMarket alps/topre/vintage
         "760621619017678870",
         "1047977186004586536",  # Conical Keyboards market forum (WTS-tagged threads)
         "1417978179297083552"}  # Karolingian Craft marketplace forum (WTS-tagged threads)  # IBM Keyboards trading (deals-and-finds is chat: want-list hits only)

PRICE = re.compile(
    r"(?:\$|usd\s?)\s?(\d{1,3}(?:,\d{3})+|\d{2,6})(?:\.\d{1,2})?(?!\s?%)"
    r"|(?<![\w.])(\d{1,3}(?:,\d{3})+|\d{2,6})(?:\.\d{1,2})?\s?(?:\$|usd\b)", re.I)
NONSALE = re.compile(r"^[\W_]*(wtb|wttf|iso|looking for|want)\b", re.I)
SALE = re.compile(r"^[\W_]*(wts|wtt|fs|selling|for sale)\b", re.I)
STRUCK = re.compile(r"~~.*?~~", re.S)


SOURCE = os.path.expanduser("~/Dropbox/secondbrain/02_areas/mechanical-keyboards/mechmarket-watch.md")


def phrase(p):
    """'Micro Switch' -> regex: any case, optional space/hyphen between words, optional plural."""
    words = [re.escape(w) for w in re.split(r"[\s-]+", p.strip()) if w]
    return re.compile(r"(?<![A-Za-z])" + r"[\s-]?".join(words) + r"s?(?![A-Za-z])", re.I) if words else None


def alts(cell):
    """'BKE + UL, Seneca' -> [[rx(BKE), rx(UL)], [rx(Seneca)]]"""
    out = []
    for alt in cell.split(","):
        parts = [phrase(x) for x in alt.split("+")]
        parts = [x for x in parts if x]
        if parts:
            out.append(parts)
    return out


def section(text, title):
    m = re.search(rf"^## {re.escape(title)}\s*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1) if m else ""


def parse(text):
    want = []
    for row in section(text, "Want list").split("\n"):
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        if len(cells) < 2 or cells[1].lower() not in ("hourly", "daily"):
            continue
        want.append(dict(label=cells[0], daily=cells[1].lower() == "daily", any=alts(cells[0]),
                         unless=[a[0] for a in alts(cells[2] if len(cells) > 2 else "")]))
    ignore = []
    for row in section(text, "Left out").split("\n"):
        if row.startswith("- "):
            ignore += [a[0] for a in alts(row[2:])]
    m = re.search(r"Price floor:\s*\$?([\d,]+)", section(text, "Price floor"))
    if not want or not ignore or not m:
        raise ValueError("want list, left-out list or price floor missing")
    return want, ignore, int(m.group(1).replace(",", ""))


def lists():
    """Read the lists from the secondbrain page; fall back to the last good copy."""
    cache = os.path.join(os.environ.get("MM_STATE", HERE), "lists-last-good.md")
    try:
        text = open(SOURCE).read()
        got = parse(text)
        open(cache, "w").write(text)
        return got
    except Exception as e:
        print(f"watch: cannot use {SOURCE} ({e}); using last good copy", file=sys.stderr)
        return parse(open(cache).read())


def match(want, text):
    for w in want:
        if any(all(p.search(text) for p in alt) for alt in w["any"]) \
                and not any(u.search(text) for u in w["unless"]):
            return w
    return None


def clean(s):
    s = re.sub(r"\[([^\]]*)\]\(<?[^)\s]*>?\)?", r"\1", s)
    s = re.sub(r"https?://\S+", "", s)
    s = re.sub(r"[*_`>]+", "", s)
    return re.sub(r"\s+", " ", s).strip(" -—:|")


def items(msg):
    """Yield (price or None, item text) for each for-sale line of a post."""
    selling = True
    last_title = ""
    brand = ""
    body = re.sub(r"\x1b\[[0-9;]*m", "", msg["content"])
    body = re.sub(r"```\w*", "", body)
    body = STRUCK.sub("", body)
    for raw in body.split("\n"):
        if NONSALE.search(raw):
            selling = False
        elif SALE.search(raw):
            selling = True
        live = STRUCK.sub("", raw)
        text = clean(live)
        if not text or not selling:
            continue
        # "2.0 og XMAS case" under a "Matrix 1.0 ..." line is still a Matrix
        if re.match(r"^\d+\.\d", text):
            if brand:
                live, text = f"{brand} {live.lstrip()}", f"{brand} {text}"
        else:
            brand = re.match(r"[^\W\d]*", text).group(0)
        prices = []
        for m in PRICE.finditer(live):
            prices.append(int((m.group(1) or m.group(2)).replace(",", "")))
        if prices:
            label = clean(PRICE.sub("", live))
            if (len(re.sub(r"\W", "", label)) < 6 or label[:1].islower()
                    or re.match(r"^(shipped|obo|asking|\+ ?ship)", label, re.I)) and last_title:
                label = (last_title + " — " + label).strip(" —")
            yield max(prices), label
        else:
            if not re.match(r"^(prices?|paypal|conus|dm |pm |shipping|no tariffs|timestamps?)", text, re.I):
                last_title = text
            yield None, text


def load(paths, since=None):
    got = set()
    for p in paths:
        d = json.load(open(p))
        ch = d["channel"]
        for m in d["messages"]:
            ts = dt.datetime.fromisoformat(m["timestamp"]).astimezone()
            if (since and ts < since) or m["id"] in got:
                continue
            got.add(m["id"])
            m["_ts"], m["_ch"], m["_cid"] = ts, ch["name"], ch["id"]
            m["_url"] = m.get("threadUrl") or f"https://discord.com/channels/{d['guild']['id']}/{ch['id']}/{m['id']}"
            yield m


# Words a seller uses for top condition. On a want-list hit they are shown after a star:
# from the matching line if it has any, otherwise from the rest of the post.
CONDITION = re.compile(r"(?<![A-Za-z])(NOS|new old stock|NIB|BNIB|mint|unused|never used|like new|pristine|"
                       r"immaculate|sealed|flawless|excellent)(?![A-Za-z])", re.I)


def condition(text, post):
    words = lambda s: sorted({w.upper() if w.upper() in ("NOS", "NIB", "BNIB") else w.lower() for w in CONDITION.findall(s)})
    here = words(text)
    if here:
        return "★ " + ", ".join(here)
    there = words(STRUCK.sub("", post))
    return "★ elsewhere in the post: " + ", ".join(there) if there else ""


def scan(msgs, W):
    rows = []
    for m in msgs:
        for price, text in items(m):
            hit = match(W, text)
            rows.append(dict(price=price, text=text[:160], hit=hit and hit["label"], daily=bool(hit and hit["daily"]), ch=m["_ch"], cid=m["_cid"],
                             cond=condition(text, m["content"]) if hit else "",
                             who=m["author"]["name"], ts=m["_ts"], url=m["_url"],
                             head=clean(m["content"].split("\n")[0])[:60]))
    return rows


def key(r):
    return (r["who"], re.sub(r"\W+", "", r["text"].lower())[:80], r["price"])


def dedupe(rows):
    """Collapse daily reposts: keep the newest, count the copies."""
    seen = {}
    for r in sorted(rows, key=lambda r: r["ts"]):
        k = key(r)
        r["n"] = seen[k]["n"] + 1 if k in seen else 1
        seen[k] = r
    return list(seen.values())


def line(r, plain=False):
    if plain:
        p = f"${r['price']:,}" if r["price"] else "no price given"
        rep = f", posted {r['n']} times" if r.get("n", 1) > 1 else ""
        return f"- {r['text']}, {p}, from {r['who']}{rep}"
    p = f"${r['price']:,}" if r["price"] else "no price"
    rep = f" · posted ×{r['n']}" if r.get("n", 1) > 1 else ""
    cond = f" · {r['cond']}" if r.get("cond") else ""
    return f"- **{p}** · {r['text']}{cond} · {r['who']} · #{r['ch']} {r['ts']:%m-%d %H:%M}{rep} · <{r['url']}>"


def report(hours, paths, plain=False):
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)
    msgs = list(load(paths, since))
    W, IG, FLOOR = lists()
    rows = dedupe(scan(msgs, W))
    big = sorted((r for r in rows if r["price"] and r["price"] >= FLOOR and not r["hit"]
                  and not any(i.search(r["text"]) for i in IG)), key=lambda r: -r["price"])
    hits = [r for r in rows if r["hit"] and not r["daily"]]
    dhits = sorted((r for r in rows if r["daily"]), key=lambda r: -(r["price"] or 0))
    niche = [r for r in rows if r["cid"] in NICHE and r["price"] and not r["hit"] and r["price"] < FLOOR]
    priced_posts = {r["url"] for r in rows if r["price"]}
    bare = {}
    for r in rows:
        if r["cid"] in NICHE and r["url"] not in priced_posts and not r["hit"]:
            bare.setdefault(r["url"], dict(r, text=""))
            bare[r["url"]]["text"] = (bare[r["url"]]["text"] + " / " + r["text"]).strip(" /")[:200]
    niche += list(bare.values())
    niche.sort(key=lambda r: r["ts"])
    L = lambda rs: "\n".join(line(r, plain) for r in rs) or "None."
    print(f"# MechMarket, {dt.datetime.now():%A %-d %B} — last {hours} hours, {len(msgs)} posts\n")
    print(f"## Janes and OTDs ({len(dhits)})\n\n{L(dhits)}\n")
    print(f"## Other want-list items ({len(hits)})\n\n{L(hits)}\n")
    print(f"## Other keyboards at ${FLOOR:,} and up ({len(big)})\n\n{L(big)}\n")
    print(f"## Everything else in the Alps, Topre, vintage, IBM, Conical and Karolingian channels ({len(niche)})\n\n{L(niche)}")


def alerts(paths):
    """Print want-list hits not alerted before; remember them in seen.json."""
    f = os.path.join(os.environ.get("MM_STATE", HERE), "seen.json")
    seen = set(json.load(open(f))) if os.path.exists(f) else set()
    for r in dedupe(scan(load(paths), lists()[0])):
        k = "|".join(map(str, key(r)))
        if r["hit"] and not r["daily"] and k not in seen:
            seen.add(k)
            print(line(r))
    json.dump(sorted(seen), open(f, "w"))


if __name__ == "__main__":
    if sys.argv[1] in ("report", "plain"):
        report(int(sys.argv[2]), sys.argv[3:], plain=sys.argv[1] == "plain")
    else:
        alerts(sys.argv[2:])
