"""Fetch candidate pages after checking robots.txt. Pages stay in raw/ (not committed). python fetch.py [cell ...]"""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser
from urllib.parse import quote
from concurrent.futures import ThreadPoolExecutor
import hashlib, re, subprocess, sys, urllib.request, urllib.error

HERE = Path(__file__).resolve().parent
OUT = HERE / "raw/pages"
UA = "Mozilla/5.0 (compatible; spec-text-study/1.0)"


def get(url, timeout=40):
    url = quote(url, safe="%/:=&?~#+!$,;'@()*[]")
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ko,en;q=0.8", "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.headers.get("Content-Type", ""), r.read(60_000_000)


ROBOTS = {}


def allowed(url):
    host = "{0.scheme}://{0.netloc}".format(urlsplit(url))
    if host not in ROBOTS:
        rp = RobotFileParser()
        try:
            rp.parse(get(host + "/robots.txt", 20)[2].decode("utf-8", "replace").splitlines())
            ROBOTS[host] = rp
        except urllib.error.HTTPError as e:
            if e.code in (401, 403) or e.code >= 500:
                ROBOTS[host] = f"robots.txt {e.code}"
            else:
                rp.parse([]); ROBOTS[host] = rp               # 404: no rules
        except Exception as e:
            ROBOTS[host] = f"robots.txt {type(e).__name__}"
    r = ROBOTS[host]
    return r if isinstance(r, str) else (None if r.can_fetch(UA, url) and r.can_fetch("*", url) else "robots.txt disallow")


class Text(HTMLParser):
    """Table cells are separated by ' | ', blocks by newlines."""
    def __init__(self):
        super().__init__(); self.out, self.skip = [], 0
    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript", "svg"): self.skip += 1
        if tag in ("td", "th", "dd", "span"): self.out.append(" | " if tag != "span" else " ")
        if tag in ("tr", "p", "div", "li", "h1", "h2", "h3", "h4", "dt", "br", "table"): self.out.append("\n")
    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "svg"): self.skip = max(0, self.skip - 1)
    def handle_data(self, d):
        if not self.skip: self.out.append(re.sub(r"\s+", " ", d))


def name(url):
    return hashlib.sha1(url.encode()).hexdigest()[:10]


def fetch(url):
    txt = OUT / (name(url) + ".txt")
    if txt.exists():
        return "ok", txt
    why = allowed(url)
    if why:
        return why, None
    try:
        status, ctype, body = get(url)
    except Exception as e:
        return f"{type(e).__name__} {getattr(e, 'code', '')}".strip(), None
    OUT.mkdir(parents=True, exist_ok=True)
    if body[:4] == b"%PDF":
        pdf = OUT / (name(url) + ".pdf"); pdf.write_bytes(body)
        subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", str(pdf), str(txt)], check=False, capture_output=True)
        if not txt.exists():
            return "pdf text failed", None
    else:
        (OUT / (name(url) + ".html")).write_bytes(body)
        m = re.search(r"charset=([\w-]+)", ctype) or re.search(rb"charset=[\"']?([\w-]+)", body[:3000])
        enc = m[1] if m and isinstance(m[1], str) else (m[1].decode() if m else "utf-8")
        p = Text(); p.feed(body.decode(enc, "replace"))
        txt.write_text("\n".join(l for l in (re.sub(r"[ \t]+", " ", x).strip(" ") for x in "".join(p.out).split("\n")) if l.strip(" |")), encoding="utf-8")
    return "ok", txt


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    rows = [l.split("|", 2) for l in (HERE / "candidates.txt").read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#")]
    rows = [r for r in rows if len(sys.argv) == 1 or r[0] in sys.argv[1:]]
    with ThreadPoolExecutor(8) as pool:                      # one request per page, different sites side by side
        done = list(pool.map(lambda r: fetch(r[2]), rows))
    for (cell, rank, url), (status, txt) in zip(rows, done):
        t = txt.read_text(encoding="utf-8", errors="replace") if txt else ""
        print(f"{cell}|{rank}|{name(url)}|{status}|{len(t)}자|숫자줄 {sum(bool(re.search(r'[0-9]', l)) for l in t.splitlines())}|{url[:80]}")
