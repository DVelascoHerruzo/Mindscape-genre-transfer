"""Consistency checks for the static site and the model server (docs/engineering/CONSTITUTION.md).

    python scripts/check_site.py          # from the repository root; needs pyyaml

Checks that:
  * site/js/config.js holds valid JSON and its genres, presets and methods are complete;
  * demo/manifest.json, demo/metrics.json and models/vae/vae_meta.json parse and agree with config.js;
  * every file the manifest and index.html point to exists, and every local URL is relative
    (the site is served from /Mindscape-genre-transfer/ on GitHub Pages);
  * every local stylesheet and script in index.html ends in ?v=dev, which the deploy stamps with the
    commit, so a browser never mixes a new page with cached old CSS/JS;
  * every model that does not run in the browser (ACE-Step + LoRA, MusicGen, the Orchestra GPT: the site
    plays the team's examples) has an example for every demo clip and every other genre, or, for a model
    with "targets" (the Orchestra GPT goes to classical only), for every target of the clips it covers;
  * server/presets.yaml (the team's experiment server, not used by the site) covers every genre and server model;
  * no file under site/ is a WAV or over GitHub's 100 MB limit.
Exits 1 with a list of problems, 0 when everything passes. Never changes anything.
"""

import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
problems = []


def problem(msg):
    problems.append(msg)


def load_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001 - report any parse error
        problem(f"{path.relative_to(ROOT)}: {e}")
        return None


def load_config():
    text = (SITE / "js/config.js").read_text(encoding="utf-8")
    m = re.search(r"^window\.MS_CONFIG\s*=\s*(\{.*\});?\s*$", text, re.S | re.M)
    if not m:
        problem("site/js/config.js: no 'window.MS_CONFIG = {...};' at the start of a line")
        return None
    try:
        return json.loads(m.group(1))
    except json.JSONDecodeError as e:
        problem(f"site/js/config.js: the config object is not strict JSON ({e})")
        return None


def site_file(url, where):
    """A local URL from the site must be relative and point at an existing file."""
    if url.startswith("/"):
        problem(f"{where}: root-absolute URL {url!r} breaks under /Mindscape-genre-transfer/; make it relative")
        return
    path = SITE / url.split("#")[0].split("?")[0]
    if not path.exists():
        problem(f"{where}: {url!r} does not exist")


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        for k, v in attrs:
            if k in ("src", "href") and v:
                self.urls.append(v)


def is_local(url):
    return not re.match(r"^(https?:|data:|mailto:|#|javascript:)", url)


def main():
    cfg = load_config()
    manifest = load_json(SITE / "demo/manifest.json")
    metrics = load_json(SITE / "demo/metrics.json")
    meta = load_json(SITE / "models/vae/vae_meta.json")
    presets = yaml.safe_load((ROOT / "server/presets.yaml").read_text(encoding="utf-8"))

    if cfg:
        genres = [g["id"] for g in cfg["genres"]]
        preset_ids = [p["id"] for p in cfg["presets"]]
        methods = {m["id"]: m for m in cfg["methods"]}
        for g in cfg["genres"]:
            for k in ("id", "label", "palette", "accent"):
                if k not in g:
                    problem(f"config.js genre {g.get('id')}: missing {k}")
        for m in cfg["methods"]:
            for k in ("id", "label", "short", "kind", "tagline", "runs", "params"):
                if k not in m:
                    problem(f"config.js method {m.get('id')}: missing {k}")
            # {} = the strength does not apply (the Orchestra GPT); otherwise one parameter per preset
            if ("browser" in m.get("runs", []) or "server" in m.get("runs", [])) and m.get("params") and set(m["params"]) != set(preset_ids):
                problem(f"config.js method {m['id']}: params must cover presets {preset_ids}")
        server_models = [m["id"] for m in cfg["methods"] if "server" in m["runs"]]

        if meta and sorted(meta["genres"]) != sorted(genres):
            problem(f"vae_meta.json genres {meta['genres']} differ from config.js {genres}")
        for f in ("encoder.onnx", "decoder.onnx"):
            if not (SITE / "models/vae" / f).exists():
                problem(f"site/models/vae/{f} is missing (python -m vae.export_web in model/)")

        if manifest:
            for s in manifest.get("sources", []):
                where = f"manifest source {s.get('id')}"
                if s.get("genre") not in genres:
                    problem(f"{where}: unknown genre {s.get('genre')!r}")
                site_file(s["audio"], where)
                for model, by_target in s.get("outputs", {}).items():
                    if model not in methods:
                        problem(f"{where}: unknown model {model!r}")
                    for target, url in by_target.items():
                        if target not in genres or target == s.get("genre"):
                            problem(f"{where}: bad target {target!r} for {model}")
                        site_file(url, f"{where} → {model}/{target}")
            for m in cfg["methods"]:
                if "browser" in m["runs"]:
                    continue
                # A model with "targets" goes only to those genres (the Orchestra GPT: classical), and only from
                # the sources it has examples for; every other examples model covers every direction.
                targets = set(m.get("targets", genres))
                if targets - set(genres):
                    problem(f"config.js method {m['id']}: unknown targets {sorted(targets - set(genres))}")
                covered = [s for s in manifest.get("sources", []) if m["id"] in (s.get("outputs") or {})]
                if not covered:
                    problem(f"manifest: no examples at all for {m['id']}")
                for s in (covered if "targets" in m else manifest.get("sources", [])):
                    have = set((s.get("outputs") or {}).get(m["id"], {}))
                    want = targets - {s.get("genre")}
                    if have != want:
                        problem(f"manifest source {s.get('id')}: {m['id']} examples {sorted(have)} should be {sorted(want)}")
            for g in genres:
                if g not in manifest.get("references", {}):
                    problem(f"manifest references: missing {g} (the Studio offers it next to the examples)")
            for g, url in manifest.get("references", {}).items():
                if g not in genres:
                    problem(f"manifest reference: unknown genre {g!r}")
                site_file(url, f"manifest reference {g}")

        if metrics:
            known = set(methods) | {"source", "reference"}
            for r in metrics.get("rows", []):
                if r.get("model") not in known or r.get("source") not in genres or r.get("target") not in genres:
                    problem(f"metrics.json row has unknown ids: {r.get('model')} {r.get('source')}→{r.get('target')}")
            # the three audio models of the gallery (scripts/build_demo.py); the Orchestra GPT has none
            for m in [m["id"] for m in cfg["methods"] if m["id"] in server_models and not m.get("targets")]:
                if m != "vae" and m not in metrics.get("summary", {}):
                    problem(f"metrics.json summary is missing {m}")

        for g in genres:
            if g not in (cfg.get("captions") or {}):
                problem(f"config.js captions: missing {g}")
        for m in server_models:
            if m not in presets:
                problem(f"server/presets.yaml: no section for server model {m!r}")
        lora_paths = ((presets.get("ace-step-lora") or {}).get("lora") or {}).get("paths") or {}
        for g in ["all"] + genres:
            if g not in lora_paths:
                problem(f"server/presets.yaml ace-step-lora.lora.paths: missing {g}")

    links = Links()
    links.feed((SITE / "index.html").read_text(encoding="utf-8"))
    for url in links.urls:
        if is_local(url):
            site_file(url, "index.html")
            if url.split("?")[0].endswith((".css", ".js")) and not url.endswith("?v=dev"):
                problem(f"index.html: {url} must end in ?v=dev (cache-busting, stamped on deploy)")

    for f in SITE.rglob("*"):
        if f.is_file():
            if f.suffix.lower() == ".wav":
                problem(f"{f.relative_to(ROOT)}: WAV files are not published (encode to MP3)")
            if f.stat().st_size > 95 * 1024 * 1024:
                problem(f"{f.relative_to(ROOT)}: over 95 MB (GitHub rejects files over 100 MB)")

    if problems:
        print(f"{len(problems)} problem(s):")
        for p in problems:
            print("  -", p)
        sys.exit(1)
    print("site check passed")


if __name__ == "__main__":
    main()
