"""Finds and downloads things from MakeHuman's community collection (docs/formats/garments.md).

  ./run makehuman find leather jacket        lists what has all these words in its title or category
  ./run makehuman find "" --kind skin        kinds: clothes (default), skin, proxy, target, pose, ...
  ./run makehuman get 1464 2015              downloads into downloaded/makehuman/community/<number>_<title>/

The author and the licence are what the author chose when uploading. They are kept in credits.yaml
beside the files, where ./run garment reads them. Many .mhclo files say AGPL3 in their first lines whatever
their author chose: the tool that made them wrote that line by itself.
"""

import argparse
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

import yaml

LIST = "http://www.makehumancommunity.org/sites/default/files/assets.json"
OUT = Path("/repo/downloaded/makehuman")


def fetch(url):
    request = urllib.request.Request(urllib.parse.quote(url, safe=":/%?=&"), headers={"User-Agent": "asset-downloader/1.0"})
    with urllib.request.urlopen(request, timeout=90) as r:
        return r.read()


def collection():
    kept = OUT / "assets.json"
    if not kept.exists():
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_bytes(fetch(LIST))
    return json.loads(kept.read_text(encoding="utf-8"))


def row(number, a):
    return f"{number:>5}  {a['title']}  |  {a.get('category') or a['type']}  |  {a['username']}  |  {a.get('license') or 'no licence given'}"


def links(a):
    for f in a["files"].values():
        yield from (u for u in (f if isinstance(f, list) else [f]) if isinstance(u, str) and u.startswith("http"))


def get(number, a):
    title = re.sub(r"[^a-z0-9]+", "_", a["title"].lower()).strip("_")[:40].strip("_")
    folder = OUT / "community" / f"{number}_{title}"
    folder.mkdir(parents=True, exist_ok=True)
    print(row(number, a))
    for u in links(a):
        out = folder / Path(urllib.parse.unquote(urllib.parse.urlparse(u).path)).name
        if not out.exists():
            try:
                data = fetch(u)
            except OSError as e:
                print(f"       missing: {out.name} ({e})")
                continue
            if not data.strip(b"\0"):
                print(f"       missing: {out.name} (the site has only an empty copy)")
                continue
            out.write_bytes(data)
    says = " ".join(f.read_text(errors="replace")[:600] for f in folder.glob("*.mhclo"))
    licence = {"CC0": "CC0-1.0", "CC-BY": "CC-BY-3.0" if re.search(r"CC.?\s*BY.?3\.0", says) else "CC-BY-4.0"}.get(a.get("license"), a.get("license"))
    source = next((u for u in links(a) if u.endswith((".mhclo", ".mhmat"))), LIST)
    (folder / "credits.yaml").write_text(yaml.safe_dump({"title": a["title"], "author": a["username"], "licence": licence, "source": source},
                                                        sort_keys=False, allow_unicode=True), encoding="utf-8")
    print(f"       {folder.relative_to('/repo')}/")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["find", "get"])
    ap.add_argument("words", nargs="+")
    ap.add_argument("--kind", default="clothes")
    args = ap.parse_args()
    all_of_it = collection()
    if args.what == "get":
        if unknown := [n for n in args.words if n not in all_of_it]:
            raise SystemExit(f"no such number: {', '.join(unknown)}. Numbers come from ./run makehuman find")
        for n in args.words:
            get(n, all_of_it[n])
        return
    words = " ".join(args.words).lower().split()
    found = [(n, a) for n, a in all_of_it.items() if a["type"] == args.kind
             and all(w in f"{a['title']} {a.get('category')}".lower() for w in words)]
    for n, a in sorted(found, key=lambda x: int(x[0])):
        print(row(n, a))
    print(f"{len(found)} found")


if __name__ == "__main__":
    main()
