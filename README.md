# cdec-tools

Small Python utilities for querying [CDEC](https://cdec.water.ca.gov/) (California Data Exchange Center) station data via the SHEF download endpoint.

## Installation

```bash
uv add cdec-tools
# or
pip install cdec-tools
```

## Quick start

```python
from cdec_tools import fetch_cdec, fetch_cdec_multi

# Single station — hourly EC for the last 2 days
df = fetch_cdec("RVB", sensor_num=100, dur_code="H")

# Multiple stations at once
df = fetch_cdec_multi(["RVB", "MAL", "KWK"], sensor_num=100, dur_code="H")
```

## API

### `fetch_cdec(station, sensor_num, dur_code, start_date, end_date)`

Fetch data for a single station.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `station` | `str` | — | Three-letter CDEC station ID (e.g. `"RVB"`, `"KWK"`) |
| `sensor_num` | `int \| str` | `100` | Sensor number (100 = EC, 102 = EC bottom, 25 = water temp, 14 = battery voltage) |
| `dur_code` | `str` | `"H"` | Duration: `"E"` event, `"H"` hourly, `"D"` daily, `"M"` monthly (or spelled out) |
| `start_date` | `str \| date \| datetime` | auto | Start of query window; defaults vary by duration |
| `end_date` | `str \| date \| datetime` | today | End of query window |

Returns a `DataFrame` with columns: `agency_cd`, `location_id`, `datetime`, `parameter_cd`, `value`.

### `fetch_cdec_multi(stations, sensor_num, dur_code, start_date, end_date)`

Same as `fetch_cdec` but accepts a list of station IDs and concatenates results. Stations that fail are skipped with a warning.

## Common sensor numbers

| Sensor | Description |
|--------|-------------|
| 100 | Electrical Conductivity |
| 102 | Electrical Conductivity (bottom) |
| 25 | Water Temperature |
| 14 | Battery Voltage |

See [`docs/shef_code_lookup.md`](docs/shef_code_lookup.md) for a full list of SHEF codes and sensor definitions.

## Development

```bash
# Install with dev dependencies
uv sync --group dev

# Run tests
uv run pytest

# Lint
uv run ruff check src/
```
