# Sales Performance and Customer Health Analysis

### Why did revenue fall 13.2% in a year, and what should each department do first?

**Author:** Ricca Mae Alido\
**Tools:** Excel, Python, SQL (DuckDB), Power BI, DAX\
**Dataset:** Real Anonymized Sales Dataset, Kaggle (danielperez067178)\
**Period:** 1 June 2024 to 30 June 2025\
**Size:** 29.4 million sales lines, 59,066 customers, 127 products, 34 warehouses, 708 routes

[![Watch the 88-second video](images/video-poster.jpg)](video/sales-performance-video.mp4)

*Select the picture for an 88-second video of the main findings and decisions.*

| Folder | What is inside |
|---|---|
| [`report/`](report) | The full write-up (PDF, 13 pages) |
| [`sql/`](sql) | Builds the tables behind the report |
| [`python/`](python) | Runs the SQL, and recalculates 104 published figures from the raw file |
| [`powerbi/`](powerbi) | The [Power BI report](powerbi/Sales-Performance-Dashboard.pbix) with its summary data, and its 128 DAX measures |
| [`images/`](images) | Pictures of the seven report pages |
| [`video/`](video) | The video and its captions |

![Executive Overview page](images/1-executive-overview.jpg)

## Business problem

June 2025 brought in 1.62M less than June 2024. This project shows where that revenue went, which customers and routes are behind it, and the one decision each department needs to make. It is written for a CEO and the heads of operations, sales, product and finance.

## Key findings

| June 2025 against June 2024 | June 2024 | June 2025 | Change |
|---|---:|---:|---:|
| Revenue | 12.32M | 10.70M | -13.2% |
| Customers who bought | 54,548 | 45,738 | -16.2% |
| Units sold | 12.73M | 10.21M | -19.8% |
| Price of the same products | | | +6.8% |

1. **Customers left, and those who stayed spent less.** The 11,512 customers who stopped took 1.23M with them. Those who stayed spent 0.82M less. New and returning customers added only 0.42M.
2. **Half of the lost customers were on a route or in a warehouse that closed.** Where that happened, 54% of customers stopped buying. Where the route still runs, 13% did.
3. **Routes stopped while most of their customers were still buying.** 3 of 34 warehouses closed, and 112 of 648 delivery routes stopped. 39 of those routes ran from the closed warehouses, and 73 from warehouses that are still open. In their last 14 days, the 112 routes still served 9,705 customers, against 11,117 in June 2024.
4. **Volume fell while prices rose.** Units are down 19.8%, and the same products cost 6.8% more.
5. **The two largest product losses were mostly replacements.** Products 0116 and 0114 took over from 0000 and 0037. After matching them, the losses shrink from 0.66M to 0.22M and from 0.41M to 0.13M.
6. **A small core carries the business.** 39.5% of customers bring in 69.6% of revenue, and 18 of 127 products make 80% of it.

![Customer Health page](images/2-customer-health.jpg)

![Warehouses and Routes page](images/3-warehouses-and-routes.jpg)

![Products and Pricing page](images/4-products-and-pricing.jpg)

## Decisions needed

14,763 customers now spend 1.67M less a month than before. The amounts compare average monthly revenue in April to June 2025 with June to November 2024. They are past losses, not a forecast of what can be won back.

| Department | Decision | Evidence | First step |
|---|---|---|---|
| Operations | Give customers of closed routes a new route, or confirm they were dropped on purpose | 6,003 customers, 447K less a month | Review the stopped routes, starting with W008, W031 and W027 |
| Sales | Assign owners to customers who stopped or cut back | 5,509 stopped although their route still runs (533K less a month). 3,251 still buy but spend less than half (693K less a month) | Call the 100 largest customers who stopped. They spent 111K a month |
| Product and pricing | Decide whether recent price increases should stay | Units -19.8%, prices +6.8% | Compare volume before and after each price change, starting with products 0013, 0009, 0012 and 0018 |
| Finance and data | Set targets on like-for-like sales, not on single products | Three replaced products and one warehouse takeover make single lines misleading | Confirm the replacements and the move from W028 to W025 |

![Customers to Contact page](images/5-customers-to-contact.jpg)

![Decisions Needed page](images/6-decisions-needed.jpg)

## How it was built

1. **Excel.** A first customer (RFM) and product (ABC) analysis on five warehouses. It was correct for its data, but covered only 9% of the sales lines.
2. **Python and SQL.** The analysis was rebuilt on all 29.4 million lines with DuckDB. It adds the status of every route and links each lost customer to what happened to their route.
3. **Power BI.** A seven-page report on a star schema, with 16 tables and 128 DAX measures.

A review of the first findings changed several of them. For example, three products first seemed to explain 84% of the drop, until two of them turned out to have been mostly replaced by new product codes. Section 4.5 of the write-up lists every correction.

## Checks

- The main figures in this README and the write-up are recalculated from the raw file by [`python/verify_figures.py`](python/verify_figures.py). All 104 match.
- The contact group, main route and days since purchase of all 59,066 customers match a second calculation.

![Notes and Checks page](images/7-notes-and-checks.jpg)

## Limits

- The data shows what changed, not why. A closed route, a lost contract and a gap in the data would look the same.
- June is the only month in both years, so a trend can't be separated from the season.
- The source has no costs, no order ID and no stated currency.
- 107,363 lines (0.4%) repeat another line exactly. With no order ID they could be real purchases, so they are kept. Without them, revenue is down 13.3%.
- No sales are recorded on 29 and 30 August 2024.
- A customer counted on two stopped routes appears twice in the 9,705. There are 9,704 different customers.

## Run it yourself

The dataset page showed no licence when it was checked, so the raw file is not included here. The Power BI report opens without it, because it holds its own summary tables.

1. Download the Real Anonymized Sales Dataset from Kaggle and save the file as `data/sales_raw.parquet`.
2. Run:

```bash
pip install -r requirements.txt
python python/build_tables.py data/sales_raw.parquet sales.duckdb
python python/verify_figures.py data/sales_raw.parquet sales.duckdb
```

*The review, the final report and the checks were done with Claude's assistance.*
