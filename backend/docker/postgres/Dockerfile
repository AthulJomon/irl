# Postgres 16 with PostGIS (maps) and pgvector (title embeddings for duplicate detection, Q8).
FROM postgis/postgis:16-3.4
RUN apt-get update \
 && apt-get install -y --no-install-recommends postgresql-16-pgvector \
 && rm -rf /var/lib/apt/lists/*
