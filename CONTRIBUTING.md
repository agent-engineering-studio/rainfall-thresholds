# Contributing

Issues and pull requests are welcome.

- Run the gate before pushing, the same CI runs. With Docker: `make build`
  (the tests run inside the build). With uv:

  ```bash
  uv run ruff check && uv run ruff format --check
  uv run mypy
  uv run pytest --cov
  uv run python -m benchmarks.run --check && uv run python -m benchmarks.faithful --check
  cd app && uv run pytest
  ```

  Other tasks, with uv: the docs `uv run --group docs zensical build --strict`
  and `uv run --group docs python tools/build_llms.py`; the README charts
  `uv run --with matplotlib python docs/make_figures.py`; the notebooks again
  `cd notebooks && uv run --group examples jupyter nbconvert --to notebook --execute --inplace *.ipynb`.
- `app/` runs on the library of this repository (a path dependency), so its
  lock file holds the library's metadata: after changing the root
  `pyproject.toml`, run `uv lock` in `app/` too, or the `app` job fails.
- The package imports no sister library (dpc-radar, ispra-idrogeo, Limen);
  a test checks it. Notebooks and `app/` may use them (see the README).
- Commits follow [Conventional Commits](https://www.conventionalcommits.org/).
- Contributions are accepted under the project's license, Apache-2.0
  (section 5 of the license: inbound = outbound). No separate CLA.
