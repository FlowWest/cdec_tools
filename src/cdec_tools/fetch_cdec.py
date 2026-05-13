import requests
import pandas as pd
from datetime import datetime, date, timedelta
from typing import Union
from io import StringIO

# SHEF code → CDEC sensor code lookup (mirrors CDECRetrieve's shef_code_lookup)
SHEF_CODE_LOOKUP = {
    "/HGH": "1",  # stage
    "/HGE": "1",  # stage
    "/QRH": "20",  # flow
    "/QRE": "20",  # flow
    "/TWH": "25",  # water temp
    "/TWE": "25",  # water temp
    "/TWD": "25",
    "/WTH": "27",
    "/WTE": "27",
    "/WPH": "62",
    "/WPE": "62",
    "/WPD": "62",
    "/WOH": "-99",
    "/QPH": "70",
    "/QPE": "70",
    "/QPD": "70",
    "/WFH": "114",
    "/WFD": "114",
    "/WFE": "114",
    "/TUH": "146",
    "/TUE": "146",
    "/WSE": "100",
    "/WSD": "100",
    "/WSH": "100",
    "/HLD": "6",
    "/HLH": "6",
    "/LSD": "15",
    "/LSH": "15",
    "/QTD": "23",
    "/QTH": "23",
    "/QID": "76",
    "/QIH": "76",
    "/LRD": "94",
    "/LRH": "94",
    "/TAD": "30",
    "/TAH": "04",
    "/QMD": "8",
    "/PPM": "45",
}

SENSOR_NUM_LOOKUP = {
    "100": "Electrical Conductivity",
    "102": "Electrical Conductivity Bottom",
    "14": "Battery Voltage",
    "25": "Temperature, Water",
}


def fetch_cdec(
    station: str,
    sensor_num: Union[str, int] = 100,
    dur_code: str = "H",
    start_date: Union[str, date, datetime] = None,
    end_date: Union[str, date, datetime] = None,
    tzone: str = "America/Los_Angeles",
) -> pd.DataFrame:
    """
    Query CDEC for station sensor data via the SHEF download endpoint.
    Args:
        station:    Three-letter CDEC station ID (e.g. "KWK", "SHA", "FTO")
        sensor_num: Sensor number (e.g. 20=flow, 1=stage, 25=water temp)
        dur_code:   "E"/"event", "H"/"hourly", "D"/"daily", "M"/"monthly"
        start_date: Start of query window (defaults based on dur_code if None)
        end_date:   End of query window (defaults to tomorrow if None)
        tzone:      Timezone for datetime parsing (default: America/Los_Angeles)

    Returns:
        DataFrame with columns:
            agency_cd, location_id, datetime, parameter_cd, parameter_value
    """
    # --- normalize dur_code ---
    dur_aliases = {"hourly": "H", "daily": "D", "monthly": "M", "event": "E"}
    dur_code = dur_aliases.get(dur_code.lower(), dur_code.upper())

    if dur_code not in ("E", "H", "D", "M"):
        raise ValueError("dur_code must be one of: 'E', 'H', 'D', 'M' (or spelled out)")

    # --- default date windows (matches CDECRetrieve behavior) ---
    today = date.today()
    if start_date is None:
        start_date = {
            "E": today - timedelta(days=2),
            "H": today - timedelta(days=2),
            "M": today - timedelta(days=90),
            "D": today - timedelta(days=30),
        }[dur_code]
    if end_date is None:
        end_date = today + timedelta(days=1)

    # --- normalize dates to strings ---
    def _to_str(d):
        if isinstance(d, (datetime, date)):
            return d.strftime("%Y-%m-%d")
        return str(d)

    start_str = _to_str(start_date)
    end_str = _to_str(end_date)

    # --- build SHEF query URL ---
    url = (
        "http://cdec.water.ca.gov/cgi-progs/querySHEF"
        f"?station_id={station.upper()}"
        f"&sensor_num={sensor_num}"
        f"&dur_code={dur_code}"
        f"&start_date={start_str}"
        f"&end_date={end_str}"
        "&data_wish=Download+SHEF+Data+Now"
    )

    response = requests.get(url, timeout=30)
    response.raise_for_status()

    if not response.text.strip():
        raise RuntimeError(
            f"CDEC returned an empty response for {station}. "
            "Check https://cdec.water.ca.gov for service status."
        )

    # return response.text
    return _parse_shef(response.text, tzone=tzone)


def _parse_shef(raw_text: str, tzone: str = "America/Los_Angeles") -> pd.DataFrame:
    """
    Parse CDEC SHEF-format response text into a tidy DataFrame.

    SHEF data starts after 8 header lines. Relevant columns (1-indexed):
        col 2: location_id
        col 3: date (YYYYMMDD)
        col 5: time (HHmm)
        col 6: SHEF code
        col 7: value
    """
    lines = raw_text.strip().splitlines()
    data_lines = [l for l in lines[8:] if l.strip()]
    if not data_lines:
        return None
    records = []
    shef_code = None

    for line in data_lines:
        parts = line.split()
        if len(parts) < 7:
            continue
        location_id = parts[1]
        date_str = parts[2]
        time_str = (
            parts[4].replace("DH", "").zfill(4)
        )  # ensure "800" → "0800. zeropads"
        # print(parts[5])
        shef_code = parts[5]
        sens_num = SHEF_CODE_LOOKUP.get(shef_code, shef_code)
        param_cd = SENSOR_NUM_LOOKUP.get(sens_num, sens_num)
        try:
            dt = pd.Timestamp(f"{date_str} {time_str[:2]}:{time_str[2:]}").tz_localize(
                tzone, ambiguous="NaT", nonexistent="NaT"
            )
            # print(dt)
        except Exception:
            dt = pd.NaT

        try:
            value = float(parts[6])
            if value == -9999.0:
                value = float("nan")
        except ValueError:
            value = float("nan")

        records.append(
            {
                "agency_cd": "CDEC",
                "location_id": location_id,
                "datetime": dt,
                "parameter_cd": param_cd,
                "parameter_value": value,
            }
        )

    return pd.DataFrame(
        records,
        columns=[
            "agency_cd",
            "location_id",
            "datetime",
            "parameter_cd",
            "parameter_value",
        ],
    )


def fetch_cdec_multi(
    stations: list[str],
    sensor_num: Union[str, int],
    dur_code: str,
    start_date=None,
    end_date=None,
    tzone: str = "America/Los_Angeles",
) -> pd.DataFrame:
    """Fetch the same sensor/duration for multiple stations and concatenate."""
    frames = []
    for sid in stations:
        try:
            df = fetch_cdec(sid, sensor_num, dur_code, start_date, end_date, tzone)
            if df is not None:
                frames.append(df)
        except Exception as e:
            print(f"Warning: failed to fetch {sid} — {e}")
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


# df = fetch_cdec(
#     "PCT", sensor_num=100, dur_code="H", start_date="2024-10-01", end_date="2025-01-01"
# )

# multi_df = fetch_cdec_multi(
#     stations=["PCT", "CLL"],
#     sensor_num=100,
#     dur_code="H",
#     start_date="2024-10-01",
#     end_date="2025-01-01",
# )
