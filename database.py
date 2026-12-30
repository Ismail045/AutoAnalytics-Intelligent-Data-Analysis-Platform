"""PostgreSQL: copy the store data into its own schema and query it with SQL."""
import os

import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

SCHEMA = "retail_app"  # separate schema, so your other tables are never touched

QUERIES = {
    "Join: revenue and current stock": """
SELECT p.product, p.stock, SUM(s.revenue) AS revenue
FROM products p LEFT JOIN sales s ON s.product = p.product
GROUP BY p.product, p.stock
ORDER BY revenue DESC NULLS LAST""",
    "CTE: products above average revenue": """
WITH totals AS (
    SELECT product, SUM(revenue) AS revenue FROM sales GROUP BY product
)
SELECT * FROM totals
WHERE revenue > (SELECT AVG(revenue) FROM totals)
ORDER BY revenue DESC""",
    "Window: monthly revenue and running total": """
WITH monthly AS (
    SELECT DATE_TRUNC('month', date)::date AS month, SUM(revenue) AS revenue
    FROM sales GROUP BY 1
)
SELECT month, revenue,
       SUM(revenue) OVER (ORDER BY month) AS running_total,
       revenue - LAG(revenue) OVER (ORDER BY month) AS change
FROM monthly ORDER BY month""",
    "Window: rank products within category": """
SELECT category, product, SUM(revenue) AS revenue,
       RANK() OVER (PARTITION BY category ORDER BY SUM(revenue) DESC) AS rank
FROM sales GROUP BY category, product
ORDER BY category, rank""",
}


def connect(url):
    url = url.replace("postgresql://", "postgresql+psycopg://", 1)  # use psycopg 3
    return create_engine(url, connect_args={"options": f"-csearch_path={SCHEMA}"})


def sync(engine, data):
    """Replace the copies of the store tables."""
    with engine.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}"))
        for name, df in data.items():
            copy = df.rename(columns=str.lower)
            copy.to_sql(name.lower(), conn, schema=SCHEMA, if_exists="replace", index=False)


def run_query(engine, sql):
    """One SELECT/WITH statement in a read-only session."""
    sql = sql.strip().rstrip(";").strip()
    if ";" in sql or not sql.lower().startswith(("select", "with")):
        raise ValueError("Only a single SELECT or WITH query is allowed.")
    with engine.connect().execution_options(postgresql_readonly=True) as conn:
        return pd.read_sql(text(sql), conn)


def render(data):
    st.subheader("SQL (PostgreSQL)")
    url = st.text_input("Database URL", os.environ.get("DATABASE_URL", ""), type="password",
                        help="postgresql://postgres:PASSWORD@localhost:5432/postgres")
    if not url:
        st.info("Enter your PostgreSQL database URL.")
        return
    try:
        engine = connect(url)
        if st.button("Copy store data to PostgreSQL"):
            if data["Sales"].empty:
                st.error("Add sales data first.")
            else:
                sync(engine, data)
                st.success("Data copied.")
        choice = st.selectbox("Example query", list(QUERIES))
        sql = st.text_area("SQL", QUERIES[choice].strip(), height=200, key=f"sql-{choice}")
        if st.button("Run query"):
            st.dataframe(run_query(engine, sql), hide_index=True)
    except (SQLAlchemyError, ValueError, ImportError) as error:
        st.error(str(error).split("\n")[0])
