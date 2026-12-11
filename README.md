# Seatweave

Run from this directory with Python 3.11 and the standard library.

```sh
export PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1
python3 -m unittest -q
python3 -m seatweave --db :memory: demo
python3 -m seatweave bench --trials 12 --repeat 256
python3 -m seatweave fuzz --seed 317 --cases 60
```

Worker fragments carry real-valued routing mass. Seatweave turns a capture into a rack-specific routing card and records installed expert seats and inference requests in SQLite. `demo` uses ordinary integral input on an existing compatible layout and returns installation and request receipts.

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
