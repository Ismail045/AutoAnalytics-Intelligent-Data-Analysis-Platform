"""Cleaning, outliers, joins and export for the Data Analysis tab."""
import io
import re

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

import advanced
import chartbuilder
import dates
import dataview
import findings
import insights
import model
import transform


def clean(df, drop_duplicates=True, missing="Keep"):
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    for col in df.select_dtypes(exclude=["number", "datetime", "bool"]).columns:
        text = df[col].map(lambda v: (v.strip() or None) if isinstance(v, str) else v)
        filled = text.dropna()
        if dates.looks_like_date(col):
            parsed = dates.parse(text)
            if parsed.notna().sum() == len(filled):
                text = parsed
        elif len(filled) and not filled.astype(str).str.match(r"0\d").any():
            numbers = pd.to_numeric(text, errors="coerce")
            if numbers.notna().sum() == len(filled):  # convert only if nothing is lost
                text = numbers
        df[col] = text
    df = df.dropna(how="all")
    if drop_duplicates:
        df = df.drop_duplicates()
    if missing == "Drop rows":
        df = df.dropna()
    elif missing == "Fill":
        for col in df.columns[df.isna().any()]:
            kind = model.column_type(df[col])
            if kind in ("integer", "decimal"):
                df[col] = df[col].fillna(df[col].median())
            elif kind == "text":
                df[col] = df[col].fillna("Unknown")
    return df.reset_index(drop=True)


def measures(df):
    """Numeric columns that are not IDs."""
    return [c for c in df.select_dtypes("number").columns
            if not re.search(r"(^id$|_id$| id$|ID$|Id$)", str(c))]


def outliers(df, action="Report only"):
    """IQR rule. Returns (data, report)."""
    report, limits = [], {}
    flagged = pd.Series(False, index=df.index)
    for col in measures(df):
        q1, q3 = df[col].quantile([0.25, 0.75])
        low, high = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)
        mask = (df[col] < low) | (df[col] > high)
        flagged |= mask
        limits[col] = (low, high)
        report.append({"Column": col, "Low limit": low, "High limit": high,
                       "Outliers": int(mask.sum())})
    out = df.copy()
    if action == "Remove rows":
        out = out[~flagged]
    elif action == "Cap to limits":
        for col, (low, high) in limits.items():
            out[col] = out[col].astype(float).clip(low, high)
    return out.reset_index(drop=True), pd.DataFrame(report)


def join(left, right, left_key, right_key, how="left"):
    return left.merge(right, how=how, left_on=left_key, right_on=right_key,
                      suffixes=("", "_right"))


def collapse(df, key, how="mean"):
    """One row per key: numbers use mean or sum, other columns keep the first value."""
    numeric = set(measures(df))
    rules = {c: how if c in numeric else "first" for c in df.columns if c != key}
    if not rules:
        return df.drop_duplicates(subset=key).dropna(subset=[key]).reset_index(drop=True)
    return df.groupby(key, as_index=False).agg(rules)


def export(tables):
    buffer, used = io.BytesIO(), set()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for name, df in tables.items():
            base = re.sub(r"[\[\]:*?/\\]", "_", name)[:28]
            sheet, n = base, 2
            while sheet.lower() in used:
                sheet, n = f"{base}_{n}", n + 1
            used.add(sheet.lower())
            df.to_excel(writer, sheet_name=sheet, index=False)
    return buffer.getvalue()


def apply_filters(df, key):
    """Date range and category filters."""
    st.subheader("Filters")
    for col in df.select_dtypes("datetime").columns:
        date_cols = df[col].dropna()
        if date_cols.empty:
            continue
        low, high = date_cols.min().date(), date_cols.max().date()
        picked = st.date_input(f"{col} range", (low, high), low, high, key=f"{key}-{col}")
        if len(picked) == 2 and tuple(picked) != (low, high):
            df = df[df[col].dt.date.between(*picked)]
    for col in df.columns:
        if model.column_type(df[col]) == "text" and 1 < df[col].nunique() <= 50:
            chosen = st.multiselect(col, sorted(df[col].dropna().astype(str).unique()),
                                    key=f"{key}-{col}", placeholder="All")
            if chosen:
                df = df[df[col].astype(str).isin(chosen)]
    return df


def kpis(df, value):
    return {"Rows": len(df), "Total": df[value].sum(), "Average": df[value].mean(),
            "Min": df[value].min(), "Max": df[value].max()}


def series(df, date_col, value, freq):
    """Totals per day/week/month. Periods without rows count as 0."""
    code = dates.PERIODS[freq]
    return df.dropna(subset=[date_col]).set_index(date_col)[value].resample(code).sum()


def trend_forecast(ts, steps):
    """Straight-line trend. Returns future values."""
    slope, start = np.polyfit(np.arange(len(ts)), ts.to_numpy(dtype=float), 1)
    index = pd.date_range(ts.index[-1], periods=steps + 1, freq=ts.index.freq)[1:]
    return pd.Series(start + slope * np.arange(len(ts), len(ts) + steps), index=index)


def time_series(df, value):
    date_cols = df.select_dtypes("datetime").columns
    if not len(date_cols) or df[date_cols[0]].dropna().empty:
        st.info("Time series needs a date column.")
        return
    st.subheader("Time series analysis")
    date_col = st.selectbox("Date column", date_cols)
    freq = st.radio("Period", list(dates.PERIODS)[1:], index=2, horizontal=True)
    ts = series(df, date_col, value, freq)
    if len(ts) < 3:
        st.info("At least 3 periods are needed.")
        return
    window = st.slider("Moving average window", 2, min(12, len(ts)), min(3, len(ts)))
    chart = pd.DataFrame({"Actual": ts, "Moving average": ts.rolling(window).mean()})
    st.plotly_chart(px.line(chart, title=f"{freq} trend"), key="ts-trend")
    growth = (ts.pct_change() * 100).replace([np.inf, -np.inf], np.nan)
    st.plotly_chart(px.bar(growth, title="Growth % (vs previous period)"), key="ts-growth")

    if len(ts) < 6:
        st.info("A forecast needs at least 6 periods.")
        return
    steps = st.slider("Forecast periods", 1, 6, 3)
    future = trend_forecast(ts, steps)
    both = pd.DataFrame({"Actual": ts, "Forecast": future})
    st.plotly_chart(px.line(both, markers=True, title="Basic trend forecast"), key="ts-forecast")
    test = max(2, len(ts) // 5)  # check on the latest periods, hidden from the model
    predicted = trend_forecast(ts[:-test], test)
    error = np.abs(predicted.to_numpy() - ts[-test:].to_numpy()).mean()
    naive = np.abs(ts[-test:].to_numpy() - ts.iloc[-test - 1]).mean()
    st.caption(f"Test error (MAE): trend {error:,.2f}, last-value baseline {naive:,.2f}. "
               "This is only an estimate; the first/last period may be incomplete.")


STEPS = ["1. Collect", "2. Clean", "3. Outliers", "4. Model", "5. Join", "6. Transform",
         "7. SQL", "8. Explore", "9. Visualize", "10. Diagnose", "11. Predict",
         "12. Segment", "13. Act", "14. Report"]


# Cached: unchanged data is not read or processed again on every click.
@st.cache_data(show_spinner="Reading files...", max_entries=3)
def cached_read(files):
    return model.read_files(files)


cached_clean = st.cache_data(show_spinner="Cleaning...", max_entries=40)(clean)
cached_links = st.cache_data(show_spinner="Finding relationships...",
                             max_entries=5)(model.relationships)
cached_profile = st.cache_data(show_spinner=False, max_entries=5)(model.profile)


def render(store, steps, view, key_findings):
    """One tab per analysis step; the output of each step feeds the next."""
    (collect, cleaning, outlier, modeling, joining, transforming, _sql,
     explore, visual, diagnose, predict, segment, act, report_tab) = steps

    with collect:
        st.subheader("Upload your own files (optional)")
        uploads = st.file_uploader("Excel or CSV files (multiple allowed)", type=["xlsx", "csv"],
                                   accept_multiple_files=True)
        raw = cached_read(uploads) if uploads else store
        st.caption("The next steps use these tables: " + ", ".join(raw))

    with cleaning:
        dedupe = st.checkbox("Remove exact duplicate rows", value=bool(uploads))
        missing = st.radio("Missing values", ["Keep", "Fill", "Drop rows"], horizontal=True)
        tables, summary = {}, []
        for name, df in raw.items():
            tables[name] = cached_clean(df, dedupe, missing)
            summary.append({"Table": name, "Rows before": len(df),
                            "Rows after": len(tables[name]),
                            "Duplicates found": int(df.duplicated().sum()),
                            "Missing cells before": int(df.isna().sum().sum())})
        st.dataframe(pd.DataFrame(summary), hide_index=True)

    with outlier:
        action = st.radio("Action", ["Report only", "Remove rows", "Cap to limits"],
                          horizontal=True)
        for name in list(tables):
            tables[name], report = outliers(tables[name], action)
            if not report.empty:
                st.write(name)
                st.dataframe(report, hide_index=True)

    with modeling:
        links = manual_model(tables, cached_links(tables))
        if links.empty:
            st.info("No relationships detected.")
        else:
            st.dataframe(links, hide_index=True)
        st.graphviz_chart(model.diagram(tables, links))
        st.dataframe(cached_profile(tables), hide_index=True)

    with joining:
        results = join_step(tables, links)

    with transforming:
        transform.render(results)

    with key_findings:
        # Uses all rows (only exact duplicates removed), whatever steps 2 and 3 chose.
        findings.render({n: cached_clean(df, True, "Keep") for n, df in raw.items()},
                        store["Sales"])

    with view:
        dataview.render(results, tables, links)

    with st.sidebar:
        st.header("Analysis settings")
        st.caption("Applies to steps 8 to 13")
        names = list(results)
        originals = [n for n in names if n != "Transformed"]
        default = names.index("Sales" if "Sales" in originals else originals[-1])
        df = results[st.selectbox("Table to analyse", names, index=default)]
        df = apply_filters(df, "filter")
        numbers = measures(df)
        texts = [c for c in df.columns if model.column_type(df[c]) == "text"]
        value = group = None
        if not df.empty and numbers:
            value = st.selectbox("Value", numbers,
                                 index=numbers.index("Revenue") if "Revenue" in numbers else 0)
            if texts:
                group = st.selectbox("Group by", texts,
                                     index=texts.index("Product") if "Product" in texts else 0)

    if value is None:
        for tab in (explore, visual, diagnose, predict, segment, act):
            tab.info("Analysis needs numeric data. Add data in step 1.")
    else:
        with explore:
            explore_step(df, numbers, value)
        with visual:
            visualize_step(df, numbers, value, group)
        insights.render(df, value, group, store, explore, diagnose, act)
        with predict:
            time_series(df, value)
        advanced.render(df, value, group, segment, act)

    with report_tab:
        if st.button("Prepare Excel file"):  # built only on request: slow for large data
            if any(len(t) > 1_048_575 for t in results.values()):
                st.error("Data exceeds Excel's row limit (about 1 million).")
            else:
                st.download_button("Download cleaned data", export(results),
                                   "cleaned_data.xlsx")


COLUMNS_LINK = ["From (many)", "Column", "To (one)", "Key", "Match %"]


def manual_model(tables, detected):
    """Let the user add or remove relationships. Returns the final list."""
    added = st.session_state.setdefault("added_links", [])
    removed = st.session_state.setdefault("removed_links", [])
    ident = lambda x: tuple(str(x[c]) for c in COLUMNS_LINK[:4])
    lookups = st.session_state.setdefault("lookups", {})  # new name -> (table, key, how)
    for new, (source, key, how) in lookups.items():
        if source in tables and key in tables[source]:
            tables[new] = collapse(tables[source], key, how)

    with st.expander("Add a relationship manually"):
        names = list(tables)
        many = st.selectbox("From table (many side)", names, key="m-many")
        column = st.selectbox("From column", list(tables[many].columns), key="m-column")
        one = st.selectbox("To table (one side)", [n for n in names if n != many], key="m-one")
        if one is not None:
            key = st.selectbox("To column (key)", list(tables[one].columns), key="m-key")
            how = st.radio("If the key repeats, combine numbers by", ["mean", "sum"],
                           horizontal=True, key="m-how")
            if st.button("Add relationship"):
                values = tables[many][column].dropna()
                match = values.isin(tables[one][key]).mean() if len(values) else 0
                if match == 0:
                    st.error("No values match between these columns (check data types).")
                else:
                    if tables[one][key].dropna().duplicated().any():
                        new = f"{one}_by_{key}"
                        lookups[new] = (one, key, how)
                        tables[new] = collapse(tables[one], key, how)
                        st.success(f"Repeated keys combined: {len(tables[one]):,} rows -> "
                                   f"{len(tables[new]):,} rows in {new}.")
                        one = new
                    link = dict(zip(COLUMNS_LINK,
                                    (many, column, one, key, round(match * 100, 1))))
                    if ident(link) in removed:
                        removed.remove(ident(link))
                    if ident(link) not in map(ident, added):
                        added.append(link)

    # Ignore manual links whose tables or columns are no longer loaded.
    valid = [x for x in added
             if x["From (many)"] in tables and x["To (one)"] in tables
             and x["Column"] in tables[x["From (many)"]] and x["Key"] in tables[x["To (one)"]]]
    links = {ident(x): x for x in detected.to_dict("records") + valid}
    links = {k: v for k, v in links.items() if k not in removed}

    if links:
        labels = {f"{k[0]}.{k[1]} -> {k[2]}.{k[3]}": k for k in links}
        drop = st.selectbox("Remove a relationship", list(labels), key="m-drop")
        if st.button("Remove"):
            removed.append(labels[drop])
            added[:] = [x for x in added if ident(x) != labels[drop]]
            st.rerun()
    if (added or removed or lookups) and st.button("Reset to auto-detect"):
        lookups.clear()
        added.clear()
        removed.clear()
        st.rerun()
    return pd.DataFrame(list(links.values()), columns=COLUMNS_LINK)


def join_step(tables, links):
    results = dict(tables)
    if len(tables) < 2:
        st.info("A join needs at least 2 tables.")
    columns = [set(df.columns) for df in tables.values()]
    if len(tables) > 1 and all(c == columns[0] for c in columns):
        if st.checkbox("Combine all files (same columns)"):
            results["Combined"] = pd.concat(
                [df.assign(Source=name) for name, df in tables.items()], ignore_index=True)
    if len(tables) > 1:
        names = list(tables)
        first = links.iloc[0] if not links.empty else None
        a = st.selectbox("Left table", names,
                         index=names.index(first["From (many)"]) if first is not None else 0)
        others = [n for n in names if n != a]
        b = st.selectbox("Right table", others,
                         index=others.index(first["To (one)"])
                         if first is not None and first["To (one)"] in others else 0)
        match = links[(links["From (many)"] == a) & (links["To (one)"] == b)] \
            if not links.empty else links
        left_cols, right_cols = list(tables[a].columns), list(tables[b].columns)
        lk = st.selectbox("Left key", left_cols,
                          index=left_cols.index(match.iloc[0]["Column"]) if len(match) else 0)
        rk = st.selectbox("Right key", right_cols,
                          index=right_cols.index(match.iloc[0]["Key"]) if len(match) else 0)
        how = st.selectbox("Join type", ["left", "inner", "right", "outer"])
        combine = st.radio("If the right key repeats, combine numbers by", ["mean", "sum"],
                           horizontal=True)
        if st.checkbox("Apply join"):
            right = tables[b]
            if right[rk].dropna().duplicated().any():
                right = collapse(right, rk, combine)
                st.warning(f"Right key repeated, so rows were combined first: "
                           f"{len(tables[b]):,} -> {len(right):,}.")
            try:
                results["Joined"] = join(tables[a], right, lk, rk, how)
                st.dataframe(results["Joined"].head(20))
            except (ValueError, TypeError) as error:
                st.error(f"Join failed: {error}")
    return results


def explore_step(df, numbers, value):
    for box, (label, number) in zip(st.columns(5), kpis(df, value).items()):
        box.metric(label, f"{number:,.0f}" if label == "Rows" else f"{number:,.2f}")
    st.dataframe(df[numbers].describe())


def date_charts(df, value):
    """Chart any date column by hour, day, week, month, quarter or year."""
    st.subheader("Date-wise charts")
    columns = [c for c in df.select_dtypes("datetime").columns if df[c].notna().any()]
    if not columns:
        st.info("No date column here. Convert one in step 6, or join a table that has dates.")
        return
    column = st.selectbox("Date column", columns, key="d-col")
    period = st.selectbox("Period", list(dates.PERIODS), index=3, key="d-period")
    agg = st.radio("Calculate", ["sum", "mean", "count"], horizontal=True, key="d-agg")
    kind = st.radio("Chart", ["Line", "Bar", "Area"], horizontal=True, key="d-kind")
    data = df.dropna(subset=[column])
    code = dates.PERIODS[period]
    span = data[column].max() - data[column].min()
    if code == "h" and span.days > 366:
        st.info("Hourly view over more than a year is too large. Filter the dates first.")
    else:
        result = data.set_index(column)[value].resample(code).agg(agg)
        draw = {"Line": px.line, "Bar": px.bar, "Area": px.area}[kind]
        st.plotly_chart(draw(result, title=f"{period} {agg} of {value}"), key="d-chart")
        st.dataframe(result)

    pattern = st.selectbox("Repeating pattern by", ["Weekday", "Month", "Quarter", "Hour"])
    when = data[column].dt
    part = {"Weekday": when.dayofweek, "Month": when.month,
            "Quarter": when.quarter, "Hour": when.hour}[pattern]
    totals = data.groupby(part.rename(pattern))[value].agg(agg)
    if pattern == "Weekday":
        totals.index = [["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][i]
                        for i in totals.index]
    st.plotly_chart(px.bar(totals, title=f"{agg} of {value} by {pattern.lower()}"),
                    key="d-pattern")


def visualize_step(df, numbers, value, group):
    chartbuilder.render(df)
    if st.checkbox("Show automatic charts"):
        automatic_charts(df, numbers, value, group)


def automatic_charts(df, numbers, value, group):
    date_charts(df, value)
    st.subheader("Other charts")
    st.plotly_chart(px.histogram(df, x=value), key="histogram")
    if group:
        how_agg = st.radio("Calculate", ["sum", "mean", "count"], horizontal=True)
        grouped = df.groupby(group)[value].agg(how_agg).nlargest(15).reset_index()
        st.plotly_chart(px.bar(grouped, x=group, y=value))
        # Pie/donut show parts of a total, so only for non-negative sum or count.
        if how_agg != "mean" and (grouped[value] >= 0).all() and grouped[value].sum() > 0:
            share = df.groupby(group)[value].agg(how_agg).reset_index()
            st.plotly_chart(px.pie(share, names=group, values=value, title="Pie chart"),
                            key="pie")
            st.plotly_chart(px.pie(share, names=group, values=value, hole=0.5,
                                   title="Donut chart"), key="donut")
    date_cols = df.select_dtypes("datetime").columns
    if len(date_cols) and not df[date_cols[0]].dropna().empty:
        monthly = series(df, date_cols[0], value, "Monthly")
        st.plotly_chart(px.area(monthly, title="Area chart: monthly total"), key="area")
    if len(numbers) > 1:
        st.plotly_chart(px.imshow(df[numbers].corr(), text_auto=".2f", title="Correlation"),
                        key="correlation")
