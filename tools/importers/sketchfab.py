"""Import a Sketchfab model: check its licence, record provenance, download the GLB.

  ./run sketchfab MODEL_URL_OR_UID [--name NAME] [--accept-warning]

Writes source_assets/imports/sketchfab/<name>/:
  provenance.yaml   source URL, author, licence, attribution line, date
  model.glb         only when SKETCHFAB_API_TOKEN is set (sketchfab.com > Settings > Password & API)

Without a token, download the glTF yourself from the model page and put model.glb next to the
provenance file. The licence check runs either way.

Refused: licences other than CC0, CC-BY and CC-BY-SA; models and users in denylist.yaml;
models whose name, tags or description contain a warning word, unless --accept-warning.
"""

import argparse
import datetime
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

import yaml

API = "https://api.sketchfab.com/v3"
HERE = Path(__file__).parent
REPO = Path(os.environ.get("REPO", "/repo"))
ALLOWED = {"cc0": "CC0-1.0", "by": "CC-BY-4.0", "by-sa": "CC-BY-SA-4.0"}


def uid_of(text):
    m = re.search(r"([0-9a-f]{32})", text)
    if not m:
        raise SystemExit(f"no Sketchfab model id in '{text}'")
    return m.group(1)


def get_json(url, token=None):
    req = urllib.request.Request(url, headers={"User-Agent": "npc-world-importer"})
    if token:
        req.add_header("Authorization", f"Token {token}")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def check(meta, deny, accept_warning):
    """Return (ok, reasons, warnings)."""
    reasons, warnings = [], []
    slug = (meta.get("license") or {}).get("slug", "")
    if slug not in ALLOWED:
        label = (meta.get("license") or {}).get("label", "none")
        reasons.append(f"licence '{label}' is not CC0, CC-BY or CC-BY-SA")
    if meta["uid"] in (deny.get("models") or {}):
        reasons.append(f"denylisted model: {deny['models'][meta['uid']]}")
    user = meta.get("user", {}).get("username", "")
    if user in (deny.get("users") or {}):
        reasons.append(f"denylisted user {user}: {deny['users'][user]}")
    text = " ".join([meta.get("name", ""), meta.get("description") or "",
                     " ".join(t.get("name", "") for t in meta.get("tags", []))]).lower()
    for word in deny.get("warning_words") or []:
        if re.search(r"(?<![a-z0-9])" + re.escape(word) + r"(?![a-z0-9])", text):
            warnings.append(f"mentions '{word}'")
    if warnings and not accept_warning:
        reasons.append("warning words found (" + ", ".join(warnings) + "); check by hand, then pass --accept-warning")
    if slug == "by-sa":
        warnings.append("CC-BY-SA: anything derived from this model must stay CC-BY-SA")
    return not reasons, reasons, warnings


def provenance(meta, today):
    user = meta.get("user", {})
    author = user.get("displayName") or user.get("username")
    lic = meta.get("license") or {}
    url = meta.get("viewerUrl") or f"https://sketchfab.com/3d-models/{meta['uid']}"
    return {
        "source": url,
        "title": meta.get("name"),
        "author": author,
        "author_url": user.get("profileUrl"),
        "licence": ALLOWED.get(lic.get("slug"), lic.get("label")),
        "licence_url": lic.get("url"),
        "attribution": f"\"{meta.get('name')}\" by {author} ({url}), licensed under {lic.get('label')}",
        "fetched": today,
        "changes": "none yet",
    }


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:48] or "model"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model", help="model URL or 32-character id")
    ap.add_argument("--name", help="folder name; default from the model title")
    ap.add_argument("--accept-warning", action="store_true")
    args = ap.parse_args(argv)

    deny = yaml.safe_load((HERE / "denylist.yaml").read_text())
    meta = get_json(f"{API}/models/{uid_of(args.model)}")
    ok, reasons, warnings = check(meta, deny, args.accept_warning)
    print(f"{meta['name']} by {meta['user']['username']}: {(meta.get('license') or {}).get('label')}")
    for w in warnings:
        print(f"  warning: {w}")
    if not ok:
        for r in reasons:
            print(f"  refused: {r}")
        sys.exit(1)

    folder = REPO / "source_assets" / "imports" / "sketchfab" / (args.name or slugify(meta["name"]))
    folder.mkdir(parents=True, exist_ok=True)
    prov = provenance(meta, datetime.date.today().isoformat())
    (folder / "provenance.yaml").write_text(yaml.safe_dump(prov, sort_keys=False, allow_unicode=True))
    print(f"  wrote {folder.relative_to(REPO)}/provenance.yaml")

    token = os.environ.get("SKETCHFAB_API_TOKEN")
    if not token:
        print(f"  no SKETCHFAB_API_TOKEN: download the glTF from {prov['source']} "
              f"and save it as {folder.relative_to(REPO)}/model.glb")
        return
    if not meta.get("isDownloadable"):
        sys.exit("  refused: the author has not made this model downloadable")
    links = get_json(f"{API}/models/{meta['uid']}/download", token)
    if "glb" not in links:
        sys.exit(f"  no GLB offered (formats: {', '.join(links)}); download it from the model page")
    out = folder / "model.glb"
    urllib.request.urlretrieve(links["glb"]["url"], out)
    print(f"  wrote {out.relative_to(REPO)} ({out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
