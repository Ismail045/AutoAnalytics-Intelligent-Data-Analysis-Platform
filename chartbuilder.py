"""Chart builder: only the columns the user selects are plotted."""
import pandas as pd
import plotly.express as px
import streamlit as st

import dates

CHARTS = ["Bar", "Line", "Area", "Scatter", "Histogram", "Box", "Pie", "Donut", "Heatmap"]
AGGREGATES = ["sum", "mean", "count", "min", "max"]


def summarise(df, x, y, agg, color=None, period=None):
    """One row per X (and colour) with the chosen calculation of Y."""
    keys = [x] + ([color] if color and color != x else [])
    data = df[keys].copy()
    data["_y"] = df[y] if y else 1
    if period:
        freq = {"h": "h", "D": "D", "W": "W", "MS": "M", "QS": "Q", "YS": "Y"}[
            dates.PERIODS[period]]
        data[x] = data[x].dt.to_period(freq).dt.start_time
    label = "count" if agg == "count" or not y else f"{agg} of {y}"
    while label in keys:
        label += " value"
    how = "size" if agg == "count" else agg
    return data.groupby(keys)["_y"].agg(how).reset_index(name=label), label


def figure(df, chart, x, y=None, color=None, agg="sum", period=None, top=20):
    """Returns (figure, note)."""
    note = ""
    color = None if color == x else color
    if chart in ("Scatter", "Box", "Histogram"):
        columns = list(dict.fromkeys(c for c in (x, y, color) if c))
        data = df[columns]
        if chart == "Scatter" and len(data) > 5000:
            data = data.sample(5000, random_state=1)
            note = "Showing a random sample of 5,000 points."
        if chart == "Histogram":
            return px.histogram(data, x=x, color=color), note
        draw = px.scatter if chart == "Scatter" else px.box
        return draw(data, x=x, y=y, color=color), note
    if chart == "Heatmap":
        data, label = summarise(df, x, y, agg, color, period)
        if not color or color == x:
            raise ValueError("Heatmap needs a second column in 'Colour / second column'.")
        if data[x].nunique() > 100 or data[color].nunique() > 100:
            raise ValueError("Too many different values for a heatmap (limit 100).")
        grid = data.pivot(index=color, columns=x, values=label)
        return px.imshow(grid, aspect="auto", labels={"color": label}), note
    pie = chart in ("Pie", "Donut")
    data, label = summarise(df, x, y, agg, None if pie else color, period)
    ordered = period or pd.api.types.is_numeric_dtype(df[x])
    if (pie or not ordered) and data[x].nunique() > top:
        keep = data.groupby(x)[label].sum().nlargest(top).index
        data = data[data[x].isin(keep)]
        note = f"Showing the top {top} values of {x}."
    if pie:
        if agg in ("mean", "min", "max") or (data[label] < 0).any():
            raise ValueError("Pie and donut need a sum or count with no negative values.")
        return px.pie(data, names=x, values=label, hole=0.5 if chart == "Donut" else 0), note
    draw = {"Bar": px.bar, "Line": px.line, "Area": px.area}[chart]
    return draw(data, x=x, y=label, color=color), note


def render(df):
    st.subheader("Chart builder")
    if df.empty:
        st.info("No rows to plot.")
        return
    columns = list(df.columns)
    numbers = list(df.select_dtypes("number").columns)
    chart = st.selectbox("Chart type", CHARTS)
    x = st.selectbox("X column", numbers if chart == "Histogram" and numbers else columns)
    y, agg, period, top = None, "sum", None, 20
    if chart in ("Scatter", "Box"):
        if not numbers:
            st.info("This chart needs a numeric column.")
            return
        y = st.selectbox("Y column", numbers)
    elif chart != "Histogram":
        agg = st.selectbox("Calculation", AGGREGATES)
        if agg != "count":
            if not numbers:
                st.info("Choose 'count'; there is no numeric column.")
                return
            y = st.selectbox("Y column", numbers)
        if pd.api.types.is_datetime64_any_dtype(df[x]):
            period = st.selectbox("Group dates by", list(dates.PERIODS), index=3)
        top = st.slider("Maximum categories", 5, 100, 20)
    color = None
    if chart not in ("Pie", "Donut"):
        choice = st.selectbox("Colour / second column", ["None"] + columns)
        color = None if choice == "None" else choice
        if color and df[color].nunique() > 100:
            st.info(f"{color} has too many values to use as a colour.")
            color = None
    try:
        plot, note = figure(df, chart, x, y, color, agg, period, top)
        st.plotly_chart(plot, key="builder")
        if note:
            st.caption(note)
    except (ValueError, TypeError) as error:
        st.error(f"Can't draw this chart: {error}")
