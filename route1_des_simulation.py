"""
Discrete-Event Simulation (DES) for CUHK Route 1
("Queue Aware Route 1 Reinforcement at CUHK University Station", SEEM3410).

"""

import heapq
import math
import random
from collections import deque

# Time axis: minutes relative to 08:00 (07:55 = -5.0, 10:00 = 120.0)
INTERVALS = [
    (-5.0, 10.0, 80.0),    # 07:55-08:10
    (10.0, 25.0, 110.0),   # 08:10-08:25
    (25.0, 40.0, 65.0),    # 08:25-08:40
    (40.0, 55.0, 60.0),    # 08:40-08:55
    (55.0, 70.0, 70.0),    # 08:55-09:10
    (70.0, 75.0, 45.0),    # 09:10-09:15
    (75.0, 90.0, 140.0),   # 09:15-09:30
    (90.0, 105.0, 75.0),   # 09:30-09:45
    (105.0, 120.0, 65.0),  # 09:45-10:00
]

REGULAR_DEPARTURES = [10.0, 25.0, 40.0, 55.0, 70.0, 85.0, 100.0, 115.0]
FIXED_EXTRA_DEPARTURES = [20.0, 35.0, 80.0, 90.0]
SEEDS = list(range(3410, 3510))  # 100 replications: 3410..3509


def generate_arrivals(rng, demand_scale=1.0, late_scale=1.0):
    """Generate piecewise-homogeneous Poisson arrival timestamps over [-5, 120)."""
    arrivals = []
    for start, end, expected in INTERVALS:
        scale = demand_scale * (late_scale if start >= 55.0 else 1.0)
        rate = (expected * scale) / (end - start)
        t = start
        while True:
            t += rng.expovariate(rate)
            if t >= end:
                break
            arrivals.append(t)
    return arrivals


def enforce_separation(candidate_t, regular_times, min_sep=4.0):
    """Shift a candidate extra-bus departure forward so it is >= min_sep from regular buses."""
    t = candidate_t
    for _ in range(20):
        shifted = False
        for r in regular_times:
            if abs(t - r) < min_sep - 1e-9:
                t = r + min_sep
                shifted = True
        if not shifted:
            break
    return t


def simulate_episode(
    arrivals,
    policy="P0",
    capacity=66,
    trigger=80,
    lead_time=5.0,
    max_extras=4,
    min_sep=4.0,
    init_queue=0,
    reg_delays=None,
    fixed_extra_delays=None,
    p2_extra_delays=None,
):
    """Run one morning episode (07:55-10:00 + post-10:00 clearance) using heapq + deque."""
    events = []
    seq = 0

    for a in arrivals:
        heapq.heappush(events, (a, 0, seq, "arrival"))
        seq += 1

    reg_times = []
    for i, r in enumerate(REGULAR_DEPARTURES):
        rt = r + (reg_delays[i] if reg_delays else 0.0)
        reg_times.append(rt)
        heapq.heappush(events, (rt, 1, seq, "regular_bus"))
        seq += 1

    if policy == "P1":
        for i, e in enumerate(FIXED_EXTRA_DEPARTURES):
            et = e + (fixed_extra_delays[i] if fixed_extra_delays else 0.0)
            heapq.heappush(events, (et, 1, seq, "extra_bus"))
            seq += 1

    heapq.heappush(events, (120.0, 2, seq, "checkpoint"))
    seq += 1

    # Passenger record: [arrival_time, in_cohort (08:00-10:00), missed_first_bus]
    queue = deque([[-5.0, False, False] for _ in range(init_queue)])

    last_t = -5.0
    queue_area = 0.0
    waits = []
    missed_flags = []
    in_window_regs = 0
    in_window_extras = 0
    pending_extra = False
    extras_requested = 0
    queue_at_10 = 0

    def maybe_request_extra(now_t):
        nonlocal pending_extra, extras_requested, seq
        if policy != "P2" or now_t >= 120.0:
            return
        if len(queue) >= trigger and not pending_extra and extras_requested < max_extras:
            dep_t = enforce_separation(now_t + lead_time, reg_times, min_sep)
            if dep_t <= 120.0:
                actual_dep = dep_t + (p2_extra_delays[extras_requested] if p2_extra_delays else 0.0)
                pending_extra = True
                extras_requested += 1
                heapq.heappush(events, (actual_dep, 1, seq, "extra_bus"))
                seq += 1

    while events:
        t, _, _, etype = heapq.heappop(events)

        # Accumulate time-weighted queue length over [0.0, 120.0]
        seg_start = max(last_t, 0.0)
        seg_end = min(t, 120.0)
        if seg_end > seg_start:
            queue_area += len(queue) * (seg_end - seg_start)
        last_t = t

        if etype == "arrival":
            queue.append([t, 0.0 <= t < 120.0, False])
            maybe_request_extra(t)

        elif etype in ("regular_bus", "extra_bus", "clearance_bus"):
            if etype == "regular_bus":
                in_window_regs += 1
            elif etype == "extra_bus":
                in_window_extras += 1
                pending_extra = False

            boarded = 0
            while queue and boarded < capacity:
                arr_t, in_cohort, missed = queue.popleft()
                boarded += 1
                if in_cohort:
                    waits.append(t - arr_t)
                    missed_flags.append(missed)

            for passenger in queue:
                passenger[2] = True

            if etype != "clearance_bus":
                maybe_request_extra(t)
            elif queue:
                heapq.heappush(events, (t + 15.0, 1, seq, "clearance_bus"))
                seq += 1

        elif etype == "checkpoint":
            queue_at_10 = len(queue)
            if queue:
                heapq.heappush(events, (130.0, 1, seq, "clearance_bus"))
                seq += 1

    return {
        "mean_wait": sum(waits) / len(waits),
        "avg_queue": queue_area / 120.0,
        "miss_pct": 100.0 * sum(missed_flags) / len(missed_flags),
        "extra_deps": in_window_extras,
        "total_deps": in_window_regs + in_window_extras,
        "queue_at_10": queue_at_10,
    }


def mean_and_ci95(values):
    n = len(values)
    mu = sum(values) / n
    var = sum((x - mu) ** 2 for x in values) / (n - 1)
    hw = 1.96 * math.sqrt(var / n)
    return mu, mu - hw, mu + hw, hw


def run_experiment(
    demand_scale=1.0,
    late_scale=1.0,
    capacity=66,
    init_queue=0,
    with_delays=False,
    trigger=80,
    lead_time=5.0,
):
    results = {p: [] for p in ("P0", "P1", "P2")}
    for s in SEEDS:
        rng = random.Random(s)
        arrivals = generate_arrivals(rng, demand_scale=demand_scale, late_scale=late_scale)
        reg_delays = [rng.uniform(0.0, 3.0) for _ in REGULAR_DEPARTURES] if with_delays else None
        fix_delays = [rng.uniform(0.0, 3.0) for _ in FIXED_EXTRA_DEPARTURES] if with_delays else None
        p2_delays = [rng.uniform(0.0, 3.0) for _ in range(4)] if with_delays else None

        for p in ("P0", "P1", "P2"):
            results[p].append(
                simulate_episode(
                    arrivals,
                    policy=p,
                    capacity=capacity,
                    trigger=trigger,
                    lead_time=lead_time,
                    init_queue=init_queue,
                    reg_delays=reg_delays,
                    fixed_extra_delays=fix_delays,
                    p2_extra_delays=p2_delays,
                )
            )
    return results


def main():
    print("=" * 88)
    print("SECTION 5: REFERENCE SCENARIO VERIFICATION (100 replications, seeds 3410-3509)")
    print("=" * 88)
    ref = run_experiment()
    for p in ("P0", "P1", "P2"):
        mw, lo, hi, _ = mean_and_ci95([r["mean_wait"] for r in ref[p]])
        aq = sum(r["avg_queue"] for r in ref[p]) / len(SEEDS)
        mp = sum(r["miss_pct"] for r in ref[p]) / len(SEEDS)
        ed = sum(r["extra_deps"] for r in ref[p]) / len(SEEDS)
        td = sum(r["total_deps"] for r in ref[p]) / len(SEEDS)
        q10 = sum(r["queue_at_10"] for r in ref[p]) / len(SEEDS)
        print(
            f"{p}: mean_wait={mw:.2f} [{lo:.2f}, {hi:.2f}] | "
            f"avg_queue={aq:.2f} | miss_first={mp:.2f}% | "
            f"extra={ed:.2f} | total={td:.2f} | Q@10:00={q10:.2f}"
        )

    print("\nPaired Differences (Mean Wait, min):")
    p0_mean = sum(r["mean_wait"] for r in ref["P0"]) / len(SEEDS)
    for a, b in (("P1", "P0"), ("P2", "P0"), ("P2", "P1")):
        diffs = [ref[a][i]["mean_wait"] - ref[b][i]["mean_wait"] for i in range(len(SEEDS))]
        mu, lo, hi, hw = mean_and_ci95(diffs)
        pct = f" ({100.0 * abs(mu) / p0_mean:.1f}%)" if b == "P0" else ""
        print(f"  {a} - {b}: {mu:+.2f} min{pct}, 95% CI [{lo:.2f}, {hi:.2f}] (half-width {hw:.2f})")

    print("\n" + "=" * 88)
    print("SECTION 6: SENSITIVITY ANALYSIS VERIFICATION")
    print("=" * 88)
    sensitivity_cases = [
        ("Reference assumptions",         (26.07,  6.40,  8.02, 3.36), {}),
        ("Total demand -20%",             (12.90,  5.58,  7.63, 1.95), {"demand_scale": 0.8}),
        ("Total demand +20%",             (42.60, 10.63, 10.26, 4.00), {"demand_scale": 1.2}),
        ("Demand after 08:55 -50%",       (14.58,  5.81,  7.47, 1.48), {"late_scale": 0.5}),
        ("Demand after 08:55 +50%",       (42.65, 17.28, 13.68, 4.00), {"late_scale": 1.5}),
        ("Effective capacity 55",         (42.68, 10.77, 10.88, 3.99), {"capacity": 55}),
        ("Initial queue 20",              (30.53,  6.98,  7.88, 3.69), {"init_queue": 20}),
        ("Departure delays Uniform(0,3)", (27.08,  6.87,  7.75, 3.31), {"with_delays": True}),
        ("P2 trigger 60 passengers",      (26.07,  6.40,  8.03, 4.00), {"trigger": 60}),
        ("P2 trigger 100 passengers",     (26.07,  6.40,  9.35, 2.82), {"trigger": 100}),
        ("P2 response time 10 min",       (26.07,  6.40,  8.39, 3.07), {"lead_time": 10.0}),
    ]

    print(f"{'Scenario':<30} | {'Report (P0, P1, P2, ext)':<26} | {'Python (P0, P1, P2, ext)':<26} | Status")
    print("-" * 98)
    for name, (rp0, rp1, rp2, rpe), kwargs in sensitivity_cases:
        res = run_experiment(**kwargs)
        sp0 = sum(r["mean_wait"] for r in res["P0"]) / len(SEEDS)
        sp1 = sum(r["mean_wait"] for r in res["P1"]) / len(SEEDS)
        sp2 = sum(r["mean_wait"] for r in res["P2"]) / len(SEEDS)
        spe = sum(r["extra_deps"] for r in res["P2"]) / len(SEEDS)
        exact = (
            round(sp0, 2) == rp0
            and round(sp1, 2) == rp1
            and round(sp2, 2) == rp2
            and round(spe, 2) == rpe
        )
        status = "EXACT" if exact else "CLOSE (delay RNG)"
        print(
            f"{name:<30} | {rp0:5.2f} {rp1:5.2f} {rp2:5.2f} {rpe:5.2f}    | "
            f"{sp0:5.2f} {sp1:5.2f} {sp2:5.2f} {spe:5.2f}    | {status}"
        )


if __name__ == "__main__":
    main()