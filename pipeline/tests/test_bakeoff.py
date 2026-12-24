import json
import sys
from pathlib import Path

BAKEOFF = Path(__file__).parent.parent / "bakeoff"
sys.path.insert(0, str(BAKEOFF))

import run  # noqa: E402


def test_sample_set_is_labelled():
    posts = [json.loads(line) for line in (BAKEOFF / "data" / "posts.jsonl").read_text().splitlines()]
    assert len(posts) == 50 and all(p["sample"] for p in posts)
    events = [p for p in posts if p["label"]["is_event"]]
    assert len(events) == 34
    for p in posts:
        for img in p["images"]:
            assert (BAKEOFF / "data" / img).exists()


def test_free_run_scores_and_estimates_without_spending(tmp_path):
    assert (
        run.main(
            [
                "--free-only",
                "--only",
                "rules+none",
                "--only",
                "anthropic:claude-haiku-5-5+model",
                "--out",
                str(tmp_path),
            ]
        )
        == 0
    )
    summary = json.loads((tmp_path / "summary.json").read_text())
    by = {c["config"]: c for c in summary["configs"]}
    assert by["rules+none"]["ran"] and by["rules+none"]["valid_json_pct"] == 100.0
    assert not by["anthropic:claude-haiku-5-5+model"]["ran"]
    assert by["anthropic:claude-haiku-5-5+model"]["estimated_cost_per_post_usd"] > 0
    assert "SAMPLE" in (tmp_path / "report.md").read_text()
    assert summary["merge"]["true_duplicate_pairs"] == 7


def test_scoring_rules():
    truth = {
        "is_event": True,
        "title": "Indie night with The Lumens",
        "category": "Music",
        "starts_at": "2026-12-26T20:00:00+05:30",
        "venue_name": "The Lumen Room",
        "locality": "Indiranagar",
        "price_inr": 500,
    }
    pred = {**truth, "title": "The Lumens indie night", "venue_name": "Lumen Room", "locality": "indiranagar"}
    s = run.score_one(pred, truth)
    assert all(s.values())
    s = run.score_one({**pred, "starts_at": "2026-12-26T19:00:00+05:30"}, truth)
    assert not s["start"]
    assert run.score_one(None, truth) == {"valid": False, "is_event": False}
