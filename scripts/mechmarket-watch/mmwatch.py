#!/usr/bin/env python3
"""MechMarket watch runner (goatbox-lab, systemd user timers).

  mmwatch.py hourly   export new messages per channel, alert on want-list hits
  mmwatch.py daily    write and post the last-24-hours report

Config: ~/.config/mechmarket-watch/env  (DISCORD_TOKEN=..., NOTIFY_CHANNEL=<id or empty>)
State:  ~/.local/state/mechmarket-watch/ (last message id per channel, alerted items)
Output: ~/Dropbox/Chat Logs/Discord/mechmarket-watch/ (raw exports)
        ~/Dropbox/MechMarket Watch/ (today.md for Muse, daily/<date>.md with links)
"""
import json, os, subprocess, sys, time, glob, datetime as dt

HOME = os.path.expanduser("~")
HERE = os.path.dirname(os.path.abspath(__file__))
DCE = f"{HOME}/.local/share/discordchatexporter-cli/DiscordChatExporter.Cli"
OPENCLAW = f"{HOME}/.npm-packages/bin/openclaw"
OUT = f"{HOME}/Dropbox/Chat Logs/Discord/mechmarket-watch"
DAILY = f"{HOME}/Dropbox/MechMarket Watch"
STATE = f"{HOME}/.local/state/mechmarket-watch"
# name: (channel id, which login in the env file reads it)
CHANNELS = {
    "selling-keyboards": ("427630953100476436", "DISCORD_TOKEN"),      # MechMarket
    "only-alps": ("728013997521240064", "DISCORD_TOKEN"),
    "only-topre": ("730083617828503554", "DISCORD_TOKEN"),
    "only-vintage": ("823022920476393482", "DISCORD_TOKEN"),
    "ibm-deals-and-finds": ("750784874427711500", "DISCORD_TOKEN"),    # IBM Keyboards
    "ibm-trading": ("760621619017678870", "DISCORD_TOKEN"),
}


# Forum channels, read as threads through Discord's own thread listing (the exporter cannot
# list one forum's threads). Only new threads carrying the `wts` tag and none of `skip` are kept.
FORUMS = {
    "conical": dict(name="conical-market", guild="919049677121388574", forum="1047977186004586536",
                    wts="1047977256682799235", skip=["1047977584723509359"],          # Closed
                    login="ALT_TOKEN", enabled=True),
    "karolingian": dict(name="karolingian-marketplace", guild="863836282337886219", forum="1417978179297083552",
                        wts="1417979690907467986", skip=["1542344853600473138", "1542344872105869312"],  # Pending, Sold
                        login="ALT_TOKEN", enabled=True),
}


def forum(key, cfg, stamp):
    """Return the path of an export-shaped file of new WTS threads, or None."""
    import urllib.request
    c = FORUMS[key]
    req = urllib.request.Request(
        f"https://discord.com/api/v10/channels/{c['forum']}/threads/search"
        "?sort_by=creation_time&sort_order=desc&limit=25&offset=0",
        headers={"Authorization": cfg[c["login"]],
                 "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"})
    res = json.load(urllib.request.urlopen(req, timeout=30))
    first = {m["channel_id"]: m for m in res.get("first_messages", [])}
    sf = f"{STATE}/{key}-seen.json"
    fresh = not os.path.exists(sf)
    seen = set() if fresh else set(json.load(open(sf)))
    msgs = []
    for t in res.get("threads", []):
        if t["id"] in seen:
            continue
        seen.add(t["id"])
        tags = t.get("applied_tags", [])
        fm = first.get(t["id"]) or {}   # a thread can lack its opening post; the title still counts
        if c["wts"] not in tags or any(x in tags for x in c["skip"]):
            continue
        msgs.append(dict(id=t["id"], type="Default", timestamp=t["thread_metadata"]["create_timestamp"],
                         content=t["name"] + "\n" + (fm.get("content") or ""),
                         author=dict(name=fm.get("author", {}).get("username", "unknown")),
                         attachments=fm.get("attachments", []), embeds=[],
                         threadUrl=f"https://discord.com/channels/{c['guild']}/{t['id']}"))
    json.dump(sorted(seen), open(sf, "w"))
    if not msgs:
        return None
    # first run: keep what is already there as backfill, do not alert on it
    path = f"{OUT}/backfill-{c['name']}.json" if fresh else f"{OUT}/hourly/{c['name']}-{stamp}.json"
    json.dump(dict(guild=dict(id=c["guild"]), channel=dict(id=c["forum"], name=c["name"]),
                   messages=msgs), open(path, "w"))
    print(f"{c['name']}: {len(msgs)} new WTS threads" + (" (backfill)" if fresh else ""))
    return None if fresh else path


def env():
    e = {}
    for line in open(f"{HOME}/.config/mechmarket-watch/env"):
        if "=" in line and not line.startswith("#"):
            k, v = line.strip().split("=", 1)
            e[k] = v
    return e


def notify(cfg, text):
    """Post to the notification channel in chunks under Discord's 2000-char limit."""
    target = cfg.get("NOTIFY_CHANNEL", "")
    chunks, cur = [], ""
    for ln in text.split("\n"):
        ln = ln[:1800]
        if len(cur) + len(ln) + 1 > 1900:
            chunks.append(cur)
            cur = ""
        cur += ln + "\n"
    if cur.strip():
        chunks.append(cur)
    for c in chunks:
        if not target:
            print("[dry-run, NOTIFY_CHANNEL unset]\n" + c)
            continue
        if cfg.get("NOTIFY_MENTION") and c is chunks[0]:
            c = f"<@{cfg['NOTIFY_MENTION']}> " + c
        subprocess.run([OPENCLAW, "message", "send", "--channel", "discord",
                        "--target", f"channel:{target}", "--message", c],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
        time.sleep(1)


def watch(*args):
    return subprocess.run([sys.executable, f"{HERE}/watch.py", *args], capture_output=True,
                          text=True, env=dict(os.environ, MM_STATE=STATE)).stdout.strip()


def hourly(cfg):
    os.makedirs(f"{OUT}/hourly", exist_ok=True)
    sf = f"{STATE}/last.json"
    last = json.load(open(sf)) if os.path.exists(sf) else {}
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M")
    new = []
    failed = []   # channels whose export errored (an expired Discord token lands here)
    for name, (cid, login) in CHANNELS.items():
        if name not in last:
            print(f"{name}: no starting point in {sf}; skipped")
            continue
        path = f"{OUT}/hourly/{name}-{stamp}.json"
        r = subprocess.run([DCE, "export", "-c", cid, "-f", "Json", "--after", last[name], "-o", path],
                           capture_output=True, text=True, env=dict(os.environ, DISCORD_TOKEN=cfg[login]))
        msgs = json.load(open(path))["messages"] if os.path.exists(path) else []
        if not msgs:
            if os.path.exists(path):
                os.remove(path)
            if r.returncode and "no messages" not in (r.stdout + r.stderr).lower():
                print(f"{name}: export failed: {(r.stdout + r.stderr)[-300:]}")
                failed.append(name)
            continue
        last[name] = max(msgs, key=lambda m: int(m["id"]))["id"]
        new.append(path)
        print(f"{name}: {len(msgs)} new")
        time.sleep(3)
    json.dump(last, open(sf, "w"))
    for key, c in FORUMS.items():
        if not c["enabled"]:
            continue
        try:
            p = forum(key, cfg, stamp)
            if p:
                new.append(p)
        except Exception as e:
            print(f"{c['name']}: failed: {e}")
        time.sleep(3)
    if new:
        hits = watch("alerts", *new)
        if hits:
            notify(cfg, "**MechMarket want-list hit**\n" + hits)
    if failed:
        # Exit non-zero so the run is reported to Axiom as failed: a Discord token
        # that stops working must not look like an hour with nothing for sale.
        sys.exit(f"export failed for: {', '.join(failed)}")


def daily(cfg):
    """Write the daily report: today.md (plain, for reading aloud) and a dated copy with links."""
    os.makedirs(f"{DAILY}/daily", exist_ok=True)
    cutoff = time.time() - 3 * 86400
    files = [f for f in glob.glob(f"{OUT}/hourly/*.json") + glob.glob(f"{OUT}/backfill-*.json")
             if os.path.getmtime(f) > cutoff]
    open(f"{DAILY}/today.md", "w").write(watch("plain", "24", *files) + "\n")
    open(f"{DAILY}/daily/{dt.date.today():%Y-%m-%d}.md", "w").write(watch("report", "24", *files) + "\n")


if __name__ == "__main__":
    os.makedirs(STATE, exist_ok=True)
    {"hourly": hourly, "daily": daily}[sys.argv[1]](env())
