"""The 50-post bake-off for Q4: which AI model and which poster text reader.

Runs each configuration (an extractor plus a poster reader) over the labelled posts and reports,
per configuration: valid JSON, is_event accuracy, start-time accuracy, field accuracy, cost per post
and seconds per post. It also scores duplicate merging (P5) on the labelled duplicate groups.
It picks nothing: Athul chooses from the report.

    python bakeoff/run.py                       # every configuration that can run here
    python bakeoff/run.py --only rules+rapidocr # one configuration
    python bakeoff/run.py --data my_posts.jsonl # real posts, same format, when we have them

A configuration that needs a key that isn't set is listed as "needs ..." with an estimated cost,
and is not run. Configurations with a paid model cost money when they run, so they run only when
their key is set. Results go to bakeoff/results/.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import statistics
import sys
import time
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path

from irl_api.services.venues import similar_names

from irl_pipeline.config import get_pipeline_settings
from irl_pipeline.embed import LocalEmbedder, cosine, make_embedder
from irl_pipeline.extract.models import make_extractor
from irl_pipeline.extract.ocr import make_ocr
from irl_pipeline.extract.prompt import SYSTEM, Image, PostInput, user_text

HERE = Path(__file__).parent

CLAUDE = ["claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6"]


def configurations() -> list[tuple[str, str, str]]:
    """(extractor kind, model, ocr). Other providers join when their model id is set in the environment."""
    out = [("rules", "", "none"), ("rules", "", "rapidocr")]
    out += [("anthropic", "claude-haiku-5-5", o) for o in ("none", "rapidocr", "model", "google_vision")]
    out += [("anthropic", "claude-sonnet-5-6", o) for o in ("rapidocr", "model")]
    out += [("anthropic", "claude-opus-5-6", "model")]
    if os.environ.get("BAKEOFF_OPENAI_MODEL"):
        out += [("openai", os.environ["BAKEOFF_OPENAI_MODEL"], o) for o in ("rapidocr", "model")]
    if os.environ.get("BAKEOFF_GEMINI_MODEL"):
        out += [("gemini", os.environ["BAKEOFF_GEMINI_MODEL"], o) for o in ("rapidocr", "model")]
    return out


def label(kind: str, model: str, ocr: str) -> str:
    return f"{kind}:{model}+{ocr}" if model else f"{kind}+{ocr}"


def missing_requirements(kind: str, ocr: str) -> list[str]:
    s = get_pipeline_settings()
    need = []
    if kind == "anthropic" and not (s.anthropic_api_key or os.environ.get("ANTHROPIC_API_KEY") or _ant_profile()):
        need.append("ANTHROPIC_API_KEY (or `ant auth login`)")
    if kind == "openai" and not s.openai_api_key:
        need.append("OPENAI_API_KEY")
    if kind == "gemini" and not s.gemini_api_key:
        need.append("GEMINI_API_KEY")
    if ocr == "google_vision" and not s.google_vision_api_key:
        need.append("GOOGLE_VISION_API_KEY")
    if ocr == "rapidocr":
        try:
            import rapidocr_onnxruntime  # noqa: F401
        except ImportError:
            need.append("pip install -e .[ocr]")
    return need


def _ant_profile() -> bool:
    return Path(os.path.expanduser("~/.config/anthropic")).exists()


def load_posts(path: Path) -> list[dict]:
    posts = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    for p in posts:
        p["_images"] = [
            Image((path.parent / img).read_bytes(), "image/png" if img.endswith(".png") else "image/jpeg")
            for img in p.get("images", [])
        ]
    return posts


# ---------- scoring ----------


def _norm(t: str | None) -> set[str]:
    return set(re.sub(r"[^a-z0-9 ]", " ", (t or "").lower()).split()) - {"the", "a", "at", "with", "ft", "of"}


def title_ok(pred, truth) -> bool:
    """Most of the true title's words are there, and the title isn't the whole caption."""
    a, b = _norm(pred), _norm(truth)
    return bool(a and b) and len(a & b) / len(b) >= 0.6 and len(a) <= 2 * len(b) + 3


def same_time(pred: str | None, truth: str) -> bool:
    if not pred:
        return False
    return abs((datetime.fromisoformat(pred) - datetime.fromisoformat(truth)).total_seconds()) < 60


def locality_ok(pred, truth) -> bool:
    if not pred or not truth:
        return pred == truth
    p, t = pred.lower().replace(" ", ""), truth.lower().replace(" ", "")
    return p in t or t in p


def score_one(pred: dict | None, truth: dict) -> dict:
    if pred is None:
        return {"valid": False, "is_event": False}
    out = {"valid": True, "is_event": pred["is_event"] == truth["is_event"]}
    if truth["is_event"]:
        got = pred["is_event"]
        out.update(
            start=got and same_time(pred["starts_at"], truth["starts_at"]),
            title=got and title_ok(pred["title"], truth["title"]),
            venue=got and bool(pred["venue_name"]) and similar_names(pred["venue_name"], truth["venue_name"]),
            locality=got and locality_ok(pred["locality"], truth["locality"]),
            category=got and pred["category"] == truth["category"],
            price=got and pred["price_inr"] == truth["price_inr"],
        )
    return out


def pct(xs: list[bool]) -> float | None:
    return round(100 * sum(xs) / len(xs), 1) if xs else None


def price_of(name: str, prices: dict) -> dict | None:
    models = prices["models"]
    if name in models:
        return models[name]
    wildcard = name.split(":")[0] + ":*"
    return models.get(wildcard)


def estimate_tokens(post: dict, ocr: str) -> tuple[int, int]:
    """Rough tokens per post when a configuration can't run here: 4 characters a token, plus image tokens."""
    pi = PostInput(post["text"], datetime.fromisoformat(post["posted_at"]), post["platform"])
    chars = len(SYSTEM) + len(user_text(pi)) + 1800  # schema
    if ocr in ("rapidocr", "google_vision") and post.get("poster_text_truth"):
        chars += len(post["poster_text_truth"]) + 20
    tokens = math.ceil(chars / 4)
    if ocr == "model":
        tokens += len(post.get("images", [])) * math.ceil(800 * 1000 / 750)  # an 800 x 1000 poster
    return tokens, 120


# ---------- running ----------


def run_config(kind, model, ocr_kind, posts) -> dict:
    extractor = make_extractor(kind, model)
    reader = make_ocr(ocr_kind)
    rows = []
    for p in posts:
        t0 = time.perf_counter()
        poster_text = None
        if reader is not None and reader.name != "none" and p["_images"]:
            poster_text = "\n".join(t for t in (reader.read(i.data) for i in p["_images"]) if t) or None
        ocr_s = time.perf_counter() - t0
        post = PostInput(
            text=p["text"],
            posted_at=datetime.fromisoformat(p["posted_at"]),
            platform=p["platform"],
            poster_text=poster_text,
            images=p["_images"] if (reader is None and extractor.reads_images) else [],
        )
        r = extractor.extract(post)
        pred = None
        if r.draft:
            d = r.draft
            pred = {
                "is_event": d.is_event,
                "title": d.title,
                "category": d.category,
                "starts_at": d.starts_at.isoformat() if d.starts_at else None,
                "venue_name": d.venue_name,
                "locality": d.locality,
                "price_inr": d.price_inr,
                "confidence": d.confidence,
            }
        rows.append(
            {
                "id": p["id"],
                "pred": pred,
                "valid_first_try": r.valid_first_try,
                "error": r.error,
                "input_tokens": r.input_tokens,
                "output_tokens": r.output_tokens,
                "images_ocr": len(p["_images"]) if poster_text is not None or (reader and reader.name != "none") else 0,
                "seconds": ocr_s + r.seconds,
                "ocr_text": poster_text,
                "score": score_one(pred, p["label"]),
            }
        )
    return {"rows": rows, "extractor": extractor.name}


def summarise(name, kind, model, ocr, result, posts, prices) -> dict:
    rows = result["rows"]
    by_id = {p["id"]: p for p in posts}
    events = [r for r in rows if by_id[r["id"]]["label"]["is_event"]]
    poster_events = [r for r in events if by_id[r["id"]].get("images")]
    s = {
        "config": name,
        "ran": True,
        "posts": len(rows),
        "valid_json_first_try_pct": pct([r["valid_first_try"] for r in rows]),
        "valid_json_pct": pct([r["score"]["valid"] for r in rows]),
        "is_event_pct": pct([r["score"]["is_event"] for r in rows]),
        "start_time_pct": pct([r["score"].get("start", False) for r in events]),
        "start_time_poster_only_pct": pct([r["score"].get("start", False) for r in poster_events]),
    }
    for f in ("title", "venue", "locality", "category", "price"):
        s[f"{f}_pct"] = pct([r["score"].get(f, False) for r in events])
    secs = sorted(r["seconds"] for r in rows)
    s["seconds_mean"] = round(statistics.mean(secs), 2)
    s["seconds_p95"] = round(secs[min(len(secs) - 1, int(0.95 * len(secs)))], 2)
    model_name = result["extractor"]
    pr = price_of(model_name, prices)
    tin = sum(r["input_tokens"] for r in rows)
    tout = sum(r["output_tokens"] for r in rows)
    s["input_tokens"], s["output_tokens"] = tin, tout
    ocr_price = prices["ocr"].get(ocr)
    images = sum(len(by_id[r["id"]].get("images", [])) for r in rows) if ocr not in ("none", "model") else 0
    if pr is None or pr.get("input") is None or ocr_price is None:
        s["cost_per_post_usd"] = None
    else:
        total = tin / 1e6 * pr["input"] + tout / 1e6 * pr["output"] + images / 1000 * ocr_price
        s["cost_per_post_usd"] = round(total / len(rows), 6)
        s["cost_per_1000_posts_usd"] = round(1000 * total / len(rows), 2)
    errors = [r["error"] for r in rows if r["error"]]
    s["errors"] = errors[:5]
    ocr_rows = [(r["ocr_text"], by_id[r["id"]]["poster_text_truth"]) for r in rows if r["ocr_text"]]
    if ocr_rows:
        s["ocr_char_similarity_pct"] = round(
            100 * statistics.mean(SequenceMatcher(None, a.upper(), b.upper()).ratio() for a, b in ocr_rows), 1
        )
    return s


def estimate(name, kind, model, ocr, posts, prices, need) -> dict:
    pr = price_of(f"{kind}:{model}" if model else kind, prices)
    s = {"config": name, "ran": False, "needs": need}
    if pr and pr.get("input") is not None:
        toks = [estimate_tokens(p, ocr) for p in posts]
        total = sum(i for i, _ in toks) / 1e6 * pr["input"] + sum(o for _, o in toks) / 1e6 * pr["output"]
        ocr_price = prices["ocr"].get(ocr)
        if ocr_price:
            total += sum(len(p.get("images", [])) for p in posts) / 1000 * ocr_price
        s["estimated_cost_per_post_usd"] = round(total / len(posts), 6)
        s["estimated_cost_per_1000_posts_usd"] = round(1000 * total / len(posts), 2)
        s["estimated_cost_whole_bakeoff_usd"] = round(total * 1.15, 4)  # +15% for retries
    return s


def merge_eval(posts: list[dict], embedder_kind: str = "local") -> dict:
    """Pairwise duplicate detection on the labelled events, using the labelled fields."""
    events = [p for p in posts if p["label"]["is_event"]]
    emb = LocalEmbedder() if embedder_kind == "local" else make_embedder(embedder_kind)
    vecs = emb.embed([p["label"]["title"] for p in events])
    s = get_pipeline_settings()
    pairs = []
    for i in range(len(events)):
        for j in range(i + 1, len(events)):
            a, b = events[i]["label"], events[j]["label"]
            same_place = similar_names(a["venue_name"], b["venue_name"])
            dt = abs((datetime.fromisoformat(a["starts_at"]) - datetime.fromisoformat(b["starts_at"])).total_seconds())
            truth = bool(events[i]["duplicate_group"]) and events[i]["duplicate_group"] == events[j]["duplicate_group"]
            pairs.append((same_place and dt <= s.merge_start_minutes * 60, cosine(vecs[i], vecs[j]), truth))
    sweep = []
    for th in (0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9):
        pred = [(ok and sim >= th, truth) for ok, sim, truth in pairs]
        tp = sum(1 for p, t in pred if p and t)
        fp = sum(1 for p, t in pred if p and not t)
        fn = sum(1 for p, t in pred if not p and t)
        sweep.append(
            {
                "threshold": th,
                "duplicates_merged_pct": round(100 * tp / (tp + fn), 1) if tp + fn else None,
                "wrong_merges_pct": round(100 * fp / len(pairs), 2),
                "wrong_merges": fp,
            }
        )
    true_pairs = sum(t for *_, t in pairs)
    return {"embedder": emb.name, "true_duplicate_pairs": true_pairs, "pairs": len(pairs), "sweep": sweep}


def write_report(summaries: list[dict], merge: dict, path: Path, data_note: str) -> None:
    ran = [s for s in summaries if s["ran"]]
    lines = [
        "# irl. extraction bake-off (Q4)",
        "",
        data_note,
        "",
        "Targets from the spec (P3): valid JSON for 100% of calls; at least 90% correct is_event and 85% correct "
        "start time.",
        "",
        "## Configurations that ran",
        "",
        "| Configuration | Valid JSON | is_event | Start time | Start time (poster-only posts) | Title | Venue "
        "| Price | Cost per 1,000 posts | Seconds per post (mean / p95) |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for s in ran:
        per_k = s.get("cost_per_1000_posts_usd")
        cost = f"${per_k:.2f}" if per_k is not None else "price not set"
        lines.append(
            f"| {s['config']} | {s['valid_json_pct']}% | {s['is_event_pct']}% | {s['start_time_pct']}% | "
            f"{s['start_time_poster_only_pct']}% | {s['title_pct']}% | {s['venue_pct']}% | {s['price_pct']}% | "
            f"{cost} | {s['seconds_mean']} / {s['seconds_p95']} |"
        )
    ocr = [s for s in ran if "ocr_char_similarity_pct" in s]
    if ocr:
        lines += ["", "Poster text reader accuracy (characters matching the poster, all posters):", ""]
        seen = set()
        for s in ocr:
            reader = s["config"].split("+")[-1]
            if reader not in seen:
                seen.add(reader)
                lines.append(f"- {reader}: {s['ocr_char_similarity_pct']}%")
    waiting = [s for s in summaries if not s["ran"]]
    if waiting:
        lines += [
            "",
            "## Configurations that need a key before they can run",
            "",
            "| Configuration | Needs | Estimated cost per 1,000 posts | Estimated cost of this 50-post run |",
            "|---|---|---|---|",
        ]
        for s in waiting:
            est = s.get("estimated_cost_per_1000_posts_usd")
            whole = s.get("estimated_cost_whole_bakeoff_usd")
            lines.append(
                f"| {s['config']} | {', '.join(s['needs'])} | {f'${est:.2f}' if est is not None else 'price not set'} "
                f"| {f'${whole:.4f}' if whole is not None else '-'} |"
            )
        lines += [
            "",
            "Estimates count about 4 characters per token, about 1,070 tokens per 800 x 1,000 poster sent to a "
            "model, and 120 output tokens per post, at the prices in bakeoff/pricing.json. They are not measured.",
        ]
    lines += [
        "",
        f"## Duplicate merging (P5), {merge['embedder']} embedder, labelled fields",
        "",
        f"{merge['true_duplicate_pairs']} true duplicate pairs among {merge['pairs']} event pairs. Spec target: at "
        "least 90% of true duplicates merged and under 2% wrong merges. A pair merges when the venue matches, "
        "the starts are within 60 minutes, and title similarity reaches the threshold.",
        "",
        "| Title similarity threshold | Duplicates merged | Wrong merges |",
        "|---|---|---|",
    ]
    for r in merge["sweep"]:
        merged, wrong, wrong_pct = r["duplicates_merged_pct"], r["wrong_merges"], r["wrong_merges_pct"]
        lines.append(f"| {r['threshold']} | {merged}% | {wrong} ({wrong_pct}%) |")
    path.write_text("\n".join(lines) + "\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, default=HERE / "data" / "posts.jsonl")
    ap.add_argument("--only", action="append", help="configuration label, e.g. rules+rapidocr")
    ap.add_argument("--out", type=Path, default=HERE / "results")
    ap.add_argument(
        "--free-only", action="store_true", help="run only configurations that cost nothing; estimate the rest"
    )
    args = ap.parse_args(argv)

    posts = load_posts(args.data)
    prices = json.loads((HERE / "pricing.json").read_text())
    sample = all(p.get("sample") for p in posts)
    note = (
        f"**Data: {len(posts)} labelled SAMPLE posts written for testing, not real posts** (see "
        "bakeoff/build_sample_set.py). Re-run on real posts once the collectors have API access. The free `rules` "
        "baseline was written alongside this sample, so its scores here flatter it."
        if sample
        else f"Data: {len(posts)} labelled posts from {args.data.name}."
    )
    summaries = []
    for kind, model, ocr in configurations():
        name = label(kind, model, ocr)
        if args.only and name not in args.only:
            continue
        need = missing_requirements(kind, ocr)
        if args.free_only and kind not in ("rules",) or args.free_only and ocr == "google_vision":
            need = need or ["a run without --free-only (it costs money)"]
        if need:
            summaries.append(estimate(name, kind, model, ocr, posts, prices, need))
            print(f"skip {name}: needs {', '.join(need)}")
            continue
        print(f"running {name} ...", flush=True)
        result = run_config(kind, model, ocr, posts)
        s = summarise(name, kind, model, ocr, result, posts, prices)
        summaries.append(s)
        (args.out / "runs").mkdir(parents=True, exist_ok=True)
        (args.out / "runs" / f"{re.sub(r'[^a-z0-9.+-]', '_', name.lower())}.json").write_text(
            json.dumps(result["rows"], indent=1, ensure_ascii=False)
        )
        print(f"  is_event {s['is_event_pct']}%  start {s['start_time_pct']}%  valid {s['valid_json_pct']}%")
    merge = merge_eval(posts)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "summary.json").write_text(json.dumps({"configs": summaries, "merge": merge}, indent=1))
    write_report(summaries, merge, args.out / "report.md", note)
    print(f"report: {args.out / 'report.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
