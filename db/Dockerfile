# Your db image. Edit freely.
# Base image gives you Postgres 17 + pgvector; we add PostGIS on top.
# Pinned to a Debian release: the bare pg17 tag moved bookworm -> trixie under the
# existing volume and changed glibc's collation. Changing this line
# needs a REINDEX DATABASE + ALTER DATABASE ... REFRESH COLLATION VERSION after.
FROM pgvector/pgvector:pg17-trixie

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        postgresql-17-postgis-3 \
        postgresql-17-postgis-3-scripts \
 && rm -rf /var/lib/apt/lists/*
