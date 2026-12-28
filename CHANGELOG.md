# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Changed

- The calibration bench (`app/`, 0.6.0) opens on **landslides that really
  happened**: 1,170 IdroGEO landslides dated to the day, 2018-2025 (slides,
  flows, complex, areas of shallow landslides), each a point coloured by the
  radar rain of the two days before against the national line: above,
  below, no rain seen, not measured. A click opens the landslide's card
  (where, when, which type, mm in how many hours, what the line asked, and
  that the radar under-reads the rain). Regions are outlines; a click inside
  one opens its card. False alarms, report and export are all in the
  technical mode. The method page gains a section on these points. The data,
  `app/static/data/frane.json` (CC BY-SA 4.0), is made by
  `tools/frane_mappa.py` from the radar measure of Limen already in
  `benchmarks/measures/` and IdroGEO through ispra-idrogeo.

- The calibration bench (`app/`, 0.5.0): **Come funziona** is a page of its
  own, `metodo.html`, long and detailed. Fourteen sections, each opening
  with a plain-words summary and then the technical detail: what the bench
  is and is not, what a rainfall threshold is, the e-ITALICA data, Caine's
  law, the fit step by step, T1/T5/T10, the national lines (table), the
  calibration of every region with its Wilson interval and the durations
  covered (table), a regional line, false alarms, limits, the report and the
  export, a glossary, sources and licences. Its tables are filled from the
  API. The report and the export move to the technical mode, each with a line
  saying whom it is for. `/api/config` adds `nazionali` and
  `affidabilita[*].durate_h`.

- The calibration bench (`app/`, 0.4.0) opens on a map of Italy on
  OpenStreetMap (Leaflet, served by the page), with the ISTAT regional
  boundaries (1 January 2025, generalised, CC BY 4.0, simplified to 800 m in
  `app/static/data/regioni.geojson`) coloured by how well the national line
  fits each region. A click opens the region's card in a dialog: the verdict
  and the hundred dots, the two lines compared, millimetres by duration, how
  cautious, and what to do next. A list of regions does the same from the
  keyboard. The technical mode uses the same map. The tiles come from
  tile.openstreetmap.org (the README says so); without network the
  boundaries stay on a plain background.

- The calibration bench (`app/`, 0.3.0) is redesigned in two levels. The
  **guided path**, for people outside the field, asks three questions: where
  you are (a tile map of Italy), whether the national threshold holds there
  (a verdict in one sentence and a hundred dots: the region's landslides the
  national line would have missed, against the 5 in 100 expected), and
  whether you need your own (the rain in a day of both lines, how many
  landslides each would have missed, millimetres by duration, how cautious).
  The **technical mode** (`#tecnico`) keeps every control: several regions,
  seasons, landslide types, the body's own landslides, alpha and beta,
  T1/T5/T10, the log-log chart. The gauge file is uploaded instead of pasted.
  `/api/config` adds `affidabilita` (the calibration of every region) and
  `/api/taratura` adds `sotto_riferimento`. The page loads only the fonts of
  Bootstrap Italia, with its own light and dark colours.
- The Makefile has three commands: `make build` builds every image and runs
  the CI gate inside the build (ruff, `mypy --strict`, pytest at 100 %, the
  benchmarks, the tests of `app/`: a failure stops it), `make up` starts the
  calibration bench (3001) and the notebooks (8881) in the background, `make
  down` removes them. The other targets are gone; their `uv` commands are in
  CONTRIBUTING.md. The `bench` and `python` services are gone from
  compose.yaml: the benchmarks run in `make build`.

### Added

- The calibration bench (`app/`, 0.2.0) writes a draft technical report
  with Claude (`POST /api/relazione`, section 5 of the page). Optional: off
  without `ANTHROPIC_API_KEY`. The bench recomputes the threshold and the
  cost, Claude writes from those facts only, and `check_text` (Italian)
  checks every number with its unit: one rewrite, then no draft. The alert
  rule and the "to be read and signed" note are added by the code. Only
  summary numbers reach Claude, never the gauge series nor the landslide
  dates. The wheel does not change and does not depend on `anthropic`.

### Fixed

- `notebooks/04_radar_on_dated_landslides`: a radar frame the DPC service
  fails to give (503, an expired download link) no longer stops the notebook.
  Its hour is not measured, and the failures are counted; the weekly CI run
  shows them as a warning.

## [0.8.0] - 2026-12-16

The quality of a threshold as the Italian literature measures it: the true
skill statistic, the ROC curve and the cutoff that maximises the skill.

### Added

- `Skill.tss`: the true skill statistic (Hanssen-Kuipers), hit rate minus
  alert share; 0 is chance, 1 is perfect, `None` when a side is unknown.
- `roc(landslides, ordinary) -> list[Skill]`: a `Skill` at `inf` and at every
  measured score, from the highest to the lowest, so the curve runs from
  (0, 0) to (1, 1); its trapezoid area is `auc`. Empty without one side.
- `best_cutoff(landslides, ordinary, *, floor=None) -> Skill | None`: the
  point of the curve with the highest TSS, the criterion of Gariano et al.
  2015 (doi:10.1016/j.geomorph.2014.10.019). On a tie the higher cutoff
  wins; the `inf` point (never on alert) is not a choice; `floor` as in
  `cutoff_at_budget`.

### Changed

- Python 3.14 is supported and tested in CI, beside 3.12 and 3.13.
- The coverage gate is 100 % (it was 90 %, with the tests already at 100 %).
- CI runs every Monday as well, and then also notebook 04, which joins
  dpc-radar and ispra-idrogeo over the network: a change in their APIs shows
  up within a week. It can be started by hand too.
- The calibration bench (`app/`) tests with `httpx2`, as Starlette now asks,
  in place of `httpx`. ruff 0.17.7.

## [0.7.1] - 2026-12-05

### Fixed

- `PowerLawThreshold` refuses non-finite numbers (#38). A NaN or infinite
  `alpha` or `beta`, `duration_hours`, `intensity_mm_h` or `scaled` factor
  raises `ValueError` instead of giving NaN or infinity. `exceedance` checks
  the duration also for a dry event, which still gives `-inf`. A finite
  `beta` keeps no sign constraint. Hours not measured stay `None` upstream,
  as before: they are never turned into zero.

## [0.7.0] - 2026-12-03

A line per rain and per region, as a ladder with its uncertainty, and the
building blocks of the family from `limen-common`.

### Added

- Lines per rain (#33). `Rain` (`"gauges"`, `"radar_sri"`, `"merging"`) and
  `PowerLawThreshold.rain`, the rain a line was fitted on (not part of
  equality). `ITALICA_T5` says `rain="gauges"`.
  `event_against_threshold(..., rain=..., allow_other_rain=False)` refuses a
  line fitted on another rain than the series', unless a `radar_gauge_factor`
  bridges a gauge line or `allow_other_rain=True`. Lines fitted on the DPC
  radar (IT-DPC-SRI, 2018-2025) at the e-ITALICA landslides and at the
  IdroGEO landslides set off by rain (1,294 events). No line on «Merging»
  rain: nine landslides; the gauge line is given, marked not calibrated.
- A ladder T1/T5/T10/T50 with the uncertainty of alpha and beta (#34):
  `fit_ladder` (bootstrap, seeded, 1,000 resamples by default), `Ladder`,
  `Rung` (`alpha_range`, `beta_range`, `intensity_range(D)`),
  `LadderReading` (the rung passed, and the lowest and highest it may have
  passed). `EventAssessment.on(ladder)`. The T5 rung is the T5 fit.
- Regional lines and the "not calibrated" flag (#35). `choose_threshold(region,
  *, rain)` gives a region's own line when it has at least `MIN_EVENTS` (100)
  landslides for that rain, else its macroregion's with `calibrated=False`
  and the reasons (with how the macroregional line sits there, from
  `trust`). On gauges, 15 regions have a line of their own; on the radar,
  Liguria and Trentino-Alto Adige. `load_fitted()`, `FittedThreshold`: every
  shipped line with its catalogue, period and landslides, from
  `fitted_thresholds.toml`, written by `benchmarks/fitted.py` and refitted by
  the tests. The radar lines take the IdroGEO landslides whose stated
  trigger is rain (`benchmarks/measures/idrogeo-triggers.csv`, made with
  `ispra_idrogeo.triggers` by `tools/idrogeo_triggers.py`).
- A seasonal dry gap (Melillo et al. 2015, 2018): `seasonal_dry_gap`, 48 hours
  from April to October and 96 otherwise. `reconstruct_events` and
  `event_against_threshold` take a function of the hour as
  `no_rain_break_hours`; the facts take `no_rain_break_hours="seasonal"`. On
  the benchmark series it keeps the Melito storm whole (44 h, not 35) and
  joins the drizzle after it to the storm.
- `Calibration.reliability()`: the calibration on the shared scale
  (`limen_common.Reliability`): "good" as fitted, "fair" as fitted with fewer
  than 100 landslides, "poor" where the line is high or low.
- `facts`: `rain=` on `threshold_facts`, `assess_facts`, `margin_facts`; the
  threshold says its `area`, `level`, `rain`, `period`, `alpha_range`,
  `beta_range`, `calibrated` and `reasons`; `threshold_facts` has the
  `ladder`, the strongest event of `assess_facts` its place on it;
  `trust_facts` has `reliability` and `regional_line`.

### Changed

- The package depends on `limen-common` (#36), the building blocks every
  Limen library shares; it is itself dependency-free.
- `rainfall_thresholds.check` is the shared checker,
  `limen_common.check.check_text` with this package's units (`decades`).
  `check_text` and `Misquote` are thin aliases, kept for one minor release.
  `Misquote` is the shared one: `said`, `fault`, `unit`, `key`, `fact` in
  place of `text`, `unit`, `fault`, `nearest`. Numbers are read in one
  language, `lang="en"` by default: `2,5` is 2.5 only with `lang="it"`.
  `check_answer` adds a `message` to each misquote. `facts_of` and
  `parse_number` are aliases of `limen_common.check.figures` and `numbers`.
- `EventAssessment.as_record` is built with `limen_common.record.Fact`: the
  same record, plus `threshold_rain` when the line says its rain. A naive
  `datetime` in the event is now refused (it was read as local time).
- `facts` use `choose_threshold`: a region with its own line gets it
  (Liguria asks 32.5 mm in 24 hours, not 30.0; Calabria 35.5, not 27.1).
  The threshold of the facts has `area` in place of `macroregion`.
- `ANSWER_RULES` speak of the rain of the series, the ladder and the line not
  calibrated.

## [0.6.0] - 2026-11-29

The library handles data only: the server goes, and what it did is public
Python, one call per tool for whoever builds an assistant or a tool server.

### Removed

- The MCP server (`rainfall_thresholds.mcp_server`, the `rainfall-thresholds-mcp`
  command, the `mcp` extra, its Docker service, `make mcp` and its docs page).
  A single server for the whole family lives elsewhere and calls these functions.

### Added

- `ANSWER_RULES: str` in `facts`, exported from the package: the rules for
  whoever words an answer from the facts (the server's instructions, with
  function names in place of tool names).
- `check_answer(text, facts, *, question="") -> dict`: `check_text` as a
  JSON-ready dict, `misquotes` and `faithful` (what the server's `check` did).
- `parse_series(series) -> list[tuple[datetime, float | None]]`: the times of
  an hourly series as `datetime` or ISO 8601 strings (`Z` taken as UTC).

### Changed

- `assess_facts` and `margin_facts` take the times of the series as
  `datetime` or as ISO 8601 strings.
- The `dev` group no longer has the MCP SDK nor pytest-asyncio.

## [0.5.1] - 2026-11-28

No change to the package: the notebook that could not run, and a note.

### Changed

- Notebook 04 has run against the live services and is saved with its
  outputs (28/11/2026, dpc-radar 0.6, ispra-idrogeo 0.15): 39 landslides
  dated to the day since July 2026, 7 of them slides or flows; 5 of the 6
  with a rain event had it above T5 on radar rain, and 5 events touch the
  edge of the 48 hours read, so they may be longer. It takes the instant of a
  landslide from ispra-idrogeo's `instant_utc`. Seven landslides are an
  anecdote, not a measure.
- The `examples` group uses ispra-idrogeo 0.15.
- `tests/fixtures/opendata-record-v2.json` is the schema published with
  egms-client 0.11.0 at
  https://agentengineering.it/egms-client/schema/opendata-record-v2.json:
  compared on 28/11/2026, same content as the copy 0.5.0 was tested against.


## [0.5.0] - 2026-11-28

How much to trust the line in each region, the rain still missing, and the
standard of the family for Docker, the MCP server and the records. Nothing
that was public changes, except the default ports and names of the containers.

### Added

- `trust`: `CALIBRATION` and `calibration_of(region)`, how the threshold sits
  on the landslides of each region. A T5 line has 5 % of the landslides of its
  macroregion below it; region by region the share goes from 1.3 % (Calabria,
  4 of 298) to 16.2 % (Valle d'Aosta, 11 of 68). `Calibration.interval()` is
  the range the real share can be in (Wilson score), `position` reads it:
  `high` in six regions, `low` in three, `as fitted` in eleven, where the
  landslides do not tell (Molise has 17). `tests/test_trust.py` counts them
  again from e-ITALICA.
- `rain_to_threshold(event, threshold, *, more_hours)`: the rain still needed
  to reach the threshold if the event goes on. Arithmetic on the line, not a
  forecast.
- `relative_total`: the rain of the last hours against a climatological
  reference of the same place, from 0 to 1, with longer windows; `None` when
  no hour was read. From Limen's engine (limen#243), with a parity test.
- `EventAssessment.as_record(where=, licence=)`: the assessment as a fact of
  `opendata-record/v2`, the plain format the libraries of the family
  exchange. The schema is copied in the tests and validated there with
  jsonschema, a test dependency only.
- `facts`: `trust_facts`, `margin_facts`, `published_facts`; MCP tools
  `trust`, `margin`, `published`. The faithfulness set has a fifth question,
  on trust (10 of 10 hand answers scored as written).
- The MCP server over HTTP: `rainfall-thresholds-mcp --transport
  streamable-http` (default port 8775), `/mcp` and `GET /health`; every option
  also from `RAINFALL_THRESHOLDS_MCP_*`. Standard input and output stays the
  default.
- `notebooks/05_trust_and_margin`: the calibration region by region, the rain
  still missing during the storm of Melito, the published thresholds, the
  record. No network; run in CI.
- `make help`, `make demo`, `make docker`, `make down`, `make mcp`.

### Changed

- Docker: the containers are named after the library
  (`rainfall-thresholds-ui`, `-mcp`, `-notebooks`), with the prefix in
  `RAINFALL_THRESHOLDS_NAME` for a second copy. The notebooks move from port
  8888 to **8881**, which no sister library uses; the calibration bench stays
  on 3001; the MCP server is a new service on 8775.
- Notebook 04 and the `examples` group use dpc-radar 0.6 and ispra-idrogeo
  0.14. The notebook reads the ISTAT code with `macroregion_of`, uses
  `event_against_threshold`, and gives a landslide dated to the day the
  instant of the family's convention: the end of its day, the next local
  midnight in Europe/Rome. It is saved without outputs: IdroGEO did not
  answer on 28/11/2026, so the new code has not run against the live
  services yet.
- `benchmarks/measures/README.md` says which rule each measure used for a
  landslide with no hour. They were made before the convention and are not
  recomputed.


## [0.4.0] - 2026-11-28

The rainfall logic of one domain that lived in Limen moves here, so that
Limen can be a thin application. Nothing that was public changes.

### Added

- `assess`: `event_against_threshold`, the event of an hourly series against
  the threshold at its duration, as an `EventAssessment` (`threshold_mm_h`,
  `threshold_mm`, `ratio`, `excess_decades`, `borders_unmeasured`,
  `at_least`: an event with hours not measured inside or at its edges is a
  lower bound); `cumulate`, the totals of the last N hours as `WindowTotal`,
  with no total when an hour is not measured; `caine_excess`, decades above
  the line, zero below. From Limen's `core/pioggia_frane.py` and
  `core/scoring/caine.py`.
- `radar_gauge_factor` on `event_against_threshold` and `caine_excess`: a
  threshold fitted on gauges, applied to radar rain, is lowered by the
  radar/gauge ratio. A plain number of the caller's; the default is 1, no
  correction. `PowerLawThreshold.scaled(factor)` is the same line with
  `alpha` multiplied.
- `antecedent`: `api_kohler_linsley`, the Antecedent Precipitation Index
  (Kohler & Linsley 1951), and `api_factor`, an API as a wetness factor
  between 0 and 1. The decay, the baseline and the sigmas are parameters
  with no default. From Limen's `core/scoring/api.py`.
- `regional`: `load_regional_catalogue`, 44 published thresholds for Italian
  regions, physiographic areas and alert zones (Vennari 2014, Peruccacci
  2017, Segoni 2015, Nocentini 2024), each with citation, URL and licence, as
  `RegionalThreshold` with `.as_intensity()`. Data to compare with: nothing
  applies them. In `regional_thresholds.toml`, read with the standard
  library. From Limen's `soglie_frane_regionali.yaml`, with Limen's area ids
  replaced by region names.
- `macroregion_of` also takes an ISTAT region code (`8`, `"08"`);
  `ISTAT_REGIONS`, code to region name.
- `threshold_for(macroregion, thresholds=ITALICA_T5, *, default="italy")`:
  the threshold of a macroregion, or the default one.
- `sources.RainSource`, a `typing.Protocol` for what gives hourly rain at
  points (`hourly(points, start, end) -> dict[datetime, list[float | None]]`,
  `None` is not measured), and `point_series`, the series of one point. The
  archives of dpc-radar have this shape; the package still imports no sister
  library.
- `tests/limen_reference.py` and `tests/test_limen_parity.py`: Limen's code
  as it was at 3b0e1ee, run next to the package's on fixed inputs.


- `benchmarks/measures/`: the measure of #8 from 2018 to 2025, made in Limen
  (limen#677) on the radar history and 4,200 dated landslides. On the same
  971 landslides the rain is above T5 at the gauge for 95.6 % and on the
  radar for 66.0 %; the radar reads 0.68 times the gauge on the triggering
  events; the threshold still separates on radar rain (AUC 0.85 and 0.73); a
  threshold fitted on radar rain does not hold, so none goes in.
  `tests/test_measures_data.py` recomputes the numbers.

- `benchmarks/measures/`: the pilot of #8 on 2026, the «Merging» against the
  radar alone at 9 IdroGEO landslides, made by `tools/pilot_2026.py` on
  Limen's archive: 7 of 9 caught with 9.4 alerts per landslide caught, 8 of
  9 with 12.25. `tests/test_measures_data.py` recomputes the numbers.

- Docs site: Examples, Benchmark and Roadmap pages; README: the docs badge,
  the article of the Open Data series, a roadmap section, where it is used.
- `docs/make_blog_figures.py` and `docs/img/blog/`: the figures of the
  article, in Italian and English, from the repository's data.

- `notebooks/04_radar_on_dated_landslides`: the join with the sister
  libraries, run once on 23/11/2026: 9 dated slides and flows since June
  2026 (IdroGEO), 48 hours of DPC radar rain at each, 7 of 8 with a rain
  event above T5. Needs the network; not run in CI. dpc-radar and
  ispra-idrogeo are in the `examples` group only, never in the package.

- `app/`: a calibration bench for public bodies, in Italian, with Bootstrap
  Italia and no CDN. It fits a threshold on e-ITALICA filtered by region,
  month and landslide type, or on the body's own landslides; compares it with
  the national one; measures its cost in false alarms on the body's rain
  gauge ("non misurato" until then); exports it as YAML. `docker compose up
  taratura`. Not a warning system, no live rain (#10).
- `docs/riuso.md`: for a public body, in Italian (#10).
- "Try it", an interactive intensity-duration plane on the docs site: a
  region, a duration and a rain total against the Italian threshold and the
  e-ITALICA landslides, in the browser, no backend. Its data are written by
  `docs/make_explainer_data.py` from the library, and a test fails when they
  are stale (#10).
- `publiccode.yml`, for the software catalogue of Developers Italia, checked
  in CI (#10).

## [0.3.0] - 2026-11-22

### Added

- `facts`: `threshold_facts`, `assess_facts`, `fit_facts`, the answers as
  JSON-ready dicts with units in the keys and the alert rule (#9).
- `check.check_text`: numbers of a text that are invented, rounded the wrong
  way or in the wrong unit (mm for mm/h) (#9).
- An MCP server, `rainfall-thresholds-mcp`, with the optional extra `mcp`:
  tools `threshold`, `assess`, `fit`, `check`; no network (#9).
- `benchmarks/faithful.py`: a faithfulness set of hand-written answers, run
  in CI with `--check` (#9).
- `llms.txt`, `llms-full.txt` and an agent skill, built with the site (#9).
- `measure`: `skill`, `skill_at_budget`, `cutoff_at_budget`, `Skill` and
  `auc`, to measure a threshold on landslides and ordinary moments: hit rate,
  alert share, discrimination, alerts per landslide caught (#7). Same
  definitions as Limen's backtests: on 2,000 random inputs the results equal
  Limen's `_soglia_a_carico` and both of its `auc` functions.
- `notebooks/`: three example notebooks, run without network and in CI
  (#14).
- `Dockerfile` and `compose.yaml`: the notebooks and the benchmark with
  Docker alone, with no fixed container or image name; `make docker-up`,
  `docker-bench`, `docker-down` (#14).

## [0.2.0] - 2026-11-22

### Added

- `benchmarks/`: known cases with the answer we expect, run in CI with
  `--check` (#5). Melito di Porto Salvo and Bagaladi on 10 October 2026 (DPC
  radar, SRT1), six e-ITALICA landslides, and two constructed cases. 0.1.0
  passes 9 of 16 checks.
- `strongest_event(events, threshold)`: the event furthest above the
  threshold. `latest_event` can pick a little drizzle after a storm and
  forget the storm (#6).
- Hours not measured: `reconstruct_events` takes `None` for an hour that was
  not measured. It adds no rain and does not count towards the dry break, so
  a gap never splits an event; `RainfallEvent.unmeasured_hours` and
  `.fully_measured` say so (#6).
- `source=` on `reconstruct_events`, carried as `RainfallEvent.source` (#6).
- A test that fails if the package imports dpc_radar, ispra_idrogeo or limen.
- README: a threshold exceeded is not an alert; what the library does not do.

With these the benchmark goes from 9 to 13 of 16.

## [0.1.0] - 2026-11-02

### Added

- `PowerLawThreshold`: the Caine intensity-duration threshold, with the
  threshold intensity, cumulated rainfall and the exceedance in decades.
- `reconstruct_events` / `latest_event`: rainfall events from an hourly
  series (dry-gap split and minimum total, after Melillo et al. 2018).
- `fit_threshold`: the frequentist fit (least squares in log-log, lowered
  by a percentile of the residuals).
- `ITALICA_T5` and `MACROREGIONS`: T5 thresholds for Italy refitted on
  e-ITALICA v4, with the catalogue as a test fixture to refit them.
- Extracted from Limen (`src/limen/core/scoring/caine.py` at 3eadcda) and
  relicensed under Apache-2.0 by its sole author; the API is new and has no
  dependency on Limen's configuration types.
