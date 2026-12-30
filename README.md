# Retail Sales & Inventory Dashboard

Streamlit app: product and sales entry, Excel storage, stock tracking, sales analysis auto-detected data model (`model.py`) and a multi-file workflow: cleaning, duplicates, outliers, joins, analysis, export (`pipeline.py`).

## Run
    pip install -r requirements.txt
    streamlit run app.py

Data is saved in `store.xlsx` (sheets: Products, Sales). Keep it closed while the app runs.
The "Load sample data" button creates made-up demo data.

## SQL tab (optional)
Needs a running PostgreSQL server. Set `DATABASE_URL` or paste it in the tab:
`postgresql://postgres:PASSWORD@localhost:5432/postgres`
Data is copied into the `retail_app` schema. Excel stays the main storage.

## Steps in the app
Collect, Clean, Outliers, Model, Join, Transform, SQL, Explore, Visualize, Diagnose, Predict, Segment, Act, Report.

## Layout
Prepare, Analyse and Report. Report > Key findings summarises Olist or store data.
