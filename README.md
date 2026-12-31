# AutoAnalytics: Intelligent Data Analysis Platform

A Streamlit app that takes data through the analysis process, from entry or upload to findings and export. It includes a small retail sales and inventory system and also works with your own Excel or CSV files.

## Features

**Prepare**
- Product and sales entry with stock tracking, saved to Excel
- Upload of multiple Excel or CSV files
- Cleaning: text trimming, type and date detection, duplicates, missing values
- Outlier detection (IQR): report, remove or cap
- Data model: automatic and manual relationships with a diagram
- Joins, and combining files that have the same columns
- Type conversion, feature engineering, encoding, scaling and binning
- SQL queries on PostgreSQL (joins, CTEs, window functions)

**Analyse**
- KPIs, filters and a chart builder
- Date-wise charts from hourly to yearly
- Descriptive and diagnostic analysis
- Time series trend, moving average and a basic linear forecast
- Pareto (80/20), cohort retention and RFM segmentation

**Report**
- Key findings for store data or the Olist e-commerce dataset
- Rule-based recommendations and a plain-language summary
- Excel export

## Tech stack
Python, pandas, NumPy, Streamlit, Plotly, openpyxl, PostgreSQL, SQLAlchemy, psycopg

## Run locally

```bash
git clone https://github.com/Ismail045/AutoAnalytics-Intelligent-Data-Analysis-Platform.git
cd AutoAnalytics-Intelligent-Data-Analysis-Platform
pip install -r requirements.txt
streamlit run app.py
```

In the app, open **Prepare > 1. Collect** and click **Load sample data (demo)** to try it with made-up data.

Store data is saved in `store.xlsx`. Keep that file closed while the app runs.

### SQL tab (optional)
Needs a running PostgreSQL server. Set `DATABASE_URL` or paste the URL in the tab:

```
postgresql://postgres:PASSWORD@localhost:5432/postgres
```

The store data is copied into the `retail_app` schema.

## Project structure

| File | Purpose |
|---|---|
| `app.py` | Entry point, layout, data entry and store dashboard |
| `pipeline.py` | Cleaning, outliers, joins, exploration and export |
| `model.py` | File reading, keys and relationships |
| `dataview.py` | Table browser and two-table charts |
| `transform.py` | Type conversion and feature engineering |
| `dates.py` | Date parsing |
| `chartbuilder.py` | Custom charts |
| `insights.py` | Descriptive, diagnostic and prescriptive analysis |
| `advanced.py` | Pareto, cohort, RFM and summary |
| `findings.py` | Key findings |
| `database.py` | PostgreSQL |

## Limitations
- The forecast is a straight-line trend and does not model seasonality.
- Recommendations come from simple rules, not a trained model.
- Manual relationships are not saved after the page is refreshed.
- Very large files may be slow or run out of memory.

## Author
**Khan Mo Ismail Ashraf**  
BSc Data Science  
GitHub: [Ismail045](https://github.com/Ismail045)
