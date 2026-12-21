-- Q1
SELECT count(*) AS delivered_orders FROM orders;
-- Q2
SELECT city, round(sum(gmv-refund),2) AS net_gmv FROM orders WHERE since_launch GROUP BY 1 ORDER BY 2 DESC;
-- Q3
SELECT round(100.0*avg((period='night')::INT),2) AS night_share_pct FROM orders WHERE since_launch;
-- Q4
SELECT period, round(avg(gmv),2) AS aov FROM orders WHERE since_launch GROUP BY 1 ORDER BY 1 DESC;
-- Q5
SELECT period, round(100.0*avg(on_time::INT),2) AS on_time_pct FROM orders WHERE since_launch GROUP BY 1 ORDER BY 1 DESC;
-- Q6
WITH o AS (SELECT period, count(*) n, sum(net_revenue-rider_cost-packaging) v FROM orders WHERE since_launch GROUP BY 1)
SELECT period, round((v - CASE WHEN period='night' THEN (SELECT sum(cost) FROM store_nights) ELSE 0 END)/n,2) AS cm_per_order FROM o ORDER BY 1 DESC;
-- Q7
WITH o AS (SELECT city, count(*) n, sum(net_revenue-rider_cost-packaging) v FROM orders WHERE since_launch AND period='night' GROUP BY 1),
s AS (SELECT city, sum(cost) c FROM store_nights GROUP BY 1)
SELECT city, round((v-c)/n,2) AS cm_per_night_order FROM o JOIN s USING(city) ORDER BY 2;
-- Q8
WITH c AS (SELECT customer_id, count(*) n FROM orders WHERE since_launch AND period='night' GROUP BY 1)
SELECT round(100.0*avg((n>=2)::INT),2) AS night_repeat_pct FROM c;
-- Q9
SELECT period, round(100.0*sum(refund)/sum(gmv),3) AS refund_rate_pct FROM orders WHERE since_launch GROUP BY 1 ORDER BY 1 DESC;
-- Q10
SELECT (SELECT count(*) FROM typed)-(SELECT count(*) FROM dedup) AS duplicate_rows_removed;
-- Q11
SELECT count(*) AS utc_rows FROM raw WHERE created_at LIKE '%Z';
-- Q12
WITH u AS (SELECT experiment_group g, count(*) users FROM exp GROUP BY 1),
o AS (SELECT grp g, count(*) n FROM orders WHERE since_launch AND period='night' GROUP BY 1),
r AS (SELECT g, users, n, n*1.0/users AS per_user FROM u JOIN o USING(g))
SELECT g, users, n AS night_orders, round(per_user,4) AS per_user,
 round(100*(per_user/(SELECT per_user FROM r WHERE g='control')-1),2) AS lift_pct FROM r ORDER BY g;
