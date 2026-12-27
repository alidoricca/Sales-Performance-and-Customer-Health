"""Recalculates the published figures from the raw Kaggle file and compares them.

It does not use the tables behind the report, except to compare the customer segments
and contact groups with a second calculation.

Usage: python python/verify_figures.py data/sales_raw.parquet sales.duckdb
"""
import sys

import duckdb

source, tables = sys.argv[1], sys.argv[2]
con = duckdb.connect()
con.execute(f"attach '{tables}' as report (read_only)")
con.execute(f"""
    create table s as
    select Warehouse as w, ProductCode as p, CustomerId as c, Warehouse || '-' || RouteId as r, RouteId, ZipCode,
           Quantity as q, Total as t, strptime(Date, '%d/%m/%Y')::date as d,
           (year(d) - 2024) * 12 + month(d) - 5 as m      -- 1 = June 2024, 13 = June 2025
    from read_parquet('{source}')
""")

# One row per customer, with the main route of June 2024 and whether that route still sells.
con.execute("""
    create table cust as
    with base as (
        select c, sum(t) as total, sum(t) filter (m = 1) as june24, sum(t) filter (m = 13) as june25,
               count(*) filter (m = 1) > 0 as in24, count(*) filter (m = 13) > 0 as in25,
               coalesce(sum(t) filter (m <= 6), 0) / 6 as before, coalesce(sum(t) filter (m >= 11), 0) / 3 as now,
               date '2025-06-30' - max(d) as days, count(distinct d) as buying_days
        from s group by c),
    main as (
        select c, r, w from (select c, r, w, row_number() over (partition by c order by sum(t) desc, r) as k
                             from s where m = 1 group by c, r, w) where k = 1),
    route as (select r, bool_or(m = 13) as open from s group by r),
    warehouse as (select w, bool_or(m = 13) as open from s group by w)
    select base.*, main.r, main.w,
           case when not in24 then null when not warehouse.open then 'warehouse' when not route.open then 'route' else 'running' end as status
    from base left join main using (c) left join route on route.r = main.r left join warehouse on warehouse.w = main.w
""")
con.execute("""
    create table contact as
    select *, case when in24 and not in25 and status = 'running' then 'Call back'
                   when in24 and not in25 then 'Assign a route'
                   when in24 and before >= 100 and now < before / 2 then 'Win back spend'
                   else 'Other' end as action
    from cust
""")
con.execute("""
    create table product as
    select p, coalesce(sum(t) filter (m = 1), 0) as t0, coalesce(sum(t) filter (m = 13), 0) as t1,
           sum(q) filter (m = 1) as q0, sum(q) filter (m = 13) as q1, sum(t) as total
    from s group by p
""")
con.execute("""
    create table route as
    select r, w, coalesce(sum(t) filter (m = 1), 0) as t0, coalesce(sum(t) filter (m = 13), 0) as t1,
           count(*) filter (m = 1) > 0 as in24, count(*) filter (m = 13) > 0 as in25, max(d) as last
    from s group by r, w
""")

CHECKS = [
    ("Scope", [
        ("Sales lines", 29387718, "select count(*) from s"),
        ("Revenue, all 13 months", 154062700, "select sum(t) from s"),
        ("Units, all 13 months", 154576576, "select sum(q) from s"),
        ("Customers", 59066, "select count(distinct c) from s"),
        ("Products", 127, "select count(distinct p) from s"),
        ("Warehouses", 34, "select count(distinct w) from s"),
        ("Routes", 708, "select count(distinct r) from s"),
        ("Selling days", 334, "select count(distinct d) from s"),
        ("Zero-revenue lines", 200422, "select count(*) from s where t = 0"),
        ("Negative lines", 0, "select count(*) from s where t < 0 or q < 0"),
        ("Exact repeated lines", 107363, "select sum(k - 1) from (select count(*) as k from s group by w, p, c, r, ZipCode, q, t, d having count(*) > 1)"),
        ("Missing postal codes", 22805, "select count(*) from s where ZipCode is null"),
        ("Empty postal codes", 17861, "select count(*) from s where trim(ZipCode) = ''"),
        ("Route codes", 71, "select count(distinct RouteId) from s"),
        ("Route codes used by several warehouses", 68, "select count(*) from (select RouteId from s group by 1 having count(distinct w) > 1)"),
        ("Customers buying from two or more warehouses", 3635, "select count(*) from (select c from s group by 1 having count(distinct w) > 1)"),
    ]),
    ("June 2025 against June 2024", [
        ("Revenue, June 2024 (M)", 12.32, "select sum(t) / 1e6 from s where m = 1"),
        ("Revenue, June 2025 (M)", 10.70, "select sum(t) / 1e6 from s where m = 13"),
        ("Revenue difference (M)", -1.62, "select (sum(t) filter (m = 13) - sum(t) filter (m = 1)) / 1e6 from s"),
        ("Revenue change %", -13.2, "select 100 * (sum(t) filter (m = 13) / sum(t) filter (m = 1) - 1) from s"),
        ("Customers, June 2024", 54548, "select count(distinct c) from s where m = 1"),
        ("Customers, June 2025", 45738, "select count(distinct c) from s where m = 13"),
        ("Customer change %", -16.2, "select 100 * (count(distinct c) filter (m = 13) / count(distinct c) filter (m = 1) - 1) from s"),
        ("Units, June 2024 (M)", 12.73, "select sum(q) / 1e6 from s where m = 1"),
        ("Units, June 2025 (M)", 10.21, "select sum(q) / 1e6 from s where m = 13"),
        ("Units change %", -19.8, "select 100 * (sum(q) filter (m = 13) / sum(q) filter (m = 1) - 1) from s"),
        ("Price of the same products, change %", 6.8, "select 100 * (sum(t1) / sum(q1 * t0 / q0) - 1) from product where q0 > 0 and q1 > 0"),
        ("Revenue per customer, June 2025", 233.93, "select sum(june25) / count(*) from cust where in25"),
        ("Revenue per customer, change %", 3.6, "select 100 * ((sum(june25) / count(*) filter (in25)) / (sum(june24) / count(*) filter (in24)) - 1) from cust"),
    ]),
    ("Customers", [
        ("Stopped buying", 11512, "select count(*) from cust where in24 and not in25"),
        ("Stopped, % of June 2024 customers", 21, "select 100 * avg((not in25)::int) from cust where in24"),
        ("Stayed", 43036, "select count(*) from cust where in24 and in25"),
        ("New or returning", 2702, "select count(*) from cust where in25 and not in24"),
        ("Revenue of customers who stopped (M)", 1.23, "select sum(june24) / 1e6 from cust where in24 and not in25"),
        ("  where the route or warehouse closed (M)", 0.49, "select sum(june24) / 1e6 from cust where in24 and not in25 and status <> 'running'"),
        ("  where the route still runs (M)", 0.74, "select sum(june24) / 1e6 from cust where in24 and not in25 and status = 'running'"),
        ("Customers who stayed, change (M)", -0.82, "select sum(june25 - june24) / 1e6 from cust where in24 and in25"),
        ("Customers who stayed, change %", -7.4, "select 100 * (sum(june25) / sum(june24) - 1) from cust where in24 and in25"),
        ("New or returning (M)", 0.42, "select sum(june25) / 1e6 from cust where in25 and not in24"),
        ("Stopped where the route or warehouse closed", 6003, "select count(*) from cust where in24 and not in25 and status <> 'running'"),
        ("  share of all who stopped %", 52, "select 100 * avg((status <> 'running')::int) from cust where in24 and not in25"),
        ("Stop rate, route or warehouse closed %", 54.2, "select 100 * avg((not in25)::int) from cust where status <> 'running'"),
        ("Stop rate, warehouse closed %", 64.4, "select 100 * avg((not in25)::int) from cust where status = 'warehouse'"),
        ("Stop rate, route stopped %", 49.8, "select 100 * avg((not in25)::int) from cust where status = 'route'"),
        ("Stop rate, route still runs %", 12.7, "select 100 * avg((not in25)::int) from cust where status = 'running'"),
        ("June 2024 spend of those who stopped", 107, "select avg(june24) from cust where in24 and not in25"),
        ("June 2024 spend of those who stayed", 258, "select avg(june24) from cust where in24 and in25"),
        ("No purchase for over 90 days", 10002, "select count(*) from cust where days > 90"),
        ("  their share of revenue %", 3.4, "select 100 * sum(total) filter (days > 90) / sum(total) from cust"),
        ("Bought in the last week %", 71, "select 100 * avg((days <= 7)::int) from cust"),
        ("Top 10% of customers, share of revenue %", 42.1, "select 100 * sum(total) filter (k <= 5907) / sum(total) from (select total, row_number() over (order by total desc) as k from cust)"),
    ]),
    ("Warehouses and routes", [
        ("Routes selling, June 2024", 648, "select count(*) from route where in24"),
        ("Routes selling, June 2025", 590, "select count(*) from route where in25"),
        ("Routes stopped", 112, "select count(*) from route where in24 and not in25"),
        ("  their June 2024 revenue (M)", 1.23, "select sum(t0) / 1e6 from route where in24 and not in25"),
        ("  their June 2024 customers", 11117, "select sum(n) from (select count(distinct c) as n from s join route using (r) where m = 1 and in24 and not in25 group by r)"),
        ("  customers in their last 14 days", 9705, "select sum(n) from (select count(distinct c) as n from s join route using (r) where in24 and not in25 and d > last - 14 group by r)"),
        ("New routes", 54, "select count(*) from route where in25 and not in24"),
        ("  their June 2025 revenue (M)", 0.65, "select sum(t1) / 1e6 from route where in25 and not in24"),
        ("Warehouses closed", 3, "select count(*) from (select w from s group by w having max(m) < 13)"),
        ("  their June 2024 revenue (K)", 353, "select sum(t) / 1e3 from s where m = 1 and w in ('W027', 'W028', 'W031')"),
        ("W027 last sale, 7 Dec 2024 (yyyymmdd)", 20241207, "select strftime(max(d), '%Y%m%d')::int from s where w = 'W027'"),
        ("W031 last sale, 7 Dec 2024 (yyyymmdd)", 20241207, "select strftime(max(d), '%Y%m%d')::int from s where w = 'W031'"),
        ("W028 last sale, 15 Feb 2025 (yyyymmdd)", 20250215, "select strftime(max(d), '%Y%m%d')::int from s where w = 'W028'"),
        ("Warehouses that sold less", 29, "select count(*) from (select sum(t1) - sum(t0) as g from route group by w) where g < 0"),
        ("W002 change (K)", -298, "select sum(t1 - t0) / 1e3 from route where w = 'W002'"),
        ("W025 change (K)", 151, "select sum(t1 - t0) / 1e3 from route where w = 'W025'"),
        ("Top 3 warehouses, share of revenue %", 40.9, "select 100 * sum(t) / (select sum(t) from s) from (select sum(t) as t from s group by w order by 1 desc limit 3)"),
        ("W028 customers, June 2024", 1535, "select count(distinct c) from s where w = 'W028' and m = 1"),
        ("  now buying mainly from W025", 1053, "select count(*) from (select distinct c from s where w = 'W028' and m = 1) join (select c, arg_max(w, v) as w from (select c, w, sum(t) as v from s where m = 13 group by c, w) group by c) using (c) where w = 'W025'"),
        ("W008 customers who stopped", 2093, "select count(*) from cust where w = 'W008' and not in25"),
        ("  on a closed route", 1488, "select count(*) from cust where w = 'W008' and not in25 and status = 'route'"),
        ("W031 customers who lost a route", 985, "select count(*) from cust where w = 'W031' and not in25 and status <> 'running'"),
        ("W027 customers who lost a route", 690, "select count(*) from cust where w = 'W027' and not in25 and status <> 'running'"),
        ("W008 routes, June 2024", 27, "select count(*) from route where w = 'W008' and in24"),
        ("  stopped", 9, "select count(*) from route where w = 'W008' and in24 and not in25"),
    ]),
    ("Products", [
        ("Products that make 80% of revenue", 18, "select count(*) from (select sum(total) over (order by total desc) / sum(total) over () as x from product) where x <= 0.8"),
        ("  their share %", 80, "select 100 * max(x) from (select sum(total) over (order by total desc) / sum(total) over () as x from product) where x <= 0.8"),
        ("Top 10 products, share of revenue %", 65.0, "select 100 * sum(total) / (select sum(total) from product) from (select total from product order by total desc limit 10)"),
        ("0000 alone (M)", -0.66, "select (t1 - t0) / 1e6 from product where p = '0000'"),
        ("0037 alone (M)", -0.41, "select (t1 - t0) / 1e6 from product where p = '0037'"),
        ("0000 with 0116 (K)", -218, "select sum(t1 - t0) / 1e3 from product where p in ('0000', '0116')"),
        ("0037 with 0114 (M)", -0.13, "select sum(t1 - t0) / 1e6 from product where p in ('0037', '0114')"),
        ("0008 (K)", -286, "select (t1 - t0) / 1e3 from product where p = '0008'"),
        ("0009 (K)", -235, "select (t1 - t0) / 1e3 from product where p = '0009'"),
        ("0013 (K)", -215, "select (t1 - t0) / 1e3 from product where p = '0013'"),
        ("0015 (K)", -201, "select (t1 - t0) / 1e3 from product where p = '0015'"),
    ] + [
        (f"{old} buyers of March who moved to {new} %", share,
         f"select 100 * count(n.c) / count(*) from (select distinct c from s where p = '{old}' and m = 10) join (select distinct c from s where m = 13) using (c) left join (select distinct c from s where p = '{new}' and m = 13) n using (c)")
        for old, new, share in [("0000", "0116", 79), ("0037", "0114", 69), ("0014", "0115", 62)]
    ]),
    ("Decisions", [
        ("Customers to contact", 14763, "select count(*) from contact where action <> 'Other'"),
        ("  monthly revenue lost (M)", 1.67, "select sum(before - now) / 1e6 from contact where action <> 'Other'"),
        ("Assign a route: customers", 6003, "select count(*) from contact where action = 'Assign a route'"),
        ("  monthly revenue lost (K)", 447, "select sum(before - now) / 1e3 from contact where action = 'Assign a route'"),
        ("Call back: customers", 5509, "select count(*) from contact where action = 'Call back'"),
        ("  monthly revenue lost (K)", 533, "select sum(before - now) / 1e3 from contact where action = 'Call back'"),
        ("Win back spend: customers", 3251, "select count(*) from contact where action = 'Win back spend'"),
        ("  monthly revenue lost (K)", 693, "select sum(before - now) / 1e3 from contact where action = 'Win back spend'"),
        ("100 largest call back customers, a month (K)", 111, "select sum(before) / 1e3 from (select before from contact where action = 'Call back' order by before desc limit 100)"),
    ]),
    ("Report tables against this calculation (rows that differ)", [
        ("Contact group", 0, "select count(*) from contact full join report.dim_customer d on d.CustomerId = c where action is distinct from ActionGroup"),
        ("Main route", 0, "select count(*) from contact full join report.dim_customer d on d.CustomerId = c where contact.r is distinct from MainRoute"),
        ("Days since purchase, buying days", 0, "select count(*) from contact full join report.dim_customer d on d.CustomerId = c where days is distinct from DaysSince or buying_days is distinct from BuyingDays"),
        ("Core customers, share %", 39.5, "select 100 * avg((Segment in ('Champions', 'Loyal Customers'))::int) from report.dim_customer"),
        ("Core customers, share of revenue %", 69.6, "select 100 * sum(Revenue) filter (Segment in ('Champions', 'Loyal Customers')) / sum(Revenue) from report.dim_customer"),
    ]),
]

failed = total = 0
for section, checks in CHECKS:
    print(f"\n{section}")
    for name, published, query in checks:
        value = float(con.execute(query).fetchone()[0])
        decimals = len(str(published).split(".")[1]) if isinstance(published, float) else 0
        ok = abs(value - published) <= 0.5 * 10 ** -decimals + 1e-9
        total, failed = total + 1, failed + (not ok)
        print(f"  {'ok  ' if ok else 'FAIL'} {name:<48}{published:>14} {value:>18.4f}")
print(f"\n{total - failed} of {total} figures match")
sys.exit(failed > 0)
