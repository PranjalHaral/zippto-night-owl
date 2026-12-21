-- Run from repo root; raw files in ./raw
CREATE TABLE raw AS SELECT * FROM read_csv('raw/orders.csv', header=true, types={'created_at':'VARCHAR'});
CREATE TABLE stores AS SELECT * FROM 'raw/stores.csv';
CREATE TABLE exp AS SELECT * FROM 'raw/experiment_assignment.csv';
CREATE TABLE rider_cost AS SELECT * FROM 'raw/cost_rider_by_hour.csv';
-- UTC rows end in Z (all legacy_pos): convert to IST (+5:30). City taken from the store master.
CREATE TABLE typed AS
SELECT r.* EXCLUDE (city), s.city,
 CAST(replace(rtrim(created_at,'Z'),'T',' ') AS TIMESTAMP)
 + CASE WHEN created_at LIKE '%Z' THEN INTERVAL 330 MINUTE ELSE INTERVAL 0 MINUTE END AS ts_ist
FROM raw r JOIN stores s USING (store_id);
-- One row per order_id + status (copies differ in city spelling / time zone)
CREATE TABLE dedup AS SELECT * FROM typed
QUALIFY row_number() OVER (PARTITION BY order_id, status ORDER BY source_system)=1;
CREATE TABLE valid AS SELECT * FROM dedup WHERE NOT is_test;
CREATE TABLE refunds AS SELECT replace(order_id,'-R','') AS order_id, sum(-gmv) AS refund
FROM valid WHERE status='REFUNDED' GROUP BY 1;
-- Refunds are attributed to the parent order's time (refund rows are stamped 6h later)
CREATE TABLE orders AS
SELECT v.order_id, v.customer_id, v.store_id, v.city, v.ts_ist,
 hour(v.ts_ist) AS hr, CASE WHEN hour(v.ts_ist)<4 THEN 'night' ELSE 'day' END AS period,
 v.ts_ist>=TIMESTAMP '2026-09-28' AS since_launch,
 v.gmv, v.discount, v.delivery_fee, coalesce(f.refund,0) AS refund,
 v.delivered_minutes<=v.promised_minutes AS on_time,
 e.experiment_group AS grp,
 CAST(0.22*(v.gmv-v.discount)+v.delivery_fee AS DOUBLE) AS net_revenue,
 CAST(rc.rider_cost_per_order AS DOUBLE) AS rider_cost, CAST(7 AS DOUBLE) AS packaging
FROM valid v LEFT JOIN refunds f USING (order_id) LEFT JOIN exp e USING (customer_id)
JOIN rider_cost rc ON rc.hour=hour(v.ts_ist)
WHERE v.status='DELIVERED';
-- Night store cost: every night-enabled store x every night since launch, including empty ones
CREATE TABLE store_nights AS
SELECT store_id, city, CAST(d AS DATE) AS night, CAST(2300 AS DOUBLE) AS cost
FROM stores, range(TIMESTAMP '2026-09-28', TIMESTAMP '2026-11-23', INTERVAL 1 DAY) t(d)
WHERE night_enabled;
