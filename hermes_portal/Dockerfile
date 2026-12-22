ARG BUILD_FROM
FROM $BUILD_FROM

# Home-Assistant-Add-on: Hermes Portal
# ------------------------------------
# Pre-built im CI auf GHCR gepusht (siehe .github/workflows/addon.yml). HA-
# Supervisor zieht das fertige Image statt lokal zu bauen — gibt User korrekte
# Layer-für-Layer-Fortschrittsanzeige beim Update und zählt jeden HA-Install
# als GHCR-Package-Download.
#
# Layer-Struktur ist bewusst granular gehalten, damit Docker-Pull viele kleine
# Schritte zeigt (statt eines großen "Lädt…" ohne Prozent).

ARG BUILD_VERSION

# OCI-Labels
LABEL org.opencontainers.image.title="Hermes Portal" \
      org.opencontainers.image.description="Webfrontend für den Hermes-Agent" \
      org.opencontainers.image.source="https://github.com/jayjojayson/Hermes-Portal" \
      org.opencontainers.image.licenses="Apache-2.0" \
      org.opencontainers.image.version="${BUILD_VERSION}"

# ─────────────────────────────────────────────────────────────────────
# Layer 1: System-Pakete (selten geändert → gut gecached)
# ─────────────────────────────────────────────────────────────────────
RUN apk add --no-cache python3 py3-pip openssh-client tzdata curl tini

WORKDIR /app

# ─────────────────────────────────────────────────────────────────────
# Layer 2: Python-Dependencies — separater Layer damit Code-Änderungen
#          (templates/static/i18n) den teuren pip-install nicht invalidieren.
# ─────────────────────────────────────────────────────────────────────
COPY _wiki_server/requirements.txt /app/requirements.txt
RUN pip install --break-system-packages --no-cache-dir -r /app/requirements.txt

# ─────────────────────────────────────────────────────────────────────
# Layer 3: Monaco-Editor (~14 MB JS/CSS) — eigenes Layer, weil das beim
#          ersten Build groß ist und sich danach selten ändert.
# ─────────────────────────────────────────────────────────────────────
COPY _wiki_server/scripts /app/scripts
RUN python3 /app/scripts/fetch_monaco.py

# ─────────────────────────────────────────────────────────────────────
# Layer 4-7: App-Code in mehreren COPY-Schritten — jede Direktwie-
#            Änderung erzeugt nur einen kleinen Layer-Diff, HA-Supervisor
#            zeigt damit beim Update mehr Progress-Ticks.
# ─────────────────────────────────────────────────────────────────────
COPY _wiki_server/i18n      /app/i18n
COPY _wiki_server/templates /app/templates
COPY _wiki_server/static    /app/static
COPY _wiki_server/__version__.py \
     _wiki_server/config.py \
     _wiki_server/hermes_client.py \
     _wiki_server/hermes_chat.py \
     _wiki_server/hermes_live.py \
     _wiki_server/hermes_kanban.py \
     _wiki_server/hermes_mcp.py \
     _wiki_server/hermes_usage.py \
     _wiki_server/system_history.py \
     _wiki_server/i18n.py \
     _wiki_server/wiki_app.py \
     _wiki_server/entry_pyinstaller.py \
     /app/

# Optional: Defaults für die config.json (wird beim ersten Start nach
# /data/config.json kopiert wenn die noch leer ist)
COPY _wiki_server/config.defaults.json /app/config.defaults.json

# ─────────────────────────────────────────────────────────────────────
# Layer 8: HA-Entry-Point
# ─────────────────────────────────────────────────────────────────────
COPY hermes_portal/run.sh /run.sh
RUN chmod +x /run.sh

ENV HP_DATA_DIR=/data \
    HP_CONFIG_FILE=/data/config.json \
    PYTHONUNBUFFERED=1

EXPOSE 8090
# Auf Alpine landet `tini` unter /sbin/tini (nicht /usr/bin/tini wie auf Debian).
ENTRYPOINT ["/sbin/tini", "--"]
CMD ["/run.sh"]
