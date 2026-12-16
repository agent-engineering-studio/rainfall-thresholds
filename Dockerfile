# rainfall-thresholds in two images (`make build` builds both, from compose.yaml):
#
#   notebooks   the example notebooks, on http://localhost:8881 (`make up`)
#   checks      the CI gate, run while the image is built: ruff, mypy --strict,
#               pytest with 100 % coverage, the benchmarks. A failure stops the build.
#
# The names come from compose.yaml: rainfall-thresholds-notebooks.
FROM python:3.13-slim AS base

COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/uv

# Notebook 04 reads the radar with dpc-radar: rasterio brings its own GDAL,
# which needs libexpat from the system.
RUN apt-get update && apt-get install -y --no-install-recommends libexpat1 \
    && rm -rf /var/lib/apt/lists/*

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1

WORKDIR /app


FROM base AS notebooks

# The dependencies first: this layer is rebuilt only when they change.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --group examples --no-install-project

COPY README.md LICENSE ./
COPY src src
RUN uv sync --locked --no-dev --group examples --no-editable

# What the notebooks and the benchmark read, at the same relative paths.
COPY benchmarks benchmarks
COPY tests/fixtures tests/fixtures
COPY notebooks notebooks

RUN python -c "import rainfall_thresholds, matplotlib, jupyterlab; print(rainfall_thresholds.__version__)"

EXPOSE 8888
WORKDIR /app/notebooks
CMD ["jupyter", "lab", "--ip=0.0.0.0", "--port=8888", "--no-browser", "--allow-root", \
     "--ServerApp.token=", "--ServerApp.password=", "--ServerApp.root_dir=/app"]


FROM base AS checks
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project
COPY . .
RUN uv sync --locked
RUN ruff check && ruff format --check \
    && mypy \
    && pytest --cov --cov-report=term-missing \
    && python -m benchmarks.run --check \
    && python -m benchmarks.faithful --check
