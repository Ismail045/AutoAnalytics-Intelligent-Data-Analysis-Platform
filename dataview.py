"""Browse tables, and chart a value from one table by a column of another."""
import pandas as pd
import plotly.express as px
import streamlit as st


def path(links, start, end):
    """Shortest chain of many-to-one links from start to end, or None."""
    queue, seen = [(start, [])], {start}
    for table, steps in queue:  # breadth-first; the list grows while we read it
        if table == end:
            return steps
        for link in links.to_dict("records"):
            if link["From (many)"] == table and link["To (one)"] not in seen:
                seen.add(link["To (one)"])
                queue.append((link["To (one)"], steps + [link]))
    return None


def connect(tables, links, value_table, value_col, label_table, label_col):
    """Rows of the value table with the label looked up. Rows are never multiplied."""
    steps = path(links, value_table, label_table)
    if steps is None:
        raise ValueError(f"No link from {value_table} to {label_table}. Add it in the "
                         "Model tab, or pick the value from the detail (many side) table.")
    full = lambda table: tables[table].rename(columns=lambda c: f"{table}.{c}")
    data = full(value_table)
    for link in steps:
        one = link["To (one)"]
        key = f"{one}.{link['Key']}"
        right = full(one).drop_duplicates(subset=key)
        data = data.merge(right, how="left",
                          left_on=f"{link['From (many)']}.{link['Column']}", right_on=key)
    out = pd.DataFrame({"label": data[f"{label_table}.{label_col}"],
                        "value": data[f"{value_table}.{value_col}"]})
    return out.fillna({"label": "(no match)"})


def browse(results):
    st.subheader("View your data")
    name = st.selectbox("Table", list(results), key="v-table")
    df = results[name]
    columns = st.multiselect("Columns (empty = all)", list(df.columns), key=f"v-cols-{name}")
    if columns:
        df = df[columns]
    search = st.text_input("Search", key="v-search").strip()
    if search and not df.empty:
        found = pd.Series(False, index=df.index)
        for col in df.columns:
            found |= df[col].astype(str).str.contains(search, case=False, regex=False, na=False)
        df = df[found]
    pages = max(1, -(-len(df) // 100))
    page = st.number_input("Page", 1, pages, 1, key=f"v-page-{name}") if pages > 1 else 1
    st.caption(f"{len(df):,} rows, {df.shape[1]} columns (100 rows per page)")
    st.dataframe(df.iloc[(page - 1) * 100:page * 100], hide_index=True)


def two_table_chart(tables, links):
    st.subheader("Chart from two tables")
    st.caption("Example: value = Revenue from sales, group by = customer name from customers.")
    names = list(tables)
    value_table = st.selectbox("Value table", names, index=len(names) - 1, key="v-vt")
    numbers = list(tables[value_table].select_dtypes("number").columns)
    label_table = st.selectbox("Group-by table", names, key="v-lt")
    labels = list(tables[label_table].columns)
    if not numbers or not labels:
        st.info("The value table needs a numeric column.")
        return
    value_col = st.selectbox("Value column", numbers,
                             index=numbers.index("Revenue") if "Revenue" in numbers else 0,
                             key=f"v-vc-{value_table}")
    preferred = [c for c in labels if "name" in c.lower()]
    label_col = st.selectbox("Group-by column", labels,
                             index=labels.index(preferred[0]) if preferred else 0,
                             key=f"v-lc-{label_table}")
    agg = st.radio("Calculate", ["sum", "mean", "count"], horizontal=True, key="v-agg")
    kind = st.radio("Chart", ["Bar", "Pie", "Donut"], horizontal=True, key="v-kind")
    top = st.slider("Show top", 5, 50, 10, key="v-top")
    try:
        data = connect(tables, links, value_table, value_col, label_table, label_col)
    except (ValueError, TypeError) as error:
        st.error(str(error))
        return
    title = f"{agg} of {value_col}"
    result = data.groupby("label")["value"].agg(agg).sort_values(ascending=False)
    result = result.rename(title).rename_axis(label_col).reset_index()
    if result.empty:
        st.info("No data to show.")
        return
    best = result.head(top)
    if kind == "Bar":
        figure = px.bar(best, x=label_col, y=title)
        figure.update_xaxes(type="category")
    elif agg == "mean" or (best[title] < 0).any():
        st.info("Pie and donut need a non-negative sum or count.")
        return
    else:
        figure = px.pie(best, names=label_col, values=title,
                        hole=0.5 if kind == "Donut" else 0)
        st.caption("Slices show the share among the top items only.")
    st.plotly_chart(figure, key="v-chart")
    st.dataframe(result.head(1000), hide_index=True)
    missing = int((data["label"] == "(no match)").sum())
    if missing:
        st.warning(f"{missing:,} rows had no matching {label_col}.")


def render(results, tables, links):
    browse(results)
    two_table_chart(tables, links)
