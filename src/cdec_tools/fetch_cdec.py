import requests
import pandas as pd
from requests.adapters import HTTPAdapter
from urllib3.util import Retry
from datetime import datetime, date, timedelta
from typing import Union

SHEF_CODE_LOOKUP = {
    "/VBI": "14",
    "/WSE": "100",
    "/WSD": "100",
    "/WSH": "100",
    "/W2H": "102",
    "/W2D": "102",
    "/W2E": "102",
}

SENSOR_NUM_LOOKUP = {
    "100": "Electrical Conductivity",
    "102": "Electrical Conductivity Bottom",
    "14": "Battery Voltage",
    "25": "Temperature, Water",
}

CDEC_URL = "http://cdec.water.ca.gov/cgi-progs/querySHEF"
# (connect, read) seconds: fail fast on an unreachable host, allow slow SHEF responses.
REQUEST_TIMEOUT = (5, 30)
USER_AGENT = "FlowWest-CWQ-SondeTracker/1.0 (contact: data@flowwest.com; client: CA DWR)"


def _build_session(backoff_factor: float = 1) -> requests.Session:
    """Session that retries transient CDEC failures (connection errors, timeouts,
    429/5xx) up to 3 times. With urllib3>=2 the first retry is immediate, then
    backoff_factor * 2^(n-1): 0s, 2s, 4s at the default."""
    retry = Retry(
        total=3,
        backoff_factor=backoff_factor,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
        respect_retry_after_header=True,
    )
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    session.mount("http://", HTTPAdapter(max_retries=retry))
    return session


_session = _build_session()


def fetch_cdec(
    station: str,
    sensor_num: Union[str, int] = 100,
    dur_code: str = "H",
    start_date: Union[str, date, datetime] = None,
    end_date: Union[str, date, datetime] = None,
) -> pd.DataFrame:
    """
    Query CDEC for station sensor data via the SHEF download endpoint.
    Args:
        station:    Three-letter CDEC station ID (e.g. "KWK", "MAL", "FTO")
        sensor_num: Sensor number (e.g. 100=EC, 102=EC bottom, 25=water temp)
        dur_code:   "E"/"event", "H"/"hourly", "D"/"daily", "M"/"monthly"
        start_date: Start of query window (defaults based on dur_code if None)
        end_date:   End of query window (defaults to tomorrow if None)
    Returns:
        DataFrame with columns:
            agency_cd, location_id, datetime, parameter_cd, parameter_value
    """
    dur_aliases = {"hourly": "H", "daily": "D", "monthly": "M", "event": "E"}
    dur_code = dur_aliases.get(dur_code.lower(), dur_code.upper())

    if dur_code not in ("E", "H", "D", "M"):
        raise ValueError("dur_code must be one of: 'E', 'H', 'D', 'M' (or spelled out)")

    today = date.today()
    if start_date is None:
        start_date = {
            "E": today - timedelta(days=2),
            "H": today - timedelta(days=2),
            "M": today - timedelta(days=90),
            "D": today - timedelta(days=30),
        }[dur_code]
    if end_date is None:
        end_date = today

    def _to_str(d):
        if isinstance(d, datetime):
            return d.strftime("%Y-%m-%d %H:%M")
        if isinstance(d, date):
            return d.strftime("%Y-%m-%d")
        return str(d)

    start_str = _to_str(start_date)
    end_str = _to_str(end_date)
    # Request two extra days so CDEC returns the full end_date (date-only queries only)
    if len(end_str) == 10:
        end_url_str = _to_str(pd.Timestamp(end_str) + pd.Timedelta(days=2))
    else:
        end_url_str = end_str

    url = (
        f"{CDEC_URL}"
        f"?station_id={station.upper()}"
        f"&sensor_num={sensor_num}"
        f"&dur_code={dur_code}"
        f"&start_date={start_str}"
        f"&end_date={end_url_str}"
        "&data_wish=Download+SHEF+Data+Now"
    )

    response = _session.get(url, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()

    text = response.text.strip()

    # CDEC returns its HTML homepage when no data exists for the requested station/sensor
    if not text or text.startswith("<"):
        return pd.DataFrame(
            columns=[
                "agency_cd",
                "location_id",
                "datetime",
                "parameter_cd",
                "value",
            ]
        )

    df = _parse_shef(text)

    start_ts = pd.Timestamp(start_str)
    end_ts = pd.Timestamp(end_str) + (
        pd.Timedelta(days=1) if len(end_str) == 10 else pd.Timedelta(0)
    )
    mask = (
        df["datetime"].notna()
        & (df["datetime"] >= start_ts)
        & (df["datetime"] <= end_ts)
    )
    return df[mask].dropna().reset_index(drop=True)


def _parse_shef(raw_text: str) -> pd.DataFrame:
    """
    Parse CDEC SHEF-format response text into a tidy DataFrame.

    SHEF data starts after 8 header lines. Columns (0-indexed after split):
        0: ".A"
        1: location_id
        2: date (YYYYMMDD)
        3: timezone flag
        4: time (DHHHmm)
        5: SHEF code
        6: value
    """
    lines = raw_text.strip().splitlines()
    data_lines = [l for l in lines[8:] if l.strip()]
    if not data_lines:
        return pd.DataFrame(
            columns=[
                "agency_cd",
                "location_id",
                "datetime",
                "parameter_cd",
                "value",
            ]
        )

    records = []
    for line in data_lines:
        parts = line.split()
        if len(parts) < 7:
            continue
        location_id = parts[1]
        date_str = parts[2]
        time_str = parts[4].replace("DH", "").zfill(4)
        shef_code = parts[5]
        sens_num = SHEF_CODE_LOOKUP.get(shef_code, shef_code)
        param_cd = SENSOR_NUM_LOOKUP.get(sens_num, sens_num)

        try:
            dt = pd.Timestamp(f"{date_str} {time_str[:2]}:{time_str[2:]}")
        except Exception:
            dt = pd.NaT

        try:  # add -9999 as nat?
            value = float(parts[6])
        except ValueError:
            value = float("nan")

        records.append(
            {
                "agency_cd": "CDEC",
                "location_id": location_id,
                "datetime": dt,
                "parameter_cd": param_cd,
                "value": value,
            }
        )

    return pd.DataFrame(
        records,
        columns=[
            "agency_cd",
            "location_id",
            "datetime",
            "parameter_cd",
            "value",
        ],
    )


def fetch_cdec_multi(
    stations: list[str],
    sensor_num: Union[str, int],
    dur_code: str,
    start_date=None,
    end_date=None,
) -> pd.DataFrame:
    """Fetch the same sensor/duration for multiple stations and concatenate."""
    frames = []
    for sid in stations:
        try:
            df = fetch_cdec(sid, sensor_num, dur_code, start_date, end_date)
            if df is not None and not df.empty:
                frames.append(df)
        except Exception as e:
            print(f"Warning: failed to fetch {sid} — {e}")
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


### CDEC client (CDEC)

# | ID | Requirement | Risk |
# |---|---|---|
# | CDEC-1 | `dur_code` shall accept E/H/D/M and the spelled-out aliases (case-insensitive) and raise `ValueError` for anything else. | M |
# | CDEC-2 | Default windows shall be 2 days for E/H, 30 for D and 90 for M, and the end shall default to today. | L |
# | CDEC-3 | The request URL shall upper-case the station ID. A date-only end shall be padded by 2 days in the request and trimmed locally. | M |
# | CDEC-4 | HTTP errors and timeouts (30s) shall raise. | H |
# | CDEC-5 | An empty body or an HTML page shall return an empty result, not an error. | H |
# | CDEC-6 | SHEF parsing shall skip the 8 header lines and short lines, strip the `DH` time prefix, map SHEF codes to sensor names, and convert non-numeric values to NaN. | H |
# | CDEC-7 | Results shall be filtered to the requested window (inclusive) with NaN rows dropped. | M |
