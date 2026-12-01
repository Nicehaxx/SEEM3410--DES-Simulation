# CUHK Route 1 Discrete-Event Simulation (SEEM3410)

This repository contains the reconstructed Python discrete-event simulation (`route1_des_simulation.py`) for **Queue Aware Route 1 Reinforcement at CUHK University Station Using Discrete Event Simulation** (SEEM3410). It reproduces the Section 5 reference comparison across policies `P0`, `P1`, and `P2`, paired 95% confidence intervals, and all 11 Section 6 sensitivity scenarios.

## Software Requirements

* **Python:** 3.8 or newer (tested on Python 3.10+)
* **Dependencies:** Python standard library only (`heapq`, `math`, `random`, `collections.deque`) — no `pip install` or external packages required.

## Run Instructions

1. Place `route1_des_simulation.py` in your working directory.
2. Run the simulation from a terminal:

```bash
python3 route1_des_simulation.py
```

The script completes in roughly 1–2 seconds and prints:
* **Section 5 Reference Scenario:** Mean waiting time with approximate 95% CI, time-average queue length, percentage missing the first bus, mean additional and total departures, queue length at 10:00, and paired difference 95% CIs (`P1 - P0`, `P2 - P0`, `P2 - P1`).
* **Section 6 Sensitivity Analysis:** Side-by-side table comparing the report figures against the live Python output across all 11 scenarios.

## Seeds and Random Number Generation

* **Replications:** 100 independent morning episodes per scenario.
* **Seeds:** Consecutive integer seeds `3410` through `3509` (`range(3410, 3510)`).
* **PRNG:** Python's Mersenne Twister (`random.Random(seed)`), drawing exponential interarrival times via `rng.expovariate(rate)`.
* **Variance Reduction:** Common Random Numbers (CRN) — each replication `seed` generates one shared arrival stream evaluated identically across `P0`, `P1`, and `P2`.
* **Departure Delays Note:** In the `Departure delays Uniform(0,3)` sensitivity scenario, `Uniform(0, 3)` minute delays are drawn per bus using the replication RNG (`rng.uniform(0.0, 3.0)`) and shared across policies. Because the report does not specify a separate sub-seed offset for the delay stream, that row matches within Monte Carlo sampling error (`0.01–0.04` min), while all 10 deterministic-schedule rows match to two decimal places.

## Model Configuration

### Core Simulation Parameters

| Parameter | Value |
| :--- | :--- |
| Lead-in period (unmeasured waits) | 07:55–08:00 (`t = -5.0` to `0.0` min) |
| Measurement window | 08:00–10:00 (`t = 0.0` to `120.0` min; 120 min) |
| Post-window clearance buses | 10:10, 10:25, ... (every 15 min until queue empties) |
| Bus capacity | 66 passengers (44 seated, 22 standing) |
| Queue discipline | Single FCFS queue (`collections.deque`), batch boarding |
| Regular Route 1 departures | 08:10, 08:25, 08:40, 08:55, 09:10, 09:25, 09:40, 09:55 |

### Piecewise-Homogeneous Poisson Arrival Profile

| Interval | Duration (min) | Expected Arrivals | Rate (passengers/min) |
| :--- | :--- | :--- | :--- |
| 07:55–08:10 | 15 | 80 | 80 / 15 (5.33) |
| 08:10–08:25 | 15 | 110 | 110 / 15 (7.33) |
| 08:25–08:40 | 15 | 65 | 65 / 15 (4.33) |
| 08:40–08:55 | 15 | 60 | 60 / 15 (4.00) |
| 08:55–09:10 | 15 | 70 | 70 / 15 (4.67) |
| 09:10–09:15 | 5 | 45 | 45 / 5 (9.00) |
| 09:15–09:30 | 15 | 140 | 140 / 15 (9.33) |
| 09:30–09:45 | 15 | 75 | 75 / 15 (5.00) |
| 09:45–10:00 | 15 | 65 | 65 / 15 (4.33) |

Total expected arrivals: **710** over 07:55–10:00 (~**683.3** in the measured 08:00–10:00 cohort).

### Policy Rules

* **`P0` (Regular timetable):** 8 regular departures only, no extra buses.
* **`P1` (Fixed peak extras):** 8 regular departures plus 4 fixed extras at **08:20, 08:35, 09:20, and 09:30** (12 total departures).
* **`P2` (Queue-triggered):** Requests an extra bus whenever queue length reaches **80** (checked after arrivals and after bus departures), subject to:
  * **5-minute** dispatch lead time
  * At most **1** pending extra-bus request at a time (not canceled if a regular bus clears the queue)
  * At most **4** extra buses during the study period (`<= 10:00`)
  * Minimum **4-minute** separation from regular departures (shifted forward if needed)

### Sensitivity Scenarios (Section 6)

Each scenario modifies one parameter from the reference configuration while reusing seeds `3410–3509`:

| Scenario | Parameter Override |
| :--- | :--- |
| Total demand -20% / +20% | `demand_scale = 0.8` / `1.2` |
| Demand after 08:55 -50% / +50% | `late_scale = 0.5` / `1.5` (applies to intervals starting at or after 08:55) |
| Effective capacity 55 | `capacity = 55` |
| Initial queue 20 | `init_queue = 20` (pre-08:00 arrivals, excluded from wait cohort) |
| Departure delays Uniform(0,3) | `with_delays = True` (`Uniform(0, 3)` min added to in-window buses) |
| P2 trigger 60 / 100 passengers | `trigger = 60` / `100` |
| P2 response time 10 min | `lead_time = 10.0` |

## Expected Reference Output (Section 5)

| Metric | P0 | P1 | P2 |
| :--- | :--- | :--- | :--- |
| Mean wait (min) | 26.07 | 6.40 | 8.02 |
| Approx. 95% CI (min) | [25.41, 26.72] | [6.30, 6.49] | [7.89, 8.15] |
| Time-average queue (passengers) | 114.77 | 36.43 | 46.04 |
| Miss first bus (%) | 78.26 | 14.14 | 28.42 |
| Mean additional departures | 0.00 | 4.00 | 3.36 |
| Mean total departures | 8.00 | 12.00 | 11.36 |
| Queue at 10:00 (passengers) | 181.49 | 26.68 | 21.62 |
