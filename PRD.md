# PRD — Make-Bottleneck

> Note: this project has no configured issue tracker (not a git repo, no tracker
> vocabulary provided), so this PRD lives as a local file instead of a published
> issue. Scope is deliberately kept proportional to a ~150-line single-file tool.

## Problem Statement

I run a MariaDB server and I have one query I already know is expensive (a
non-sargable JOIN that wraps `tgl_bukti` in `LEFT()`, forcing a full table scan).
I want to know *at what level of concurrent load this server reaches its Breaking
Point* — where latency runs away or the server starts refusing connections — but I
have no simple way to find that out. Generic benchmarking tools make me model a
synthetic workload; I just want to throw my real Heavy Query at a dedicated test
server, harder and harder, until it falls over, and read off the number.

## Solution

A small `uv`-based Python tool, the Runner, that executes my Heavy Query under a
ramping number of Workers (each a thread owning one connection). It runs in Steps:
each Step holds a fixed Worker count for a set duration, measures latency and
throughput, then increases the load. It auto-stops the moment it detects a
Breakdown Signal — p95 latency past 3× the Baseline, or a fatal hard error — and
reports the Step at which that happened. Results print per-Step in real time and
are saved to a timestamped CSV so I can compare runs as I tune. The Runner stays
deliberately lightweight (streams rows, counts them, discards them) so my own
machine never becomes the bottleneck instead of the server.

## User Stories

1. As an operator, I want to point the Runner at a dedicated test MariaDB via
   connection details in a `.env` file, so that I never put credentials in the
   source or shell history.
2. As an operator, I want the Runner to execute my own Heavy Query as the
   workload, so that the load reflects real expensive work and not a synthetic
   stand-in.
3. As an operator, I want each Worker to own exactly one connection and run the
   Heavy Query repeatedly, so that concurrency maps cleanly to connection count.
4. As an operator, I want the Runner to stream and discard result rows
   (Drain-and-Discard), so that the server does the full work but my client RAM
   stays flat.
5. As an operator, I want load applied in linear Steps (start, +step, up to a max
   ceiling), so that the Breaking Point is found with precision rather than
   leapfrogged.
6. As an operator, I want to set the ramp parameters (start, step, max, duration)
   in the `.env` file, so that I can retune a run without editing the script.
7. As an operator, I want the first/lightest Step treated as the Baseline, so that
   later degradation is measured against a real reference from this same server.
8. As an operator, I want the Runner to auto-stop when Step p95 latency exceeds 3×
   the Baseline, so that I catch latency runaway without watching it live.
9. As an operator, I want the Runner to auto-stop on the first fatal hard error
   (too-many-connections, connection refused, timeout, server gone away,
   deadlock), so that a server refusal is treated as the Breaking Point itself.
10. As an operator, I want each Step to report step number, Worker count, queries
    completed, QPS, and p50/p95/p99 latency, so that I can see the throughput and
    latency curves as load climbs.
11. As an operator, I want each completed Step printed in real time, so that I can
    watch the ramp and Ctrl+C if needed while still keeping the data so far.
12. As an operator, I want results written to a timestamped CSV, so that every run
    is preserved and runs can be compared side by side.
13. As an operator, I want the final line to name which Breakdown Signal stopped
    the run and at which Step, so that the Breaking Point is unambiguous.
14. As an operator, I want to run the whole tool with `uv run main.py`, so that
    setup is one command with dependencies resolved automatically.

## Implementation Decisions

- **Single module.** One `main.py` plus `pyproject.toml`, run via `uv run main.py`.
  Dependencies: PyMySQL, python-dotenv, and stdlib (`csv`, `concurrent.futures`,
  `statistics`, `time`, `os`). No package split — proportional to the tool's size.
- **Driver.** PyMySQL with the unbuffered `SSCursor`, so rows stream one at a time
  to support Drain-and-Discard without buffering a full result set client-side.
  Driver speed is irrelevant because the server is the intended bottleneck.
- **Config source.** A `.env` file loaded by `python-dotenv`, holding BOTH the
  connection details (host, port, user, password, db) AND the ramp parameters
  (start, step, max, duration in seconds). A `.env.example` documents the keys.
- **Concurrency model.** A thread pool; each Worker is a thread that opens one
  connection and loops the Heavy Query for the Step's duration. The GIL is a
  non-issue because Workers spend their time blocked on server I/O.
- **Ramp.** Linear Worker counts from `start`, incrementing by `step`, up to a
  `max` ceiling that acts as a safety net if no Breakdown Signal fires. Each Step
  is held for `duration` seconds.
- **Breakdown Signal — two conditions only.** Stop at the first of: (a) Step p95
  latency > 3× Baseline p95, or (b) any fatal hard error. The throughput-saturation
  signal was considered and deliberately dropped, because p95 latency spikes before
  QPS plateaus in practice — keeping it would have been a redundant third signal.
- **Hard error classification.** Only server-overwhelmed errors count: MariaDB
  error codes for too-many-connections (1040/1203), connection refused, timeout,
  server gone away (2006/2013), and deadlock (1213). Ordinary SQL errors do not
  count — the Heavy Query is fixed and valid, so any such error is a bug, not load.
- **Metrics schema (per Step / CSV columns).** `step`, `workers`, `queries`,
  `qps`, `p50_ms`, `p95_ms`, `p99_ms`, `errors`, `stopped_by`. `stopped_by` is
  empty except on the final Step, where it is `latency` or `error`.
- **Output.** Real-time: one header line, one aligned line per completed Step, one
  closing line naming the Breakdown Signal. Persistent: a timestamped CSV
  (`results_YYYYMMDD_HHMMSS.csv`) written alongside, so old runs are never
  overwritten.

## Testing Decisions

- **What a good test is here.** It checks external behavior of a pure function
  against known inputs — never DB internals, thread scheduling, or print
  formatting. The DB-touching parts (Worker pool, `SSCursor` streaming, CSV
  writing) are NOT unit-tested: they require a live server, and mocking the driver
  would test the mock, not the tool. This is stated plainly rather than faked with
  hollow coverage.
- **Seams to test — four pure functions, no DB required:**
  - `ramp_steps(start, step, max)` → the linear Worker sequence (e.g.
    `ramp_steps(2, 2, 8) == [2, 4, 6, 8]`), including the ceiling boundary.
  - `percentiles(latencies)` → `(p50, p95, p99)` from a list of millisecond
    values, including the single-element and known-distribution cases.
  - `is_breakdown(step_p95, baseline_p95, error)` → `"latency"`, `"error"`, or
    `None`, covering: under threshold, exactly at/over 3×, and an error present.
  - `is_fatal(exc)` → `True` for the listed fatal codes, `False` for an ordinary
    SQL error.
- **Prior art.** None — this is a greenfield tool with no existing tests. The four
  functions above are written to be import-and-call testable so that a small
  `test_main.py` (stdlib `unittest` or a single `pytest` file) can cover them
  without standing up MariaDB.

## Out of Scope

- Any kind of query optimization or "fixing" the Heavy Query — its non-sargability
  is the point.
- Running against production. The tool targets a dedicated test environment only.
- Write/transactional workloads, mixed workloads, or multiple queries — one
  read-only Heavy Query is the entire workload.
- Charts, dashboards, web UI, or live graphs — CSV + terminal lines only.
- Retry/backoff frameworks, connection pooling libraries, logging frameworks, or a
  CLI flag parser — configuration is `.env`, and the first fatal error is a result,
  not something to recover from.
- Distributed/multi-machine load generation — a single Runner on one machine.
- Throughput-saturation detection — explicitly dropped (see Implementation).

## Further Notes

- The no-slop constraint is load-bearing: prefer a few plain lines over a clever
  helper, no premature abstractions, no defensive `try/except` for impossible
  cases. If the implementation drifts past ~150 lines, that is a signal to prune,
  not to split into a package.
- See `CONTEXT.md` for the canonical glossary (Heavy Query, Breaking Point, Runner,
  Worker, Drain-and-Discard, Step, Baseline, Breakdown Signal).
