"""Pareto (80/20), cohort retention and a plain-language business story."""
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import insights


def pareto(df, group, value):
    totals = df.groupby(group)[value].sum().sort_values(ascending=False)
    totals = totals[totals > 0]
    table = totals.rename(value).reset_index()
    table["Cumulative %"] = table[value].cumsum() / table[value].sum() * 100
    # "Vital few": items needed to reach 80%, including the one that crosses it.
    table["Top 80%"] = table["Cumulative %"].shift(fill_value=0) < 80
    return table


def cohort(df, customer, date_col):
    """% of each first-purchase month's customers who bought again N months later."""
    d = df[[customer, date_col]].dropna()
    d = d[~d[customer].astype(str).isin(["", "Unknown"])]
    if d.empty:
        return pd.DataFrame()
    month = d[date_col].dt.year * 12 + d[date_col].dt.month - 1
    first = month.groupby(d[customer]).transform("min")
    counts = (d.assign(first=first, offset=month - first)
              .groupby(["first", "offset"])[customer].nunique().unstack(fill_value=0))
    latest = int(month.max())
    counts = counts.reindex(columns=range(latest - int(first.min()) + 1), fill_value=0)
    table = counts.div(counts[0], axis=0) * 100
    for start in table.index:
        table.loc[start, table.columns > latest - start] = np.nan  # not happened yet
    table.index = [f"{int(m) // 12}-{int(m) % 12 + 1:02d}" for m in table.index]
    return table.round(1)


def rfm(df, customer, date_col, value):
    """Recency, frequency (purchase days) and money per customer, scored 1-3."""
    d = df[[customer, date_col, value]].dropna()
    d = d[~d[customer].astype(str).isin(["", "Unknown"])]
    if d.empty:
        return pd.DataFrame()
    today = d[date_col].max().normalize()
    table = d.assign(day=d[date_col].dt.normalize()).groupby(customer).agg(
        last=("day", "max"), Frequency=("day", "nunique"), Monetary=(value, "sum"))
    table.insert(0, "Recency days", (today - table.pop("last")).dt.days)
    score = lambda s: np.ceil(s.rank(pct=True) * 3).astype(int)
    r = score(-table["Recency days"])
    f, m = score(table["Frequency"]), score(table["Monetary"])
    table["R"], table["F"], table["M"] = r, f, m
    table["Segment"] = np.select(
        [(table["Frequency"] == 1) & (r == 3),
         (r == 3) & (f >= 2) & (m >= 2),
         (r == 1) & ((f >= 2) | (m >= 2)),
         r == 1],
        ["New", "Best", "At Risk", "Inactive"], default="Regular")
    return table.reset_index()


def render(df, value, group, segment, act):
    with segment:
        story = segments_step(df, value, group)
    with act:
        story_step(df, value, group, story)


def segments_step(df, value, group):
    st.subheader("Pareto (80/20)")
    story = [f"Total {value} is {df[value].sum():,.0f} ({len(df):,} rows)."]
    table = pareto(df, group, value) if group else pd.DataFrame()
    if table.empty:
        st.info("Pareto needs a text column and positive values.")
    else:
        figure = go.Figure([
            go.Bar(x=table[group].astype(str), y=table[value], name=value),
            go.Scatter(x=table[group].astype(str), y=table["Cumulative %"],
                       name="Cumulative %", yaxis="y2")])
        figure.update_layout(yaxis2={"overlaying": "y", "side": "right", "range": [0, 105]})
        st.plotly_chart(figure, key="pareto")
        st.dataframe(table, hide_index=True)
        few = int(table["Top 80%"].sum())
        story.append(f"{few} of {len(table)} {group} values give about 80% of {value}. "
                     "Check their stock and quality first.")

    st.subheader("Cohort analysis")
    dates = df.select_dtypes("datetime").columns
    names = [c for c in df.columns if "customer" in str(c).lower()]
    if not len(dates) or not names:
        st.info("Cohort analysis needs a date column and a customer column.")
    else:
        customer = st.selectbox("Customer column", names)
        retention = cohort(df, customer, dates[0])
        if retention.empty or retention.shape[1] < 2:
            st.info("At least 2 months of customer data are needed.")
        else:
            st.plotly_chart(px.imshow(retention, text_auto=True, aspect="auto",
                                      labels={"x": "Months after first purchase",
                                              "y": "First month", "color": "Retention %"}),
                            key="cohort")
            next_month = retention[1].mean()
            if pd.notna(next_month):
                story.append(f"On average {next_month:.0f}% of "
                             "customers returned the month after their first purchase. Test a repeat offer.")

    st.subheader("RFM segmentation")
    if not len(dates) or not names or (df[value] < 0).any():
        st.info("RFM needs a date, a customer column and a positive value (Revenue).")
    else:
        buyer = st.selectbox("RFM customer column", names)
        segments = rfm(df, buyer, dates[0], value)
        if len(segments) < 3:
            st.info("At least 3 customers are needed.")
        else:
            count = segments["Segment"].value_counts().reset_index()
            st.plotly_chart(px.bar(count, x="Segment", y="count", title="Customers by segment"),
                            key="rfm")
            st.dataframe(segments, hide_index=True)
            risk = int((segments["Segment"] == "At Risk").sum())
            if risk:
                story.append(f"{risk} customers are At Risk; test sending them an offer.")

    return story


def story_step(df, value, group, story):
    st.subheader("Business story")
    dates = df.select_dtypes("datetime").columns
    changes = (insights.compare_months(df, dates[0], group, value)
               if group and len(dates) else None)
    if changes is not None:
        before, after = changes.iloc[:, 0].sum(), changes.iloc[:, 1].sum()
        if before:
            story.append(f"From {changes.columns[0]} to {changes.columns[1]}, {value} "
                         f"changed by {(after - before) / before:+.1%}.")
        if changes["Change"].iloc[0] < 0:
            story.append(f"The biggest drop is in {changes.index[0]}; find out why.")
    text = "\n".join(f"- {line}" for line in story)
    st.markdown(text)
    st.download_button("Download story", text, "story.txt")
