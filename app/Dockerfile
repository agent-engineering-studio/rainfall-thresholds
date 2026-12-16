# The calibration bench: the API and its page, Bootstrap Italia fonts and Leaflet
# served by the page itself (no CDN; the map tiles come from OpenStreetMap). Built from the root of the repository, because the app
# runs on the library of this repository:
#
#   make up                          http://localhost:3001
#
# The `checks` stage runs the tests of the app while it is built (`make build`).
FROM node:22-slim AS vendor
WORKDIR /vendor
COPY app/package.json ./
RUN npm install --no-audit --no-fund --silent \
    && mkdir -p bootstrap-italia \
    && cp -R node_modules/bootstrap-italia/dist/css node_modules/bootstrap-italia/dist/fonts bootstrap-italia/ \
    && mkdir -p leaflet \
    && cp node_modules/leaflet/dist/leaflet.js node_modules/leaflet/dist/leaflet.css leaflet/

FROM python:3.13-slim AS ui
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    TARATURA_DATI=/srv/app/data/italica_v4_eventi.csv \
    TARATURA_STATIC=/srv/app/static

# The library first, then the app on top of it.
WORKDIR /srv
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src src
COPY app/pyproject.toml app/uv.lock app/
COPY app/src app/src
WORKDIR /srv/app
RUN uv sync --locked --no-dev --no-editable

COPY app/data data
COPY app/static static
COPY --from=vendor /vendor/bootstrap-italia static/vendor/bootstrap-italia
COPY --from=vendor /vendor/leaflet static/vendor/leaflet

RUN python -c "from taratura.api import catalogo; assert len(catalogo()) == 5974"
EXPOSE 8000
USER nobody
CMD ["uvicorn", "taratura.api:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]


FROM python:3.13-slim AS checks
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1
WORKDIR /srv
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src src
COPY app app
WORKDIR /srv/app
RUN uv sync --locked
RUN pytest -q && uv run --no-sync --with mypy mypy --strict src tests
