import pandas as pd


def clean_cdec(df: pd.DataFrame, missing_value: float = -9999.0) -> pd.DataFrame:
    """
    Clean a DataFrame returned by fetch_cdec or fetch_cdec_multi.

    Replaces CDEC sentinel missing values (-9999) with NaN and drops rows
    where datetime or value is null.
    """
    df = df.copy()
    df["value"] = df["value"].replace(missing_value, float("nan"))
    return df.dropna(subset=["datetime", "value"]).reset_index(drop=True)
