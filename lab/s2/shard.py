"""Section 2 · stage 5b · how parcels are split across worker processes.  YOU EDIT THIS FILE.

Each worker process receives the FULL list of parcel ids and keeps only the ones where
shard_of(shard_key(parcel), n) == its rank. Run `python run.py s2 shard` and read the report:
every parcel must be processed exactly once, and no worker should carry most of the load.
There are two separate problems in the code below.
"""
from __future__ import annotations

import hashlib


def shard_key(parcel_id: str) -> str:
    # parcel ids look like "HCM-0042-0000137": depot - route - sequence
    # whole id, not the depot: HCM alone is ~45% of parcels, so keying by depot overloads one worker
    return parcel_id


def shard_of(key: str, n: int) -> int:
    # built-in hash() is salted per process (PYTHONHASHSEED), so spawn workers disagree; sha1 is stable
    return int.from_bytes(hashlib.sha1(key.encode()).digest()[:8], "big") % n
