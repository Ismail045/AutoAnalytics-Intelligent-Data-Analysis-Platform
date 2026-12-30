"""Safe date parsing and date-wise summaries."""
import pandas as pd

PERIODS = {"Hourly": "h", "Daily": "D", "Weekly": "W", "Monthly": "MS",
           "Quarterly": "QS", "Yearly": "YS"}


def parse(s):
    """Read YYYY-MM-DD as written; read other formats as day first (DD/MM/YYYY)."""
    text = s.astype("string").str.strip()
    iso = text.str.match(r"\d{4}-\d{1,2}-\d{1,2}").fillna(False).astype(bool)
    out = pd.Series(pd.NaT, index=s.index, dtype="datetime64[ns]")
    if iso.any():
        out.loc[iso] = pd.to_datetime(text[iso], errors="coerce", format="ISO8601")
    if (~iso & text.notna()).any():
        rest = ~iso & text.notna()
        out.loc[rest] = pd.to_datetime(text[rest], errors="coerce", format="mixed",
                                       dayfirst=True)
    return out


def looks_like_date(name):
    name = str(name).lower()
    return "date" in name or "timestamp" in name or name.endswith("_at")
