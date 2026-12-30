"""Four types of analysis: descriptive, diagnostic, predictive, prescriptive."""
import numpy as np
import pandas as pd
import streamlit as st


def compare_months(df, date_col, group, value):
    """Change by group between the last two finished months."""
    d = df.dropna(subset=[date_col])
    if d.empty:
        return None
    end = d[date_col].max().normalize()
    month = d[date_col].dt.to_period("M")
    last = end.to_period("M") if end.is_month_end else end.to_period("M") - 1
    previous = last - 1
    if not (month == last).any() or not (month == previous).any():
        return None
    table = pd.DataFrame({
        str(previous): d[month == previous].groupby(group)[value].sum(),
        str(last): d[month == last].groupby(group)[value].sum()}).fillna(0)
    table["Change"] = table[str(last)] - table[str(previous)]
    return table.sort_values("Change")


def restock(products, sales, today, days=30):
    """Order suggestion: cover the next `days` at the last `days` sales rate."""
    recent = sales[sales["Date"] > today - pd.Timedelta(days=days)]
    sold = recent.groupby("Product")["Quantity"].sum()
    out = products[["Product", "Stock"]].copy()
    out[f"Sold in {days} days"] = out["Product"].map(sold).fillna(0)
    out["Order qty"] = np.ceil(out[f"Sold in {days} days"] - out["Stock"]).clip(lower=0)
    return out[out["Order qty"] > 0].sort_values("Order qty", ascending=False)


def render(df, value, group, store, what, why, action):
    """Descriptive, diagnostic and prescriptive parts, each in its step tab."""
    dates = df.select_dtypes("datetime").columns
    totals = df.groupby(group)[value].sum().sort_values(ascending=False) if group else None
    changes = compare_months(df, dates[0], group, value) if group and len(dates) else None

    with what:
        st.subheader("Descriptive: what happened?")
        st.write(f"Total {value}: {df[value].sum():,.2f} | Average: {df[value].mean():,.2f} "
                 f"| Median: {df[value].median():,.2f}")
        if totals is not None and len(totals):
            st.write(f"Highest: {totals.index[0]} | Lowest: {totals.index[-1]}")
            st.dataframe(totals)
    with why:
        st.subheader("Diagnostic: why did it happen? (clues, not proof)")
        if changes is None:
            st.info("Needs a date, a group column and 2 full consecutive months.")
        else:
            st.write("Change by group over the last 2 full months:")
            st.dataframe(changes)
        related = df.select_dtypes("number").corr()[value].drop(value).dropna()
        if len(related):
            st.write(f"Correlation with {value} (correlation is not causation):")
            st.dataframe(related.sort_values(key=abs, ascending=False))
    with action:
        st.subheader("Prescriptive: what to do? (simple rules)")
        if totals is not None and len(totals) > 1 and (totals >= 0).all() and totals.sum() > 0:
            share = totals.iloc[0] / totals.sum()
            if share > 0.4:
                st.write(f"- {totals.index[0]} holds {share:.0%} of the total; "
                         "reduce dependence on one item.")
        if changes is not None and changes["Change"].iloc[0] < 0:
            st.write(f"- {changes.index[0]} fell the most; check why.")
        products, sales = store["Products"], store["Sales"]
        if not products.empty and not sales.empty:
            order = restock(products, sales, pd.Timestamp.today().normalize())
            st.write("Store restock (agle 30 din):")
            if order.empty:
                st.write("No order needed right now.")
            else:
                st.dataframe(order, hide_index=True)
