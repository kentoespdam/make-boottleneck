# Make-Bottleneck

Stress-test a MariaDB server by ramping concurrent execution of your "Heavy Query" until it reaches its Breaking Point.

## How it works

1. You point the Runner at a dedicated test MariaDB via `.env`.
2. Each Worker opens one connection and runs your Heavy Query in a loop (drain-and-discard — rows are streamed and counted, not buffered).
3. Load is applied in linear Steps, e.g. 2 → 4 → 6 → … → 20 Workers.
4. The first Step is the Baseline. Each subsequent Step is held for `STEP_DURATION` seconds.
5. The Runner auto-stops on the first **Breakdown Signal** (p95 latency ≥ 3× Baseline, or a fatal hard error) and reports which Step broke.
6. Results are printed per-Step in real time and saved to a timestamped CSV (`results_YYYYMMDD_HHMMSS.csv`).

## Quick start

```bash
cp .env.example .env      # fill in your connection + query
make setup                # uv sync — install dependencies
make run                  # start the load test
```

No `make`? Use `uv sync && uv run main.py`.

## Config reference (`.env`)

| Key | Default | Description |
|-----|---------|-------------|
| `DB_HOST` | `127.0.0.1` | MariaDB host |
| `DB_PORT` | `3306` | MariaDB port |
| `DB_USER` | — | Database user |
| `DB_PASSWORD` | — | Database password |
| `DB_NAME` | — | Database name |
| `HEAVY_QUERY` | — | Your non-sargable SELECT (do NOT optimize) |
| `RAMP_START` | `2` | First Step: Worker count |
| `RAMP_STEP` | `2` | Workers added per Step |
| `RAMP_MAX` | `20` | Ceiling (safety net) |
| `STEP_DURATION` | `30` | Seconds each Step runs |

## Output columns (terminal + CSV)

| Column | Meaning |
|--------|---------|
| `step` | Step number (1-indexed) |
| `workers` | Concurrent Workers this Step |
| `queries` | Total queries completed in this Step |
| `qps` | Queries per second |
| `p50_ms` | Median latency (ms) |
| `p95_ms` | 95th percentile latency (ms) |
| `p99_ms` | 99th percentile latency (ms) |
| `errors` | Non-fatal errors this Step |
| `stopped_by` | `latency`, `error`, or blank |

The final line names the Breakdown Signal and the Step where it fired.

## Testing

```bash
make test
```

18 unit tests covering the four pure functions (`ramp_steps`, `percentiles`, `is_breakdown`, `is_fatal`) — no live DB required.

## Out of scope

- Query optimization — the Heavy Query's non-sargability is the point.
- Production use — designed for a dedicated test MariaDB only.
- Charts, dashboards, or web UI — terminal + CSV is the interface.
- Connection pooling, retry frameworks, or CLI flag parsers — `.env` is the sole config surface.
