# Extraction bake-off (open question Q4)

Which AI model reads posts best, and which poster text reader to use, judged on accuracy, cost per post and speed.
It picks nothing: the report is for Athul to choose from.

## The data

`data/posts.jsonl` holds **50 labelled sample posts written for testing, not real posts**. Real posts need official
API access we don't have yet (a Reddit app, partner Instagram tokens, listing feeds), and scraping is ruled out.
The sample copies the shapes real posts take: 34 events (14 with the details mostly on a poster image) and 16 that
are not events (recaps, questions, ads, "every Saturday"), relative dates, a little Hinglish, and 6 events posted
on more than one platform for the merge test. Venues are made up, apart from public parks.
`python bakeoff/build_sample_set.py` rebuilds the file and draws the posters.

Caveat: the free `rules` baseline was written alongside this sample, so its scores here flatter it.

To run on real posts later, write them in the same format (one JSON object per line, `label` filled in by hand) and
pass `--data`. The spec asks for 100 real labelled posts with the Tester (P8).

## Run it

```bash
python bakeoff/run.py --free-only   # costs nothing: runs the free options, estimates the rest
python bakeoff/run.py               # also runs every paid option whose key is set (this costs money)
python bakeoff/run.py --only anthropic:claude-haiku-5-5+model
```

Configurations are an extractor plus a poster reader (`none`, `rapidocr`, `google_vision`, or `model`, where the
poster image goes to the model). OpenAI and Gemini join when `BAKEOFF_OPENAI_MODEL` / `BAKEOFF_GEMINI_MODEL` name
a model id and their keys are set. Prices are in `pricing.json`.

Output: `results/report.md` (the table), `results/summary.json`, and one file per configuration in
`results/runs/` with every prediction, for checking by hand.
