"""Retail Sales & Inventory Dashboard (Streamlit + pandas + Excel)."""
import io
import os
import random
from datetime import date, timedelta

import pandas as pd
import plotly.express as px
import streamlit as st

import database
import pipeline

FILE = "store.xlsx"
COLUMNS = {
    "Products": ["Product", "Category", "Cost", "Price", "Stock"],
    "Sales": ["Date", "Product", "Category", "Quantity", "Revenue", "Profit",
              "CustomerID", "CustomerName"],
}


def load():
    if not os.path.exists(FILE):
        return {name: pd.DataFrame(columns=cols) for name, cols in COLUMNS.items()}
    data = pd.read_excel(FILE, sheet_name=None)
    data["Sales"]["Date"] = pd.to_datetime(data["Sales"]["Date"])
    return data


def to_excel(data, target):
    with pd.ExcelWriter(target, engine="openpyxl") as writer:
        for name, df in data.items():
            df.to_excel(writer, sheet_name=name, index=False)


def append(df, rows):
    new = pd.DataFrame(rows)
    return new if df.empty else pd.concat([df, new], ignore_index=True)


def sale_row(product, qty, day, customer=None, customer_name=None):
    return {"Date": pd.Timestamp(day), "Product": product["Product"],
            "Category": product["Category"], "Quantity": qty,
            "Revenue": qty * product["Price"],
            "Profit": qty * (product["Price"] - product["Cost"]),
            "CustomerID": customer, "CustomerName": customer_name}


def sample_data():
    random.seed(42)
    items = [("Notebook", "Stationery", 30, 50), ("Pen", "Stationery", 5, 10),
             ("Mouse", "Electronics", 250, 399), ("Keyboard", "Electronics", 450, 699),
             ("Bottle", "Home", 90, 150)]
    products = pd.DataFrame(
        [dict(zip(COLUMNS["Products"], (*i, random.randint(5, 60)))) for i in items])
    sales = []
    for _ in range(250):
        product = products.iloc[random.randrange(len(products))]
        qty = random.randint(1, 6)
        day = date.today() - timedelta(days=random.randrange(180))
        number = random.randint(1, 40)
        sales.append(sale_row(product, qty, day, f"C{number:03d}", f"Customer {number}"))
    return {"Products": products, "Sales": pd.DataFrame(sales)}


st.set_page_config(page_title="Retail Dashboard", layout="wide")
st.title("AutoAnalytics: Intelligent Data Analysis Platform")
data = load()
products, sales = data["Products"], data["Sales"]
def dashboard():
    st.subheader("Store dashboard")
    if sales.empty:
        st.info("No sales yet.")
    else:
        revenue, profit = sales["Revenue"].sum(), sales["Profit"].sum()
        a, b, c, d = st.columns(4)
        a.metric("Revenue", f"₹{revenue:,.0f}")
        b.metric("Profit", f"₹{profit:,.0f}")
        c.metric("Margin", f"{profit / revenue:.1%}")
        d.metric("Orders", len(sales))

        monthly = sales.groupby(sales["Date"].dt.strftime("%Y-%m"))[["Revenue", "Profit"]].sum()
        st.plotly_chart(px.line(monthly, markers=True, title="Monthly trend"))
        top = sales.groupby("Product", as_index=False)["Revenue"].sum().sort_values("Revenue")
        st.plotly_chart(px.bar(top, x="Revenue", y="Product", orientation="h",
                               title="Revenue by product"))
        st.plotly_chart(px.pie(sales, names="Category", values="Profit",
                               title="Profit by category"))

        st.subheader("Low stock (below 10)")
        st.dataframe(products[products["Stock"] < 10], hide_index=True)


prepare, analyse, report = st.tabs(["Prepare", "Analyse", "Report"])
with prepare:
    first = list(st.tabs(pipeline.STEPS[:1] + ["View data"] + pipeline.STEPS[1:7]))
view = first.pop(1)
with analyse:
    middle = list(st.tabs(pipeline.STEPS[7:12]))
with report:
    last = list(st.tabs(["Key findings"] + pipeline.STEPS[12:]))
key_findings = last.pop(0)
steps = first + middle + last  # same order as pipeline.STEPS
with steps[0]:
    tab_product, tab_sale = st.tabs(["Add Product", "New Sale"])
    with tab_product:
        with st.form("product", clear_on_submit=True):
            name = st.text_input("Product name").strip().title()
            category = st.text_input("Category").strip().title()
            cost = st.number_input("Cost price", min_value=0.0)
            price = st.number_input("Selling price", min_value=0.0)
            stock = st.number_input("Stock", min_value=0, step=1)
            if st.form_submit_button("Save product"):
                if not name or not category or price <= 0:
                    st.error("Name, category and selling price are required.")
                elif name in products["Product"].values:
                    st.error("This product already exists.")
                else:
                    data["Products"] = append(products, [dict(zip(
                        COLUMNS["Products"], (name, category, cost, price, stock)))])
                    to_excel(data, FILE)
                    st.rerun()
        st.dataframe(products, hide_index=True)
        if products.empty and st.button("Load sample data (demo)"):
            to_excel(sample_data(), FILE)
            st.rerun()

    with tab_sale:
        if products.empty:
            st.info("Add a product first.")
        else:
            with st.form("sale", clear_on_submit=True):
                choice = st.selectbox("Product", products["Product"])
                qty = st.number_input("Quantity", min_value=1, step=1)
                day = st.date_input("Date", max_value=date.today())
                customer = st.text_input("Customer ID (optional)").strip().upper() or None
                customer_name = st.text_input("Customer name (optional)").strip().title() or None
                if st.form_submit_button("Record sale"):
                    i = products.index[products["Product"] == choice][0]
                    if qty > products.at[i, "Stock"]:
                        st.error(f"Only {products.at[i, 'Stock']} left in stock.")
                    else:
                        data["Sales"] = append(sales, [sale_row(products.loc[i], qty, day, customer, customer_name)])
                        products.at[i, "Stock"] -= qty
                        to_excel(data, FILE)
                        st.rerun()

pipeline.render(data, steps, view, key_findings)
with steps[6]:
    database.render(data)
with steps[8]:
    if st.checkbox("Show store dashboard"):
        dashboard()
with steps[13]:
    if not sales.empty and st.button("Prepare Excel report"):
        buffer = io.BytesIO()
        to_excel(data, buffer)
        st.download_button("Download Excel report", buffer.getvalue(), "report.xlsx")
