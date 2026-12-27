-- Builds the tables behind the Sales Performance dashboard from sales_raw.parquet.
-- Run with DuckDB. Source columns: Warehouse, ProductCode, Quantity, CustomerId, RouteId, Date, Total.

create or replace table sales as
select Warehouse, ProductCode, Quantity, CustomerId, Warehouse || '-' || RouteId as RouteKey, Date,
       Total, (year(Date) - 2024) * 12 + month(Date) - 5 as MonthNo        -- 1 = June 2024, 13 = June 2025
from sales_raw;

-- Routes: a route has stopped when it traded in June 2024 but not in June 2025.
create or replace table dim_route as
select RouteKey, any_value(Warehouse) as Warehouse, min(Date) as FirstSale, max(Date) as LastSale,
       sum(Total) filter (MonthNo = 1) as RevenueJune2024, sum(Total) filter (MonthNo = 13) as RevenueJune2025,
       count(distinct CustomerId) filter (MonthNo = 1) as CustomersJune2024,
       case when count(*) filter (MonthNo = 1) > 0 and count(*) filter (MonthNo = 13) > 0 then 'Running both years'
            when count(*) filter (MonthNo = 1) > 0 then 'Stopped'
            when count(*) filter (MonthNo = 13) > 0 then 'New'
            else 'Neither June' end as RouteStatus
from sales group by RouteKey;

-- Customers still buying in the last 14 days of each stopped route.
create or replace table route_last_days as
select r.RouteKey, count(distinct s.CustomerId) as CustomersLast14Days
from dim_route r join sales s on s.RouteKey = r.RouteKey and s.Date > r.LastSale - 14
where r.RouteStatus = 'Stopped' group by r.RouteKey;

create or replace table dim_warehouse as
select Warehouse, max(Date) as LastSale,
       case when max(Date) >= date '2025-06-01' then 'Trading' else 'Closed' end as WarehouseStatus
from sales group by Warehouse;

-- Each customer's main route in June 2024 is the one with the most revenue that month.
create or replace table main_route as
select CustomerId, RouteKey, Warehouse from (
  select *, row_number() over (partition by CustomerId order by Revenue desc, RouteKey) as Position
  from (select CustomerId, RouteKey, Warehouse, sum(Total) as Revenue from sales where MonthNo = 1 group by all))
where Position = 1;

create or replace table home_warehouse as
select CustomerId, Warehouse from (
  select *, row_number() over (partition by CustomerId order by Revenue desc, Warehouse) as Position
  from (select CustomerId, Warehouse, sum(Total) as Revenue from sales group by all))
where Position = 1;

-- Recency uses calendar bands, because ranking days since last purchase splits customers by delivery weekday.
-- Frequency keeps the original five groups of buying days.
create or replace table dim_customer as
with activity as (
  select CustomerId, max(Date) as LastPurchase, count(distinct Date) as BuyingDays, sum(Total) as Revenue,
         coalesce(sum(Total) filter (MonthNo = 1), 0) as RevenueJune2024, count(*) filter (MonthNo = 1) as Lines2024,
         count(*) filter (MonthNo = 13) as Lines2025, max(MonthNo) as LastMonthNo,
         coalesce(sum(Total) filter (MonthNo between 1 and 6), 0) / 6 as AverageMonthBefore,
         coalesce(sum(Total) filter (MonthNo between 11 and 13), 0) / 3 as AverageMonthNow
  from sales group by CustomerId),
scored as (
  select *, date_diff('day', LastPurchase, date '2025-06-30') as DaysSince,
    case when DaysSince <= 7 then 5 when DaysSince <= 14 then 4 when DaysSince <= 30 then 3 when DaysSince <= 90 then 2 else 1 end as R,
    case when BuyingDays <= 65 then 1 when BuyingDays <= 107 then 2 when BuyingDays <= 156 then 3 when BuyingDays <= 167 then 4 else 5 end as F
  from activity),
segments as (
  select *, case
    when R = 1 and F = 1 then 'Lost'
    when (R = 1 and F <= 3) or (R = 2 and F <= 2) then 'Hibernating'
    when R = 2 and F = 5 then 'Can''t Lose Them'
    when R <= 2 then 'At Risk'
    when R = 3 and F <= 2 then 'About to Sleep'
    when R = 3 and F = 3 then 'Need Attention'
    when R = 4 and F <= 2 then 'Promising'
    when R = 5 and F = 1 then 'New Customers'
    when R = 5 and F <= 3 then 'Potential Loyalist'
    when (R = 5) or (R = 4 and F = 5) then 'Champions'
    else 'Loyal Customers' end as Segment from scored)
select s.*, h.Warehouse as HomeWarehouse, m.RouteKey as MainRoute,
  case when s.Lines2024 = 0 then 'Not a customer in June 2024'
       when w.WarehouseStatus = 'Closed' then 'Warehouse closed'
       when r.RouteStatus = 'Stopped' then 'Route stopped'
       else 'Route still running' end as RouteStatus,
  case when s.Lines2024 = 0 then 'Other'
       when s.Lines2025 = 0 and w.WarehouseStatus <> 'Closed' and r.RouteStatus <> 'Stopped' then 'Call back'
       when s.Lines2025 = 0 then 'Assign a route'
       when s.AverageMonthBefore >= 100 and s.AverageMonthNow < s.AverageMonthBefore / 2 then 'Win back spend'
       else 'Other' end as ActionGroup
from segments s join home_warehouse h using (CustomerId)
left join main_route m using (CustomerId) left join dim_route r on r.RouteKey = m.RouteKey
left join dim_warehouse w on w.Warehouse = m.Warehouse;

create or replace table fact_customer as
select CustomerId, Warehouse, MonthNo, sum(Total) as Revenue from sales group by all;

create or replace table fact_product as
select ProductCode, Warehouse, MonthNo, sum(Total) as Revenue, sum(Quantity) as Units from sales group by all;

create or replace table fact_route as
select RouteKey, MonthNo, sum(Total) as Revenue from sales group by all;

-- Weekly sales of the products that were swapped, first full week of 2025 to the last full week.
create or replace table fact_swap_week as
select date_trunc('week', Date)::date as WeekStart, ProductCode, Warehouse, sum(Total) as Revenue
from sales where ProductCode in ('0000','0116','0037','0114','0014','0115')
  and Date between date '2025-01-06' and date '2025-06-29' group by all;
