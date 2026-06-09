# Make-Bottleneck

A simple `uv`-based Python application that stress-tests a MariaDB server by ramping concurrent execution of a known heavy query until the server reaches its breaking point. The runner (client) is kept deliberately lightweight.

## Language

**Heavy Query**:
The known-expensive SELECT used as the workload. It is non-sargable (wraps `tgl_bukti` in `LEFT()`), forcing a full table scan plus JOIN — the intended source of server load.
_Avoid_: test query, slow query

**Breaking Point**:
The load level at which the server's latency or error rate sharply degrades — the result we are hunting for.
_Avoid_: failure, crash, limit

**Runner**:
The client-side application (on the user's machine) that issues the Heavy Query under concurrency. Must stay lightweight and never become the bottleneck itself.
_Avoid_: client, driver, app

**Worker**:
A single thread within the Runner that owns one connection and repeatedly executes the Heavy Query.
_Avoid_: thread, connection, job

**Drain-and-Discard**:
The result-handling strategy: iterate/stream the query's rows to keep the server fully working, but count them only and never retain them in memory.
_Avoid_: fetch, process, collect

**Step**:
One stage of the ramp: a fixed number of Workers held for a set duration while metrics are collected, before the Runner increases the load.
_Avoid_: stage, round, iteration

**Baseline**:
The metrics captured at the first (lightest) Step, used as the reference for detecting degradation in later Steps.
_Avoid_: control, reference run

**Breakdown Signal**:
Either of the two conditions that trigger auto-stop: a latency spike (p95 past 3× Baseline) or a hard error (too-many-connections, connection refused, timeout, server gone away, deadlock).
_Avoid_: trigger, alert, threshold
