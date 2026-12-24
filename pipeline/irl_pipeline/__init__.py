"""irl. ingestion pipeline (spec tasks P1 to P8).

Five stages in a straight line on the Celery queue. Each reads the previous stage's rows in
Postgres and writes its own, so any stage can be re-run alone:

1. sources   rows in ``sources`` (set by hand in Phase 0, see ``irl_pipeline.sources``)
2. collect   ``collectors``: official APIs and partner feeds only, into ``raw_posts``
3. extract   ``extract``: AI model on caption plus poster text, into ``raw_posts.draft``
4. place     ``place`` and ``merge``: venue via Google Places, then attach to an event or make one
5. trust     ``trust``: score and auto-publish; ``feedback`` feeds user signals back in
"""
