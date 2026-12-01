"""Section 2 · autoscaling policies.  YOU EDIT THIS FILE (policy_queue).

A policy is called every DECIDE_EVERY seconds with an observation and a dict it may use
as memory. It returns the number of workers it wants (the controller clamps to [MIN, MAX]).

    Obs fields:
      t            seconds since start
      waiting      tasks in the queue, not started
      running      tasks being served right now
      ready        workers that finished cold start and take work
      starting     workers still in cold start (they cost money, serve nothing)
      cpu          mean CPU utilisation of ready workers, 0..1
      cold_s       cold start of one worker, seconds (from your Section 1 result)
      capacity     tasks/s one ready worker can serve
"""
from __future__ import annotations

import math
from dataclasses import dataclass

MIN_WORKERS, MAX_WORKERS = 1, 16
DECIDE_EVERY = 5


@dataclass
class Obs:
    t: float
    waiting: int
    running: int
    ready: int
    starting: int
    cpu: float
    cold_s: float
    capacity: float


def policy_cpu(obs: Obs, mem: dict) -> int:
    """Baseline, shaped like the Kubernetes HPA: desired = ceil(current * metric / target),
    tolerance 10 %, scale-down only after the recommendation has stayed lower for 30 s."""
    target, tol, window = 0.60, 0.10, 30
    current = obs.ready + obs.starting
    ratio = obs.cpu / target
    desired = current if abs(ratio - 1) <= tol else math.ceil(current * ratio)
    hist = mem.setdefault("recs", [])
    hist.append((obs.t, desired))
    mem["recs"] = hist = [(t, d) for t, d in hist if obs.t - t <= window]
    if desired < current:
        desired = max(d for _, d in hist)
    return desired


def policy_queue(obs: Obs, mem: dict) -> int:
    """TODO (section 2, stage 6): scale on the work that is waiting, not on CPU.

    Things a good answer thinks about (no formula given on purpose):
      * how much work one worker clears per decision interval
      * workers that are still starting will help soon, but not now
      * a burst that lasts less than one cold start
      * scaling down too eagerly, then paying the cold start again
    """
    drain_s = 2                                   # clear today's backlog within the 2 s SLO
    prev = mem.get("waiting", 0)
    mem["waiting"] = obs.waiting
    # demand = what was served last second + how fast the queue grew since the last decision
    rate = obs.running + max(0, obs.waiting - prev) / DECIDE_EVERY
    need = math.ceil((rate + obs.waiting / drain_s) / obs.capacity)
    # returned value is a TOTAL (ready + starting), so workers still starting are counted once, not re-added.
    # Scale down only to the highest need seen over the last cold_s: dropping a worker we need again
    # within one cold start would cost the cold start twice.
    hist = [(t, n) for t, n in mem.get("hist", []) if obs.t - t <= obs.cold_s] + [(obs.t, need)]
    mem["hist"] = hist
    return max(n for _, n in hist)


POLICIES = {"cpu": policy_cpu, "queue": policy_queue}
