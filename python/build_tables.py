"""Builds the tables behind the Power BI report from the Kaggle file.

Usage: python python/build_tables.py data/sales_raw.parquet sales.duckdb
"""
import sys
from pathlib import Path

import duckdb

SQL_FILE = Path(__file__).parent.parent / "sql" / "build_tables.sql"

source, target = sys.argv[1], sys.argv[2]
con = duckdb.connect(target)

# The source stores dates as dd/mm/yyyy text, so the format is stated to avoid swapping day and month.
con.execute(f"""
    create or replace view sales_raw as
    select Warehouse, ProductCode, Quantity, CustomerId, RouteId,
           strptime(Date, '%d/%m/%Y')::date as Date, Total
    from read_parquet('{source}')
""")
con.execute(SQL_FILE.read_text())

for (table,) in con.execute("select table_name from duckdb_tables() order by 1").fetchall():
    rows = con.execute(f"select count(*) from {table}").fetchone()[0]
    print(f"{table:<20}{rows:>12,} rows")
con.close()
