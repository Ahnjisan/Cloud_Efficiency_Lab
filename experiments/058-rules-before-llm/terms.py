"""For each site that gave a readable page: find its terms page and print sentences on automated collection. python terms.py"""
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlsplit
import re, sys, json
import fetch

KNOWN = {"www.nsk.com": "https://www.nsk.com/terms-of-use/", "www.pololu.com": "https://www.pololu.com/docs/0J5", "www.swagelok.com": "https://www.swagelok.com/en/legal", "www.devicemart.co.kr": "https://www.devicemart.co.kr/service/agreement",
         "industry.panasonic.com": "https://industry.panasonic.com/kr/ko/terms-of-use", "www.mks.com": "https://www.mks.com/terms-of-use", "assets.danfoss.com": "https://www.danfoss.com/en/terms/", "www.farnell.com": "https://uk.farnell.com/terms-of-use",
         "docs.rs-online.com": "https://uk.rs-online.com/web/content/terms-and-conditions/website-terms", "automation.honeywell.com": "https://www.honeywell.com/us/en/terms-and-conditions"}
PAT = re.compile(r"robot|spider|scrap|crawl|data.?mining|automated (?:means|system|process|tool|software|device|quer)|automatic (?:means|device)|systematic(?:ally)?|크롤|스크래|로봇|자동화된|자동 수집", re.I)
LINK = re.compile(r'<a[^>]+href="([^"#]+)"[^>]*>(.{0,200}?)</a>', re.S | re.I)
WORD = re.compile(r"terms|legal|conditions of use|이용\s?약관|이용\s?조건|법적|impressum|imprint|disclaimer", re.I)


def page(url):
    if fetch.allowed(url): return None
    try: return fetch.get(url, 12)[2].decode("utf-8", "replace")
    except Exception: return None


def text(h):
    p = fetch.Text(); p.feed(h); return re.sub(r"\s+", " ", "".join(p.out))


def site(host):
    home = f"https://{host}/"
    base = ".".join(host.split(".")[-2:])
    urls = [KNOWN[host]] if host in KNOWN else []
    for start in (home, f"https://www.{base}/"):
        h = page(start)
        if h: urls += [urljoin(start, u) for u, t in LINK.findall(h) if WORD.search(re.sub("<.*?>", "", t)) or WORD.search(u)]
    out = {}
    for u in list(dict.fromkeys(urls))[:5]:
        h = page(u)
        if h:
            t = text(h); out[u] = [len(t)] + [t[max(0, m.start() - 110):m.end() + 110] for m in PAT.finditer(t)][:3]
    return host, out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    ok = {urlsplit(l.split("|")[-1]).netloc for l in (fetch.HERE / "raw/fetch.log").read_text(encoding="utf-8").splitlines() if "|ok|" in l and "|0자|" not in l and "|780자|" not in l}
    with ThreadPoolExecutor(12) as pool: res = dict(pool.map(site, sorted(ok)))
    (fetch.HERE / "raw/terms.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    for h, o in res.items():
        print("##", h, "약관 못 찾음" if not o else "")
        for u, v in o.items(): print("  ", u, v[0], *(["\n      > " + x for x in v[1:]]))
