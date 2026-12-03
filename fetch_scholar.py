"""Fetch Google Scholar profile stats and append a daily snapshot to data/history.json."""
import html
import json
import os
import re
import sys
import urllib.request
from datetime import date
from pathlib import Path

USER = "5jvLPlMAAAAJ"
URL = f"https://scholar.google.com/citations?user={USER}&hl=en&cstart=0&pagesize=100"
OUT = Path(__file__).parent / "data" / "history.json"


def fetch() -> str:
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8")


def parse(page: str) -> dict:
    name = re.search(r'id="gsc_prf_in"[^>]*>(.*?)</div>', page)
    stats = re.findall(r'class="gsc_rsb_std">(\d+)<', page)
    if len(stats) < 6:
        raise RuntimeError("Could not parse stats (blocked or layout changed)")
    papers = []
    for row in re.findall(r'<tr class="gsc_a_tr">(.*?)</tr>', page, re.S):
        title = re.search(r'class="gsc_a_at"[^>]*>(.*?)</a>', row)
        cites = re.search(r'class="gsc_a_ac[^"]*"[^>]*>(\d*)<', row)
        if title:
            papers.append({"title": html.unescape(title.group(1)),
                           "citations": int(cites.group(1) or 0) if cites else 0})
    return {
        "name": html.unescape(name.group(1)) if name else "",
        "citations": int(stats[0]), "h_index": int(stats[2]), "i10_index": int(stats[4]),
        "papers": papers,
    }


OPENALEX = "https://api.openalex.org"
AUTHOR = "A5037829936"  # Agnieszka Radziwon (ORCID 0000-0001-8491-6590)
CITING_OUT = Path(__file__).parent / "data" / "citing.json"


def openalex(path: str) -> dict:
    req = urllib.request.Request(OPENALEX + path, headers={"User-Agent": "scholar-dashboard (mailto:none@example.com)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def fetch_citing(limit: int = 40) -> None:
    """Latest works citing any of the author's works (OpenAlex, stable API)."""
    works = {}
    page = 1
    while True:
        res = openalex(f"/works?filter=author.id:{AUTHOR}&select=id,title&per-page=100&page={page}")
        for w in res["results"]:
            works[w["id"].rsplit("/", 1)[1]] = w["title"]
        if page * 100 >= res["meta"]["count"]:
            break
        page += 1
    ids = list(works)
    seen, items = set(), []
    for i in range(0, len(ids), 50):
        flt = "cites:" + "|".join(ids[i:i + 50])
        sel = "id,title,doi,publication_date,authorships,primary_location,referenced_works,cited_by_count"
        res = openalex(f"/works?filter={flt}&sort=publication_date:desc&per-page={limit}&select={sel}")
        for w in res["results"]:
            if w["id"] in seen:
                continue
            seen.add(w["id"])
            mine = [works[r.rsplit("/", 1)[1]] for r in w["referenced_works"] if r.rsplit("/", 1)[1] in works]
            loc = w.get("primary_location") or {}
            authors = [a["author"]["display_name"] for a in w["authorships"]]
            items.append({
                "title": w["title"], "date": w["publication_date"],
                "url": w.get("doi") or loc.get("landing_page_url") or w["id"],
                "venue": (loc.get("source") or {}).get("display_name", ""),
                "authors": authors[:4] + (["et al."] if len(authors) > 4 else []),
                "cites": mine[:3],
            })
    items.sort(key=lambda x: x["date"] or "", reverse=True)
    CITING_OUT.write_text(json.dumps({"updated": date.today().isoformat(), "items": items[:limit]},
                                     indent=1, ensure_ascii=False), "utf-8")
    print(f"{len(items[:limit])} recent citing papers")


def fetch_serpapi(key: str) -> dict:
    """Scholar stats via SerpAPI (works from CI where direct scraping is blocked)."""
    url = ("https://serpapi.com/search.json?engine=google_scholar_author"
           f"&author_id={USER}&hl=en&num=100&api_key={key}")
    with urllib.request.urlopen(url, timeout=60) as r:
        d = json.loads(r.read())
    t = {k: v for row in d["cited_by"]["table"] for k, v in row.items()}
    return {
        "name": d["author"]["name"],
        "citations": t["citations"]["all"], "h_index": t["h_index"]["all"], "i10_index": t["i10_index"]["all"],
        "papers": [{"title": a["title"], "citations": (a.get("cited_by") or {}).get("value") or 0}
                   for a in d.get("articles", [])],
    }


def main() -> None:
    try:
        fetch_citing()
    except Exception as e:  # the feed must not block the daily snapshot
        print("citing feed failed:", e)
    if "--citing-only" in sys.argv:  # Scholar blocks datacenter IPs (CI); stats come from a local run
        return
    key = os.environ.get("SERPAPI_KEY")
    data = fetch_serpapi(key) if key else parse(fetch())
    history = json.loads(OUT.read_text("utf-8")) if OUT.exists() else {"snapshots": []}
    history["name"] = data.pop("name")
    snap = {"date": date.today().isoformat(), **data}
    history["snapshots"] = [s for s in history["snapshots"] if s["date"] != snap["date"]] + [snap]
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(history, indent=1, ensure_ascii=False), "utf-8")
    print(f"{snap['date']}: {snap['citations']} citations, h={snap['h_index']}")


if __name__ == "__main__":
    main()
