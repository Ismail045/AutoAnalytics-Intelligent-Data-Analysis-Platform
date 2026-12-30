"""Auto-detect column roles, keys and relationships between tables."""
import pandas as pd
from pandas.api import types


def read_files(files):
    """One table per CSV file or Excel sheet, with unique names."""
    tables = {}
    for file in files:
        stem = file.name.rsplit(".", 1)[0]
        if file.name.lower().endswith(".csv"):
            sheets = {stem: pd.read_csv(file)}
        else:
            book = pd.read_excel(file, sheet_name=None)
            sheets = {stem if len(book) == 1 else f"{stem} - {k}": v for k, v in book.items()}
        for name, df in sheets.items():
            unique, n = name, 2
            while unique in tables:
                unique, n = f"{name} ({n})", n + 1
            tables[unique] = df
    return tables


def column_type(s):
    if types.is_datetime64_any_dtype(s):
        return "date"
    if types.is_bool_dtype(s):
        return "boolean"
    if types.is_integer_dtype(s):
        return "integer"
    if types.is_numeric_dtype(s):
        return "decimal"
    return "text"


def is_key(s):
    return (len(s) > 0 and s.notna().all() and s.is_unique
            and column_type(s) in ("text", "integer"))


def profile(tables):
    return pd.DataFrame(
        [{"Table": t, "Column": c, "Type": column_type(df[c]),
          "Unique": df[c].nunique(), "Missing": int(df[c].isna().sum()),
          "Possible key": is_key(df[c])}
         for t, df in tables.items() for c in df.columns])


def relationships(tables):
    """Many-to-one links: same column name, unique on one side, 95%+ values match."""
    clean = lambda name: str(name).lower().replace("_", "").replace(" ", "")
    found = []
    for one, dim in tables.items():
        for key in dim.columns:
            if not is_key(dim[key]):
                continue
            for many, fact in tables.items():
                if many == one:
                    continue
                for col in fact.columns:
                    values = fact[col].dropna()
                    if clean(col) != clean(key) or values.empty:
                        continue
                    match = values.isin(dim[key]).mean()
                    if match >= 0.95:
                        found.append({"From (many)": many, "Column": col,
                                      "To (one)": one, "Key": key,
                                      "Match %": round(match * 100, 1)})
    return pd.DataFrame(one_direction(found))


def one_direction(links):
    """A one-to-one pair is found twice. Keep the link pointing to the table
    named after the key (customer_id -> customers)."""
    def named_after_key(link):
        stem = str(link["Key"]).lower().removesuffix("id").rstrip("_ ")
        return bool(stem) and stem in link["To (one)"].lower()

    kept = {}
    for link in links:
        pair = (frozenset([link["From (many)"], link["To (one)"]]),
                str(link["Key"]).lower())
        if pair not in kept or (named_after_key(link) and not named_after_key(kept[pair])):
            kept[pair] = link
    return list(kept.values())


def diagram(tables, links):
    q = lambda x: '"' + str(x).replace("\\", "").replace('"', "'") + '"'
    facts = set(links["From (many)"]) if not links.empty else set()
    dims = set(links["To (one)"]) if not links.empty else set()
    lines = ["digraph { rankdir=LR; node [shape=box, style=filled, fillcolor=white];"]
    for name in tables:
        role = "Fact" if name in facts else "Dimension" if name in dims else "Unlinked"
        lines.append(f"{q(name)} [label={q(f'{name} ({role})')}];")
    for row in links.to_dict("records"):
        lines.append(f"{q(row['From (many)'])} -> {q(row['To (one)'])} "
                     f"[label={q(row['Column'])}];")
    return "\n".join(lines) + "}"
