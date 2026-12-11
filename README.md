# Seatweave

Run from this directory with Python 3.11 and the standard library.

```sh
export PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1
python3 -m unittest -q
python3 -m seatweave --db :memory: demo
python3 -m seatweave bench --trials 12 --repeat 256
python3 -m seatweave fuzz --seed 317 --cases 60
```

Worker fragments carry real-valued routing mass. Seatweave merges a capture by logical contribution id, sums each `queue x expert` cell of the whole ticket in exact rational arithmetic, and only then rounds each cell to its floor or ceiling under the rack's row quotas and expert capacities. The result is a rack-specific integer routing card; installed expert seats and inference requests are recorded in SQLite. `nearest` (minimum total absolute error) is the default publish target and `warm` (maximum reused hot seats, then minimum error) remains an explicit `--mode`. `demo` uses ordinary integral input on an existing compatible layout and returns installation and request receipts.

## End-to-end verification

```sh
bash scripts/verify_workflow.sh
```

The script builds two independent, uninstalled copies of this standard-library-only package in separate working directories and drives the real CLI and HTTP desk through `capture`, `project`, `publish`, `install`, `route` and `export`. It asserts that `samples/whole.json`, `samples/split.json` and `samples/repacked.json` reduce to the same source digest and identical `nearest`/`warm` cards, that an infeasible ticket is never signed, that a full warm-rack swap settles without a temporary spare seat, and that replays after reopening the journal return the original receipts.

## Inspect a worker capture

```sh
python3 -m seatweave --db lab.sqlite boot samples/rack.json
python3 -m seatweave --db lab.sqlite capture samples/whole.json
python3 -m seatweave --db lab.sqlite evidence seam
python3 -m seatweave --db lab.sqlite project seam bench
python3 -m seatweave --db lab.sqlite room seam
python3 -m seatweave --db lab.sqlite board bench
python3 -m seatweave --db lab.sqlite route bench copper request-1
python3 -m seatweave --db lab.sqlite receipt bench request-1
```

`project` is read-only. `publish` requires a usable plan and returns its card identity. `install RACK CARD` puts a published card into use. `export` returns committed routes, and `audit` checks their positions against the historic installed card.

See [operator contracts](docs/SPEC.md) and [data flow](docs/DESIGN.md). Use `python3 -m seatweave --help` for all commands.

```sh
python3 -m seatweave --db lab.sqlite serve --port 22290
curl http://127.0.0.1:22290/healthz
curl http://127.0.0.1:22290/routes
```

## Optional Docker

```sh
docker compose up --build
```

The `seat-state` volume holds the SQLite journal. Offline builds require a local Python 3.11 slim image.
