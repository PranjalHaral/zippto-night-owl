import duckdb, numpy as np, pandas as pd
from scipy import stats
db=duckdb.connect()
db.execute(open('sql/01_clean.sql').read())
for q in open('sql/02_questions.sql').read().split(';'):
    if q.strip(): print(q.strip().split('\n')[0]); print(db.sql(q).df().to_string(index=False))
def show(t,q): print('\n##',t); print(db.sql(q).df().to_string(index=False))
show('funnel',"SELECT (SELECT count(*) FROM raw) raw,(SELECT count(*) FROM dedup) dedup,(SELECT count(*) FROM valid) valid,(SELECT count(*) FROM typed WHERE is_test) test_raw,(SELECT count(*) FROM dedup WHERE is_test) test_dedup,(SELECT count(*) FROM raw WHERE city NOT IN ('Bengaluru','Mumbai','Gurugram','Hyderabad')) bad_city,(SELECT count(*) FROM valid WHERE status='REFUNDED') refunds,(SELECT count(*) FROM valid WHERE status='CANCELLED') cancelled, (SELECT max(ts_ist) FROM orders) max_ts")
band="CASE WHEN hr<4 THEN '1 night 00-04' WHEN hr<6 OR hr>=22 THEN '4 shoulder 22-00,04-06' WHEN hr<12 THEN '2 morning 06-12' ELSE '3 afternoon-evening 12-22' END"
show('band (variable, before store cost)',f"SELECT {band} band,count(*) n,avg(gmv) gmv,avg(discount) disc,avg(net_revenue) rev,avg(rider_cost) rider,avg(net_revenue-rider_cost-packaging) cm_var,avg(net_revenue-rider_cost-packaging-refund) cm_after_refund FROM orders WHERE since_launch GROUP BY 1 ORDER BY 1")
show('city x period',"WITH o AS(SELECT city,period,count(*) n,sum(net_revenue-rider_cost-packaging) v,sum(refund) r FROM orders WHERE since_launch GROUP BY 1,2), s AS(SELECT city,sum(cost) c FROM store_nights GROUP BY 1) SELECT city,period,n,v/n cm_var,(v-IF(period='night',c,0))/n cm,(v-r-IF(period='night',c,0))/n cm_after_refund,v-IF(period='night',c,0) total FROM o JOIN s USING(city) ORDER BY 1,2")
show('night unit by group',"SELECT grp,count(*) n,avg(gmv) gmv,avg(discount) disc,avg(delivery_fee) fee,avg(net_revenue) rev,avg(net_revenue-rider_cost-packaging) cm_var FROM orders WHERE since_launch AND period='night' GROUP BY 1")
show('night totals',"SELECT count(*) n, sum(net_revenue) rev,sum(rider_cost) rider,sum(packaging) pack,(SELECT sum(cost) FROM store_nights) store, sum(net_revenue-rider_cost-packaging)-(SELECT sum(cost) FROM store_nights) total, sum(refund) refunds, count(*)/(16*56.0) per_store_night FROM orders WHERE since_launch AND period='night'")
db.execute("COPY (SELECT order_id,customer_id,store_id,city,ts_ist,hr,period,since_launch,gmv,refund,on_time,grp,net_revenue,rider_cost,packaging FROM orders) TO 'data/orders_clean.parquet' (COMPRESSION zstd)")
db.execute("COPY store_nights TO 'data/store_nights.csv' (HEADER)")

# ---- experiment: unit = assigned customer ----
o=db.sql("SELECT *, net_revenue-rider_cost-packaging cm, datediff('day',DATE '2026-09-28',CAST(ts_ist AS DATE))//7+1 wk FROM orders").df()
u=db.sql("SELECT e.customer_id,e.experiment_group g,c.city,c.signup_date FROM exp e JOIN 'raw/customers.csv' c USING(customer_id)").df().set_index('customer_id')
post=o[o.since_launch]; pre=o[~o.since_launch]; n=post[post.period=='night']
def add(name,s): u[name]=s.reindex(u.index).fillna(0)
for p,d in [('pre',pre),('post',post),('night',n),('day',post[post.period=='day'])]:
    k=d.groupby('customer_id'); add(p+'_n',k.size()); add(p+'_gmv',k.gmv.sum()); add(p+'_cm',k.cm.sum())
u['conv']=(u.night_n>0).astype(float); u['pre_active']=(u.pre_n>0).astype(float)
u['chg_n']=u.post_n-u.pre_n; u['chg_cm']=u.post_cm-u.pre_cm
T=u[u.g=='free_delivery']; C=u[u.g=='control']
def test(t,c):
    d=t.mean()-c.mean(); se=np.sqrt(t.var()/len(t)+c.var()/len(c))
    return dict(treat=t.mean(),control=c.mean(),diff=d,lo=d-1.96*se,hi=d+1.96*se,lift=100*d/c.mean() if c.mean() else np.nan,p=2*stats.norm.sf(abs(d/se)))
def ratio(num,den):  # delta method, clustered by customer
    def f(x):
        a,b=x[num],x[den]; r=a.sum()/b.sum(); return r,((a-r*b).var()/b.mean()**2)/len(x)
    (rt,vt),(rc,vc)=f(T),f(C); d=rt-rc; se=np.sqrt(vt+vc)
    return dict(treat=rt,control=rc,diff=d,lo=d-1.96*se,hi=d+1.96*se,lift=100*d/rc,p=2*stats.norm.sf(abs(d/se)))
print('\n## SRM',len(T),len(C),stats.chisquare([len(T),len(C)]).pvalue,'city p',stats.chi2_contingency(pd.crosstab(u.city,u.g)).pvalue)
u['age']=(pd.Timestamp('2026-09-28')-pd.to_datetime(u.signup_date)).dt.days; T=u[u.g=='free_delivery']; C=u[u.g=='control']
res={k:test(T[k],C[k]) for k in ['pre_n','pre_gmv','pre_cm','pre_active','age','conv','night_n','night_gmv','night_cm','day_n','post_n','post_cm','chg_n','chg_cm']}
res['night_aov']=ratio('night_gmv','night_n'); res['night_cm_per_order']=ratio('night_cm','night_n')
res=pd.DataFrame(res).T; print(res.round(4).to_string()); res.to_csv('data/experiment_results.csv')
w=pd.DataFrame([dict(week=i,**test(*[x.night_n.pipe(lambda _:n[n.wk==i].groupby('customer_id').size().reindex(x.index).fillna(0)) for x in (T,C)])) for i in range(1,9)])
print(w.round(4).to_string(index=False)); w.to_csv('data/experiment_weekly.csv',index=False)
print('slope pts/week',stats.linregress(w.week,w.lift))
# bonus: night adopters vs others, day orders before/after
u['adopter']=np.where(u.conv==1,'night user','no night order')
b=u.groupby(['g','adopter'])[['pre_n','day_n']].mean(); print(b.round(3))
print(u.groupby('adopter')[['pre_n','day_n']].mean().round(3))
# bonus: 4-week night forecast = mean of last 4 weeks x weekday index
dn=n.groupby(n.ts_ist.dt.normalize()).size()
last=dn.tail(28); fit=lambda s:s.groupby(s.index.dayofweek).mean()
bt=fit(dn.iloc[-35:-7]); h=dn.tail(7); mape=(abs(h.values-bt.loc[h.index.dayofweek].values)/h.values).mean()*100
fut=pd.date_range('2026-11-23',periods=28); fc=pd.DataFrame({'date':fut,'forecast_night_orders':fit(last).loc[fut.dayofweek].values.round()})
fc.to_csv('data/night_forecast.csv',index=False)
print('weekly night',n.groupby('wk').size().tolist(),'fc week',fc.forecast_night_orders[:7].sum(),'holdout mape',mape)
