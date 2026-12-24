# Postgres 16 with pgvector (title embeddings for duplicate detection, Q8) and PostGIS (maps).
# Built on the pgvector image, which comes from the official Postgres image and already has the
# PostgreSQL apt repository set up, so PostGIS installs from there.
FROM pgvector/pgvector:pg16
RUN apt-get update \
 && apt-get install -y --no-install-recommends postgresql-16-postgis-3 postgresql-16-postgis-3-scripts \
 && rm -rf /var/lib/apt/lists/*
