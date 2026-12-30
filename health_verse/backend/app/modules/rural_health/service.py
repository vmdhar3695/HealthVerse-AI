"""Rural Healthcare Access: geospatial ranking and rule-based government scheme matching."""

from __future__ import annotations

from backend.app.core.database import db
from backend.app.repositories.mongo_repo import clean


def score_and_rank_facilities(facilities: list[dict], requested_category: str = "hospital") -> list[dict]:
    if not facilities:
        return []
    max_dist = max((f.get("distance_m") or 0.0) for f in facilities) or 1.0
    scored = []
    for f in facilities:
        props = f.get("properties") or {}
        dist_m = float(f.get("distance_m") or 0.0)
        d_score = max(0.0, 1.0 - (dist_m / max_dist)) if max_dist > 0 else 1.0
        cat = props.get("cleaned_category", "")
        c_score = 1.0 if (requested_category == "all" or cat == requested_category) else 0.5
        has_name = bool(props.get("name"))
        has_emergency = bool(props.get("emergency") == "yes")
        v_score = (0.7 if has_name else 0.2) + (0.3 if has_emergency else 0.0)
        composite = 0.5 * d_score + 0.3 * c_score + 0.2 * v_score
        scored.append(
            {
                **f,
                "ranking_score": round(composite, 4),
                "estimated_road_km": round((dist_m / 1000.0) * 1.28, 2),
                "distance_km": round(dist_m / 1000.0, 2),
            }
        )
    scored.sort(key=lambda x: (-x["ranking_score"], x.get("distance_m") or 0.0))
    return scored


def search_nearby_facilities(
    lat: float,
    lon: float,
    category: str = "hospital",
    exclude_manual_review: bool = True,
    named_only: bool = False,
    limit: int = 30,
) -> list[dict]:
    query: dict = {}
    if category and category != "all":
        query["properties.cleaned_category"] = category
    elif exclude_manual_review:
        query["properties.cleaned_category"] = {"$ne": "manual_review"}
    if named_only:
        query["properties.name"] = {"$nin": [None, ""]}

    pipeline = [
        {
            "$geoNear": {
                "near": {"type": "Point", "coordinates": [lon, lat]},
                "distanceField": "distance_m",
                "spherical": True,
                "maxDistance": 100000,
                "query": query,
            }
        },
        {"$limit": min(100, limit * 2)},
        {"$project": {"_id": 0}},
    ]
    raw = clean(db.facilities.aggregate(pipeline))
    return score_and_rank_facilities(raw, requested_category=category)[:limit]


def list_schemes(state: str | None = None, category: str | None = None) -> list[dict]:
    query: dict = {}
    if category:
        query["category"] = {"$regex": category, "$options": "i"}
    rows = clean(db.schemes.find(query, {"_id": 0}))
    if state:
        st_lower = state.strip().lower()
        rows = [
            r
            for r in rows
            if st_lower in r.get("applicable_states", "").lower()
            or "all 28 states" in r.get("applicable_states", "").lower()
            or (
                "all states" in r.get("applicable_states", "").lower()
                and f"except {st_lower}" not in r.get("applicable_states", "").lower()
            )
        ]
    return rows


def match_government_schemes(profile: dict) -> dict:
    all_schemes = clean(db.schemes.find({}, {"_id": 0}))
    age = int(profile.get("age", 30))
    gender = str(profile.get("gender", "M")).upper()
    state = str(profile.get("state", "Andhra Pradesh")).strip().lower()
    pregnant = bool(profile.get("pregnant", False))
    bpl_or_eligible = bool(profile.get("bpl_or_eligible_family", False))
    ap_govt_employee = bool(profile.get("ap_govt_employee", False))

    matches = []
    for s in all_schemes:
        sid = s.get("scheme_id", "")
        app_states = str(s.get("applicable_states", "")).lower()
        state_ok = (
            "all 28 states" in app_states
            or ("all states" in app_states and f"except {state}" not in app_states)
            or state in app_states
        )
        if not state_ok:
            continue

        eligible = False
        reason = ""
        if sid in {"GS001", "GS002", "GS003", "GS009"} and gender == "F" and pregnant:
            eligible, reason = True, "Matches maternal/pregnancy criteria (verify trimester/facility rules)."
        elif sid == "GS004" and (age >= 70 or bpl_or_eligible):
            eligible, reason = True, "Senior citizen (>=70) or eligible beneficiary family."
        elif sid in {"GS005", "GS006"}:
            eligible, reason = True, "Universal primary/public healthcare catchment programme."
        elif sid == "GS007" and state == "andhra pradesh" and bpl_or_eligible:
            eligible, reason = True, "Andhra Pradesh resident meeting beneficiary income/ration criteria."
        elif sid == "GS008" and state == "andhra pradesh" and ap_govt_employee:
            eligible, reason = True, "Andhra Pradesh state government employee/pensioner/dependent."
        elif sid in {"GS010", "GS012"} and age <= 18:
            eligible, reason = True, "Child/adolescent (0-18 years) screening & immunization eligibility."
        elif sid == "GS011" and 10 <= age <= 19:
            eligible, reason = True, "Adolescent health programme (10-19 years)."
        elif sid == "GS013" and state == "andhra pradesh":
            eligible, reason = True, "AP-specific historical scheme; confirm current operational status before applying."

        if eligible:
            matches.append(
                {
                    **s,
                    "match_reason": reason,
                    "advisory": "Preliminary rule-based match; verify official portal criteria before applying.",
                }
            )
    return {"profile": profile, "matched_schemes": matches}
