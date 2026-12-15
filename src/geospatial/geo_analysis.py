"""Geospatial analysis using ONLY documented location, person, and event records."""

from typing import Dict, List, Optional, Tuple
import pandas as pd

CITY_COORDINATES: Dict[str, Tuple[float, float]] = {
    "pune": (18.5204, 73.8567),
    "mumbai": (19.0760, 72.8777),
    "satara": (17.6805, 74.0183),
    "solapur": (17.6599, 75.9064),
    "kolhapur": (16.7050, 74.2433),
    "nashik": (19.9975, 73.7898),
}


def build_documented_location_frame(
    locations_df: pd.DataFrame,
    persons_df: pd.DataFrame,
    calls_df: pd.DataFrame,
    transactions_df: pd.DataFrame,
    camera_df: pd.DataFrame,
    date_range: Optional[Tuple[str, str]] = None,
    case_subject_ids: Optional[List[str]] = None,
) -> pd.DataFrame:
    """
    Aggregate documented location records by city and registered venues.
    Strictly avoids inventing or interpolating individual movement trajectories.
    """
    if locations_df.empty and persons_df.empty:
        return pd.DataFrame()

    filtered_persons = persons_df.copy()
    if case_subject_ids:
        upper_ids = {s.upper() for s in case_subject_ids}
        filtered_persons = filtered_persons[
            filtered_persons["person_id"].astype(str).str.upper().isin(upper_ids)
        ]

    # Filter documented activity dates if date range specified
    active_subjects_in_range: Optional[set] = None
    if date_range and len(date_range) == 2:
        start_d, end_d = str(date_range[0]), str(date_range[1])
        active_subjects_in_range = set()
        if not calls_df.empty and "date" in calls_df.columns:
            c_sub = calls_df[(calls_df["date"] >= start_d) & (calls_df["date"] <= end_d)]
            active_subjects_in_range.update(c_sub["caller"].astype(str).tolist())
            active_subjects_in_range.update(c_sub["receiver"].astype(str).tolist())
        if not transactions_df.empty and "date" in transactions_df.columns:
            t_sub = transactions_df[
                (transactions_df["date"] >= start_d) & (transactions_df["date"] <= end_d)
            ]
            active_subjects_in_range.update(t_sub["sender"].astype(str).tolist())
            active_subjects_in_range.update(t_sub["receiver"].astype(str).tolist())

        filtered_persons = filtered_persons[
            filtered_persons["person_id"].astype(str).isin(active_subjects_in_range)
        ]

    cities = sorted(
        {
            str(c).strip()
            for c in list(locations_df.get("city", [])) + list(filtered_persons.get("city", []))
            if str(c).strip() and str(c).strip().lower() != "nan"
        }
    )

    rows = []
    for city in cities:
        coords = CITY_COORDINATES.get(city.lower())
        if not coords:
            continue
        loc_matches = (
            locations_df[locations_df["city"].astype(str).str.lower() == city.lower()]
            if not locations_df.empty
            else pd.DataFrame()
        )
        person_matches = (
            filtered_persons[filtered_persons["city"].astype(str).str.lower() == city.lower()]
            if not filtered_persons.empty
            else pd.DataFrame()
        )

        cam_count = 0
        if not camera_df.empty and "Zone" in camera_df.columns:
            cam_count = int(
                camera_df["Zone"].astype(str).str.lower().str.contains(city.lower(), na=False).sum()
            )

        subject_count = len(person_matches)
        venue_count = len(loc_matches)
        if case_subject_ids and subject_count == 0:
            continue

        sample_venues = (
            ", ".join(loc_matches["location_name"].dropna().astype(str).unique()[:4])
            if not loc_matches.empty
            else "Registered City Zone"
        )

        rows.append(
            {
                "city": city,
                "latitude": coords[0],
                "longitude": coords[1],
                "documented_venues": venue_count,
                "registered_subjects": subject_count,
                "camera_alerts": cam_count,
                "total_signals": subject_count + venue_count + cam_count,
                "sample_venues": sample_venues,
                "provenance": "Documented Registry",
            }
        )

    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values(by="total_signals", ascending=False).reset_index(drop=True)
