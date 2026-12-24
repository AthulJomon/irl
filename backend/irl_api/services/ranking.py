"""Map ranking: rank = time-to-start x distance x going count x trust (product plan).

Each factor is scaled to 0..1 and floored at ``rank_floor`` so a brand new event with nobody
going yet still shows up. The rank is the weighted geometric mean of the four factors, so it
stays in 0..1 and a weight of 0 removes a factor. Weights and scales live in config (Q6), not
code. The SQL below mirrors ``rank_python`` exactly; the tests check both agree.
"""

import math

from ..config import Settings


def _factors_sql(s: Settings, with_distance: bool) -> dict[str, str]:
    floor = s.rank_floor
    hours_to_start = "GREATEST(EXTRACT(EPOCH FROM (e.starts_at - :now)) / 3600.0, 0)"
    f = {
        "time": f"GREATEST(1.0 / (1.0 + {hours_to_start} / {s.rank_time_scale_hours}), {floor})",
        "going": (f"GREATEST(LEAST(LN(1 + e.going_count) / LN(1 + {s.rank_going_reference}), 1.0), {floor})"),
        "trust": f"GREATEST(LEAST(e.trust_score, 1.0), {floor})",
    }
    if with_distance:
        f["distance"] = (
            f"GREATEST(1.0 / (1.0 + (ST_Distance(v.location, CAST(ST_SetSRID(ST_MakePoint(:near_lng, :near_lat),"
            f" 4326) AS geography)) / 1000.0) / {s.rank_distance_scale_km}), {floor})"
        )
    return f


def rank_sql(s: Settings, with_distance: bool) -> str:
    factors = _factors_sql(s, with_distance)
    weights = s.rank_weights
    total = sum(weights[k] for k in factors)
    if total <= 0:
        return "0.0"
    terms = " + ".join(f"{weights[k]} * LN({expr})" for k, expr in factors.items() if weights[k])
    return f"EXP(({terms}) / {total})"


def rank_python(s: Settings, hours_to_start: float, going: int, trust: float, distance_km: float | None) -> float:
    floor = s.rank_floor
    f = {
        "time": max(1.0 / (1.0 + max(hours_to_start, 0) / s.rank_time_scale_hours), floor),
        "going": max(min(math.log1p(going) / math.log1p(s.rank_going_reference), 1.0), floor),
        "trust": max(min(trust, 1.0), floor),
    }
    if distance_km is not None:
        f["distance"] = max(1.0 / (1.0 + distance_km / s.rank_distance_scale_km), floor)
    w = s.rank_weights
    total = sum(w[k] for k in f)
    if total <= 0:
        return 0.0
    return math.exp(sum(w[k] * math.log(v) for k, v in f.items()) / total)
