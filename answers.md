# Answer table

## 1. Delivered orders
**316,981**

```sql
SELECT count(*) AS delivered_orders FROM orders;
```

## 2. Net GMV by city
**Bengaluru 3,21,23,772; Mumbai 2,91,64,027; Gurugram 1,70,17,373; Hyderabad 1,68,15,853 (Rs)**

```sql
SELECT city, round(sum(gmv-refund),2) AS net_gmv FROM orders WHERE since_launch GROUP BY 1 ORDER BY 2 DESC;
```

## 3. Night share
**16.89%**

```sql
SELECT round(100.0*avg((period='night')::INT),2) AS night_share_pct FROM orders WHERE since_launch;
```

## 4. AOV
**Night Rs 475.08; day Rs 575.30**

```sql
SELECT period, round(avg(gmv),2) AS aov FROM orders WHERE since_launch GROUP BY 1 ORDER BY 1 DESC;
```

## 5. On-time %
**Night 80.31%; day 66.58%**

```sql
SELECT period, round(100.0*avg(on_time::INT),2) AS on_time_pct FROM orders WHERE since_launch GROUP BY 1 ORDER BY 1 DESC;
```

## 6. Margin per order
**Night Rs -21.52; day Rs 97.17**

```sql
WITH o AS (SELECT period, count(*) n, sum(net_revenue-rider_cost-packaging) v FROM orders WHERE since_launch GROUP BY 1)
SELECT period, round((v - CASE WHEN period='night' THEN (SELECT sum(cost) FROM store_nights) ELSE 0 END)/n,2) AS cm_per_order FROM o ORDER BY 1 DESC;
```

## 7. Worst city per night order
**Hyderabad (Rs -52.14)**

```sql
WITH o AS (SELECT city, count(*) n, sum(net_revenue-rider_cost-packaging) v FROM orders WHERE since_launch AND period='night' GROUP BY 1),
s AS (SELECT city, sum(cost) c FROM store_nights GROUP BY 1)
SELECT city, round((v-c)/n,2) AS cm_per_night_order FROM o JOIN s USING(city) ORDER BY 2;
```

## 8. Night repeat rate
**85.72%**

```sql
WITH c AS (SELECT customer_id, count(*) n FROM orders WHERE since_launch AND period='night' GROUP BY 1)
SELECT round(100.0*avg((n>=2)::INT),2) AS night_repeat_pct FROM c;
```

## 9. Refund rate
**Night 2.719%; day 1.810%**

```sql
SELECT period, round(100.0*sum(refund)/sum(gmv),3) AS refund_rate_pct FROM orders WHERE since_launch GROUP BY 1 ORDER BY 1 DESC;
```

## 10. Duplicates removed
**3,702**

```sql
SELECT (SELECT count(*) FROM typed)-(SELECT count(*) FROM dedup) AS duplicate_rows_removed;
```

## 11. UTC raw rows
**102,224**

```sql
SELECT count(*) AS utc_rows FROM raw WHERE created_at LIKE '%Z';
```

## 12. Experiment night orders per user
**Free 0.7467; control 0.6501; lift +14.85%**

```sql
WITH u AS (SELECT experiment_group g, count(*) users FROM exp GROUP BY 1),
o AS (SELECT grp g, count(*) n FROM orders WHERE since_launch AND period='night' GROUP BY 1),
r AS (SELECT g, users, n, n*1.0/users AS per_user FROM u JOIN o USING(g))
SELECT g, users, n AS night_orders, round(per_user,4) AS per_user,
 round(100*(per_user/(SELECT per_user FROM r WHERE g='control')-1),2) AS lift_pct FROM r ORDER BY g;
```

