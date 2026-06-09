import csv, os, statistics, time
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import dotenv, pymysql
from pymysql.cursors import SSCursor

FATAL_CODES = {1040, 1203, 2006, 2013, 1213}
FATAL_MSGS = ("connection refused", "timeout", "can't connect", "timed out")


def ramp_steps(start, step, max_workers):
    steps = []
    w = start
    while w <= max_workers:
        steps.append(w)
        w += step
    return steps or [start]


def percentiles(latencies):
    if not latencies:
        return (0.0, 0.0, 0.0)
    s = sorted(latencies)
    return (statistics.median(latencies), s[int(len(s) * 0.95)], s[int(len(s) * 0.99)])


def is_breakdown(step_p95, baseline_p95, error):
    if error:
        return "error"
    if step_p95 >= 3 * baseline_p95:
        return "latency"
    return None


def is_fatal(exc):
    if isinstance(exc, pymysql.err.OperationalError):
        code = exc.args[0]
        if code in FATAL_CODES:
            return True
        msg = str(exc).lower()
        if any(fm in msg for fm in FATAL_MSGS):
            return True
    return False


def _worker(conn_params, query, results, stop):
    conn = pymysql.connect(**conn_params, cursorclass=SSCursor)
    try:
        while not stop.is_set():
            start = time.perf_counter()
            try:
                with conn.cursor() as cur:
                    cur.execute(query)
                    n = 0
                    while cur.fetchone():
                        n += 1
                elapsed = (time.perf_counter() - start) * 1000
                results.append((elapsed, n, None))
            except Exception as e:
                elapsed = (time.perf_counter() - start) * 1000
                results.append((elapsed, 0, e))
                if is_fatal(e):
                    stop.set()
    finally:
        conn.close()


def main():
    dotenv.load_dotenv()
    conn_params = {
        "host": os.getenv("DB_HOST", "127.0.0.1"),
        "port": int(os.getenv("DB_PORT", "3306")),
        "user": os.getenv("DB_USER"),
        "password": os.getenv("DB_PASSWORD"),
        "database": os.getenv("DB_NAME"),
    }
    query = os.getenv("HEAVY_QUERY")
    if not all([conn_params["user"], conn_params["password"], conn_params["database"], query]):
        raise SystemExit("Missing DB_USER, DB_PASSWORD, DB_NAME, or HEAVY_QUERY in .env")
    start_w = int(os.getenv("RAMP_START", "2"))
    step_w = int(os.getenv("RAMP_STEP", "2"))
    max_w = int(os.getenv("RAMP_MAX", "20"))
    duration = int(os.getenv("STEP_DURATION", "30"))
    extreme = os.getenv("EXTREME", "").lower() in ("1", "true", "yes")
    steps = ramp_steps(start_w, step_w, max_w)
    header = ["step", "workers", "queries", "qps", "p50_ms", "p95_ms", "p99_ms", "errors", "stopped_by"]
    print("  ".join(header))
    rows = []
    baseline_p95 = None
    stopped_by = None
    latency_skipped = None
    for i, n_workers in enumerate(steps):
        stop = Event()
        results = []
        with ThreadPoolExecutor(max_workers=n_workers) as pool:
            for _ in range(n_workers):
                pool.submit(_worker, conn_params, query, results, stop)
            time.sleep(duration)
            stop.set()
        latencies = [r[0] for r in results if r[2] is None]
        errors = [r for r in results if r[2] is not None]
        p50, p95, p99 = percentiles(latencies)
        q_total = sum(r[1] for r in results)
        qps = round(q_total / duration, 1)
        if i == 0:
            baseline_p95 = p95
        sb = is_breakdown(p95, baseline_p95, len(errors) > 0)
        row = [i + 1, n_workers, q_total, qps, round(p50, 1), round(p95, 1), round(p99, 1), len(errors), sb or ""]
        rows.append(row)
        print("  ".join(str(v) for v in row))
        if sb == "error" or (sb == "latency" and not extreme):
            stopped_by = sb
            break
        if sb == "latency":
            latency_skipped = i + 1
    ts = time.strftime("%Y%m%d_%H%M%S")
    with open(f"results_{ts}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    if stopped_by:
        print(f"Stopped by {stopped_by} signal at Step {rows[-1][0]}")
    elif latency_skipped:
        print(f"All steps completed — latency signal at Step {latency_skipped} (extreme mode)")
    else:
        print("All steps completed — no breakdown detected")


if __name__ == "__main__":
    main()
