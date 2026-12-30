"""Key findings: Olist insights when those tables are loaded, else store insights."""
import pandas as pd
import plotly.express as px
import streamlit as st

OLIST = {
    "orders": {"order_id", "customer_id", "order_status", "order_purchase_timestamp",
               "order_delivered_customer_date", "order_estimated_delivery_date"},
    "customers": {"customer_id", "customer_state"},
    "payments": {"order_id", "payment_sequential", "payment_value"},
    "items": {"order_id", "order_item_id", "product_id", "price"},
    "products": {"product_id", "product_category_name"},
    "reviews": {"order_id", "review_score"},
}


def find(tables):
    """Match tables by their columns, so file names don't matter."""
    return {role: next((df for df in tables.values() if columns <= set(df.columns)), None)
            for role, columns in OLIST.items()}


def olist(t):
    """Summaries per order first, so joins never multiply money."""
    orders = t["orders"].drop_duplicates("order_id")
    valid = orders[~orders["order_status"].isin(["canceled", "unavailable"])]
    out = {"orders": len(valid)}

    if t["payments"] is not None:
        paid = t["payments"].groupby("order_id")["payment_value"].sum()
        money = valid.assign(revenue=valid["order_id"].map(paid))
        out["revenue"] = money["revenue"].sum()
        out["monthly"] = money.dropna(subset=["order_purchase_timestamp"]).set_index(
            "order_purchase_timestamp")["revenue"].resample("MS").sum()
        if t["customers"] is not None:
            states = t["customers"].drop_duplicates("customer_id").set_index(
                "customer_id")["customer_state"]
            out["states"] = money.groupby(money["customer_id"].map(states))[
                "revenue"].sum().sort_values(ascending=False)

    if t["items"] is not None and t["products"] is not None:
        category = t["products"].drop_duplicates("product_id").set_index(
            "product_id")["product_category_name"]
        items = t["items"][t["items"]["order_id"].isin(valid["order_id"])]
        out["categories"] = items.groupby(items["product_id"].map(category))[
            "price"].sum().sort_values(ascending=False)

    done = orders[orders["order_status"] == "delivered"].dropna(
        subset=["order_delivered_customer_date", "order_estimated_delivery_date"])
    if len(done):
        delivered = done["order_delivered_customer_date"]
        late = delivered.dt.normalize() > done["order_estimated_delivery_date"].dt.normalize()
        days = (delivered - done["order_purchase_timestamp"]).dt.total_seconds() / 86400
        out["late_share"], out["delivery_days"] = late.mean(), days.median()
        if t["reviews"] is not None:
            scores = t["reviews"].groupby("order_id")["review_score"].mean()
            review = pd.DataFrame({"score": done["order_id"].map(scores),
                                   "delivery": late.map({True: "Late", False: "On time"})})
            out["review_by_delay"] = review.groupby("delivery")["score"].mean().dropna()
    if t["reviews"] is not None:
        out["scores"] = t["reviews"]["review_score"].value_counts().sort_index()
    return out


def show_olist(t):
    r = olist(t)
    lines = [f"{r['orders']:,} orders (cancelled and unavailable excluded)."]
    if "revenue" in r:
        lines.append(f"Total payment value: {r['revenue']:,.0f}.")
    if "states" in r and len(r["states"]):
        share = r["states"].iloc[0] / r["states"].sum()
        lines.append(f"Top state is {r['states'].index[0]} with {share:.0%} of payment value.")
    if "categories" in r and len(r["categories"]):
        lines.append(f"Top category by item price: {r['categories'].index[0]}.")
    if "late_share" in r:
        lines.append(f"{r['late_share']:.1%} of delivered orders arrived after the estimated "
                     f"date; median delivery took {r['delivery_days']:.1f} days.")
    by_delay = r.get("review_by_delay", pd.Series(dtype=float))
    if {"Late", "On time"} <= set(by_delay.index):
        lines.append(f"Average review score: {by_delay['On time']:.2f} on time vs "
                     f"{by_delay['Late']:.2f} late.")
    text = "\n".join(f"- {line}" for line in lines)
    st.markdown(text)

    charts = [("monthly", "Payment value by month", px.line),
              ("states", "Top 10 states by payment value", px.bar),
              ("categories", "Top 10 categories by item price", px.bar),
              ("review_by_delay", "Review score: on time vs late", px.bar),
              ("scores", "Number of reviews by score", px.bar)]
    for key, title, draw in charts:
        if key in r and len(r[key]):
            data = r[key].head(10) if key in ("states", "categories") else r[key]
            figure = draw(data, title=title)
            figure.update_layout(showlegend=False)
            st.plotly_chart(figure, key=f"f-{key}")
    st.caption("First and last months may be incomplete. A link between late delivery and "
               "low scores is not proof of cause.")
    st.download_button("Download findings", text, "key_findings.txt", key="f-download")


def show_store(sales):
    revenue = sales.groupby("Product")["Revenue"].sum().sort_values(ascending=False)
    monthly = sales.set_index("Date")["Revenue"].resample("MS").sum()
    lines = [f"Total revenue: {sales['Revenue'].sum():,.0f}; profit: {sales['Profit'].sum():,.0f}.",
             f"Top product: {revenue.index[0]} ({revenue.iloc[0] / revenue.sum():.0%} of revenue).",
             f"Best month: {monthly.idxmax():%b %Y}."]
    st.markdown("\n".join(f"- {line}" for line in lines))
    st.plotly_chart(px.bar(revenue.head(10), title="Top products by revenue"), key="f-store")


def render(tables, store_sales):
    st.subheader("Key findings")
    matched = find(tables)
    if matched["orders"] is not None:
        try:
            show_olist(matched)
        except (TypeError, ValueError, AttributeError) as error:
            st.error(f"Could not build findings; check the date and number columns. {error}")
    elif not store_sales.empty:
        st.caption("From saved store data. Upload the Olist files to see Olist findings.")
        show_store(store_sales)
    else:
        st.info("Add sales, or upload the Olist files.")
