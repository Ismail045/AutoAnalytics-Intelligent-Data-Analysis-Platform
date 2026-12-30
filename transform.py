"""Techniques for categorical and numerical columns. The original data is never changed."""
import numpy as np
import pandas as pd
import streamlit as st

import dates

FILL_NUM = ["None", "Mean", "Median", "Zero", "Forward fill", "Interpolate"]
MATH = ["None", "Log (log1p)", "Square root"]
SCALE = ["None", "Standard (z-score)", "Min-max (0 to 1)", "Robust (median/IQR)", "Max-abs"]
BINS = ["None", "Equal width", "Equal frequency (quantile)"]
ENCODE = ["None", "One-hot", "Label", "Frequency"]


def numeric(df, col, fill="None", math="None", scale="None", bins="None", count=4):
    """Fill gaps in `col`, then add new columns for transform, scaling and bins."""
    df = df.copy()
    s = df[col].astype(float)
    if fill == "Mean":
        s = s.fillna(s.mean())
    elif fill == "Median":
        s = s.fillna(s.median())
    elif fill == "Zero":
        s = s.fillna(0)
    elif fill == "Forward fill":  # uses the current row order
        s = s.ffill()
    elif fill == "Interpolate":
        s = s.interpolate()
    if fill != "None":
        df[col] = s
    if math != "None":
        if (s < 0).any():
            raise ValueError(f"{math} needs non-negative values in {col}.")
        s = np.log1p(s) if math == "Log (log1p)" else np.sqrt(s)
        df[f"{col}_{'log' if math == 'Log (log1p)' else 'sqrt'}"] = s
    if scale != "None":
        centre, spread = {
            "Standard (z-score)": (s.mean(), s.std(ddof=0)),
            "Min-max (0 to 1)": (s.min(), s.max() - s.min()),
            "Robust (median/IQR)": (s.median(), s.quantile(0.75) - s.quantile(0.25)),
            "Max-abs": (0, s.abs().max()),
        }[scale]
        df[f"{col}_scaled"] = (s - centre) / (spread or 1)
    if bins != "None":
        cut = pd.cut if bins == "Equal width" else pd.qcut
        extra = {} if bins == "Equal width" else {"duplicates": "drop"}
        df[f"{col}_bin"] = cut(df[col], count, **extra).astype(str)
    return df


def categorical(df, col, case="None", fill="None", rare=0.0, encode="None"):
    df = df.copy()
    s = df[col].astype("string").str.strip()
    if case != "None":
        s = s.str.lower() if case == "lower" else s.str.title()
    if fill == "Mode" and not s.mode().empty:
        s = s.fillna(s.mode().iloc[0])
    elif fill == "Unknown":
        s = s.fillna("Unknown")
    if rare > 0:  # group categories below this share of rows
        share = s.value_counts(normalize=True)
        s = s.mask(s.isin(share[share < rare].index), "Other")
    df[col] = s.astype(object).where(s.notna(), None)
    if encode == "One-hot":
        if s.nunique() > 30:
            raise ValueError(f"{col} has {s.nunique()} categories; group rare ones "
                             "or use Frequency encoding.")
        df = pd.concat([df, pd.get_dummies(s, prefix=col, dtype=int)], axis=1)
    elif encode == "Label":  # alphabetical codes, -1 means missing
        df[f"{col}_label"] = pd.factorize(s, sort=True)[0]
    elif encode == "Frequency":
        df[f"{col}_freq"] = s.map(s.value_counts(normalize=True)).astype(float)
    return df


TYPES = ["Text", "Integer", "Decimal", "Date", "Boolean"]
DATE_PARTS = ["Year", "Quarter", "Month", "Month name", "Week", "Day", "Weekday", "Hour"]
OPERATIONS = ["Add", "Subtract", "Multiply", "Divide", "Days between (dates)"]


def convert(s, to):
    """Returns (converted column, number of values that could not be converted)."""
    if to == "Text":
        return s.astype("string").astype(object).where(s.notna(), None), 0
    if to in ("Integer", "Decimal"):
        out = pd.to_numeric(s, errors="coerce")
        if to == "Integer":
            if (out.dropna() % 1 != 0).any():
                raise ValueError("This column has decimals; choose Decimal or round first.")
            out = out.astype("Int64")
    elif to == "Date":
        if pd.api.types.is_numeric_dtype(s):
            raise ValueError("Numbers can't be read as dates safely.")
        out = s if pd.api.types.is_datetime64_any_dtype(s) else dates.parse(s)
    else:
        words = {"true": True, "yes": True, "1": True, "false": False, "no": False, "0": False}
        out = s.astype("string").str.strip().str.lower().map(words).astype("boolean")
    return out, int(out.isna().sum() - s.isna().sum())


def date_features(df, col, parts):
    df = df.copy()
    when = df[col].dt
    for part in parts:
        values = {"Year": lambda: when.year, "Quarter": lambda: when.quarter,
                  "Month": lambda: when.month, "Month name": lambda: when.month_name(),
                  "Week": lambda: when.isocalendar().week, "Day": lambda: when.day,
                  "Weekday": lambda: when.day_name(), "Hour": lambda: when.hour}[part]()
        df[f"{col}_{part.lower().replace(' ', '_')}"] = values
    return df


def combine(df, left, operation, right, name):
    df = df.copy()
    a, b = df[left], df[right]
    if operation == "Days between (dates)":
        df[name] = (b - a).dt.total_seconds() / 86400
    elif operation == "Divide":
        df[name] = a / b.replace(0, np.nan)
    else:
        df[name] = {"Add": a + b, "Subtract": a - b, "Multiply": a * b}[operation]
    return df


def engineering(out, name):
    """Conversion, date features and new columns. Returns the changed table."""
    st.subheader("Data type conversion")
    cols = st.multiselect("Columns to convert", list(out.columns), key=f"c-cols-{name}")
    to = st.selectbox("Convert to", TYPES)
    for col in cols:
        try:
            out = out.copy()
            out[col], failed = convert(out[col], to)
            if failed:
                st.warning(f"{col}: {failed} values could not be converted and are now empty.")
        except (ValueError, TypeError) as error:
            st.error(f"{col}: {error}")

    st.subheader("Feature engineering")
    date_cols = list(out.select_dtypes("datetime").columns)
    chosen = st.multiselect("Date columns", date_cols, key=f"c-dates-{name}")
    parts = st.multiselect("Create from each date", DATE_PARTS, key=f"c-parts-{name}")
    for col in chosen:
        out = date_features(out, col, parts)

    operation = st.selectbox("New column from two columns", ["None"] + OPERATIONS)
    if operation != "None":
        usable = date_cols if operation.startswith("Days") else list(
            out.select_dtypes("number").columns)
        if len(usable) < 2:
            st.info("This needs two suitable columns.")
        else:
            left = st.selectbox("First column", usable, key=f"c-left-{name}")
            right = st.selectbox("Second column", usable, index=1, key=f"c-right-{name}")
            label = st.text_input("New column name", "new_feature").strip() or "new_feature"
            if label in out.columns:
                st.error("That column name already exists.")
            else:
                out = combine(out, left, operation, right, label)
    return out


def render(results):
    """Draws the step and adds a 'Transformed' table to the results."""
    name = st.selectbox("Table to transform", list(results), key="t-table")
    df = engineering(results[name], name)
    numbers = list(df.select_dtypes("number").columns)
    texts = [c for c in df.columns
             if df[c].dtype == object or pd.api.types.is_string_dtype(df[c])]
    out = df

    st.subheader("Categorical columns")
    cats = st.multiselect("Columns", texts, key=f"t-cat-{name}")
    case = st.selectbox("Text case", ["None", "lower", "Title"])
    fill_cat = st.selectbox("Fill missing text", ["None", "Mode", "Unknown"])
    rare = st.slider("Group categories rarer than (%) into 'Other'", 0, 20, 0) / 100
    encode = st.selectbox("Encoding", ENCODE)

    st.subheader("Numerical columns")
    nums = st.multiselect("Columns", numbers, key=f"t-num-{name}")
    fill = st.selectbox("Fill missing numbers", FILL_NUM)
    math = st.selectbox("Transformation", MATH)
    scale = st.selectbox("Scaling", SCALE)
    bins = st.selectbox("Binning", BINS)
    count = st.slider("Number of bins", 2, 10, 4)
    st.caption("Outliers are handled in step 3. For machine learning, calculate fill and "
               "scaling values from training data only.")

    for col in cats:
        try:
            out = categorical(out, col, case, fill_cat, rare, encode)
        except ValueError as error:
            st.error(str(error))
    for col in nums:
        try:
            out = numeric(out, col, fill, math, scale, bins, count)
        except ValueError as error:
            st.error(str(error))
    if not out.equals(results[name]):
        results["Transformed"] = out
        st.success("Saved as 'Transformed'. Select it in the sidebar to analyse it.")
        st.dataframe(out.head(20))
