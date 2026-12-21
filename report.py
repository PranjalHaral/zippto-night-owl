import duckdb, pandas as pd, numpy as np
from reportlab.platypus import *
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors
exec(open('analysis.py').read().split('def show')[0].replace('print(','(lambda *a:None)('))
mape=float(__import__('subprocess').check_output(['python3','analysis.py'],text=True).split('holdout mape')[1])
# Scenario: no free delivery (control margin and control demand), per night store per night
sc=db.sql("""WITH cu AS (SELECT city,experiment_group g,count(*) u FROM exp JOIN 'raw/customers.csv' USING(customer_id) GROUP BY ALL),
o AS (SELECT city,count(*) n,avg(net_revenue-rider_cost-packaging) v,avg(net_revenue-rider_cost-packaging-refund) vr FROM orders WHERE since_launch AND period='night' AND grp='control' GROUP BY 1),
t AS (SELECT city,sum(u) total,sum(u) FILTER (g='control') ctl FROM cu GROUP BY 1),
s AS (SELECT city,count(*) sn FROM store_nights GROUP BY 1)
SELECT city, n*total/ctl/sn AS orders, 2300/v AS breakeven, n*total/ctl/sn*v-2300 AS p, n*total/ctl/sn*vr-2300 AS pr, sn FROM o JOIN t USING(city) JOIN s USING(city) ORDER BY p DESC""").df()
print(sc)
# Experiment adjusted for pre-period imbalance
u=db.sql("""SELECT e.customer_id,(experiment_group='free_delivery')::INT t,
 count(o.order_id) FILTER (since_launch AND period='night') n, count(o.order_id) FILTER (NOT since_launch) pre,
 date_diff('day',c.signup_date,DATE '2026-09-28') age, c.city
 FROM exp e JOIN 'raw/customers.csv' c USING(customer_id) LEFT JOIN orders o USING(customer_id) GROUP BY ALL""").df()
X=np.column_stack([np.ones(len(u)),u.t,u.pre,(u.pre>0),u.age,pd.get_dummies(u.city,drop_first=True)]).astype(float)
adj={}
for k,y in [('Conversion',(u.n>0).astype(float)),('Night orders per user',u.n.astype(float))]:
    b=np.linalg.lstsq(X,y,rcond=None)[0]; e=y.values-X@b; A=np.linalg.inv(X.T@X)
    V=A@(X.T*(e**2))@X@A; adj[k]=(b[1],1.96*V[1,1]**.5)
print(adj)
ss=getSampleStyleSheet(); P=lambda t,s='BodyText':Paragraph(t,ss[s]); H=lambda t:P(t,'Heading2')
def T(rows,w=None):
    t=Table([[P(str(c)) for c in r] for r in rows],colWidths=w,repeatRows=1)
    t.setStyle(TableStyle([('GRID',(0,0),(-1,-1),.4,colors.grey),('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e8eaf2')),('VALIGN',(0,0),(-1,-1),'TOP')])); return t
def B(items): return [P('• '+i) for i in items]
s=[P('CFO memo: Zippto Night Owl (28 Sep to 22 Nov 2026)','Title'),
 P('<b>Decision.</b> Nights lose money as run today. (1) End free night delivery now and charge Rs 25. (2) Keep Bengaluru nights, and give Mumbai (about break-even) 6 weeks to reach 37+ orders per store-night, else close. (3) Close, or merge into fewer stores, nights in Gurugram and Hyderabad. Review Bengaluru too: refunds would put it below break-even.'),
 H('Three pieces of evidence'),*B([
 '<b>Night orders do not cover the stores.</b> Contribution is Rs -21.52 per night order against Rs +97.17 by day; about Rs 6.3 lakh lost in 8 weeks. Each order earns Rs 48.71 before store cost, but needs Rs 70 to cover it (33 orders per store-night; break-even about 47 at the current mix). All four cities are negative.',
 '<b>Free delivery buys a fading bump.</b> Night orders per user rose 14.9% overall, but the lift went from 37% in week 1 to 0% in week 8. It cut margin by Rs 24.73 per night order and Rs 12.48 per assigned user. Conversion did not move significantly.',
 '<b>No sign of a day-time halo.</b> Customers who ordered at night placed as many day orders after launch as those who did not (3.44 each). Free delivery did not significantly change day orders.']),
 H('With free delivery removed (model, per store per night, Rs)'),
 T([['City','Orders (est.)','Break-even','Profit','Profit after refunds']]+[[r.city,f'{r.orders:.0f}',f'{r.breakeven:.0f}',f'{r.p:+,.0f}',f'{r.pr:+,.0f}'] for r in sc.itertuples()]),
 H('Risks'),*B(['Bengaluru is only modestly profitable and Mumbai is not yet: counting refunds, both lose money.','The scenario assumes paid-delivery demand stays at the control level. Week 8 supports this, but it is one week.','8 weeks is short for judging a habit; the day-time comparison is observational.','Merging stores may lose orders or slow delivery; this data cannot measure that.']),PageBreak(),
 H('M1. Data quality'),
 T([['Issue','Rows','Fix'],['Duplicate rows (same order_id and status, often one app IST copy and one POS UTC copy)','3,702 extra copies','Keep one per order_id and status'],['UTC timestamps (Z suffix, all legacy_pos)','102,224 raw','Add 5:30 before any night or date logic'],['City spellings (13 variants)','102,359 raw','Take city from the store master'],['Test orders (is_test, customer C_TEST_QA)','917 raw; 900 after dedup','Removed'],['Refunds as negative rows (id ending -R)','10,128 raw; 10,005 clean','Netted against the parent order and dated by it (rows are stamped 6h later)'],['Cancelled orders','8,661 clean','Excluded'],['Blank delivered minutes','18,921 raw','Expected: refunds and cancellations']],[230,100,150]),
 T([['Check','Before','After'],['Total rows','340,249','335,647'],['Extra duplicate rows','3,702','0'],['UTC-stamped rows','102,224','0 (all IST)'],['City spellings','13','4'],['Test rows','917','0'],['Negative refund rows in orders table','10,128','0 (netted as a column)']]),
 P('Counts: 340,249 raw, 336,547 after dedup, 335,647 after test removal = 316,981 delivered + 10,005 refunds + 8,661 cancelled.'),
 H('M2. Unit economics since launch (Rs per order)'),
 P('Net revenue = 22% of (GMV - discount) + delivery fee. Contribution = net revenue - rider cost by hour - Rs 7 packaging - night store cost (16 stores x 56 nights x Rs 2,300 = Rs 20.6 lakh).')]
x=db.sql("""WITH o AS (SELECT city,CASE WHEN hr<4 THEN '00-04' WHEN hr<6 THEN '04-06' WHEN hr<12 THEN '06-12' WHEN hr<22 THEN '12-22' ELSE '22-24' END b,count(*) n,sum(net_revenue-rider_cost-packaging) v FROM orders WHERE since_launch GROUP BY 1,2),
s AS (SELECT city,sum(cost) c FROM store_nights GROUP BY 1) SELECT city,b,(v-IF(b='00-04',c,0))/n m FROM o JOIN s USING(city)""").df().pivot(index='b',columns='city',values='m')
cross=[['Hours']+list(x.columns)]+[[i]+[f'{v:.2f}' for v in r] for i,r in x.iterrows()]
band=db.sql("""SELECT CASE WHEN hr<4 THEN '00-04' WHEN hr<6 THEN '04-06' WHEN hr<12 THEN '06-12' WHEN hr<22 THEN '12-22' ELSE '22-24' END b,count(*) n,avg(gmv) g,avg(gmv-discount) ad,avg(net_revenue) r,avg(rider_cost) rc,avg(net_revenue-rider_cost-7) v FROM orders WHERE since_launch GROUP BY 1 ORDER BY 1""").df()
s+=[T([['Hours','Orders','GMV','After discount','Net revenue','Rider','Before store','After store']]+[[r.b,f'{r.n:,}',f'{r.g:.0f}',f'{r.ad:.0f}',f'{r.r:.1f}',f'{r.rc:.0f}',f'{r.v:.1f}','-21.5' if r.b=='00-04' else f'{r.v:.1f}'] for r in band.itertuples()]),Spacer(1,6),
 T([['City','Day','Night','Night after refunds','Night total (Rs)'],['Bengaluru','96.98','-1.77','-15.06','-17,816'],['Mumbai','97.14','-9.41','-22.73','-84,422'],['Gurugram','97.63','-50.65','-63.53','-2,65,380'],['Hyderabad','97.14','-52.14','-63.64','-2,63,896']]),
 P('The headline follows the cost sheet and does not deduct refunds. Deducting refunded value in full makes night about Rs -34 per order.'),
 H('Margin per order by hour band and city (Rs, after night store cost)'),T(cross),
 H('M4. Experiment readout (free delivery vs control, assigned users)'),
 P('<b>Randomisation.</b> 21,098 vs 20,902 (SRM p = 0.34), city mix p = 0.49, pre-period orders and GMV balanced. Two small imbalances: share active pre-launch (86.8% vs 85.8%, p = 0.002) and account age (p = 0.009). Estimates were therefore also regression-adjusted.')]
e=pd.read_csv('data/experiment_results.csv',index_col=0)
names={'conv':'Conversion (any night order)','night_n':'Night orders per user','night_aov':'Night AOV','night_cm_per_order':'Variable margin per night order','night_cm':'Night variable margin per user','day_n':'Day orders per user','post_cm':'All-day variable margin per user','chg_cm':'Margin change vs pre-period per user'}
s+=[T([['Metric','Free','Control','Difference (95% CI)','p']]+[[v,f'{e.treat[k]:.3f}',f'{e.control[k]:.3f}',f'{e["diff"][k]:+.3f} ({e.lo[k]:+.3f} to {e.hi[k]:+.3f})',f'{e.p[k]:.3f}'] for k,v in names.items()],[160,55,55,160,45]),
 P('Adjusted: '+'; '.join(f'{k} {b:+.4f} (95% CI {b-h:+.4f} to {b+h:+.4f})' for k,(b,h) in adj.items())+'. Ratio metrics use the delta method, clustered by customer. Store cost is excluded here as it is the same fixed cost for both arms.')]
w=pd.read_csv('data/experiment_weekly.csv')
s+=[P('<b>Novelty check.</b> The weekly lift falls about 4 points a week (linear trend p = 0.002).'),T([['Week since launch','Lift %','p']]+[[r.week,f'{r.lift:+.1f}',f'{r.p:.3f}'] for r in w.itertuples()]),
 P('<b>Could the result be wrong?</b> Yes, in these ways: the overall 14.9% overstates the lasting effect; users in one city share stores and riders, so arms may interfere; several metrics were tested without multiplicity correction (the main night effects are far below 0.001, the all-day margin p = 0.02 is weak); and we see only 8 weeks.'),
 PageBreak(),H('M3. The 12 answers')]
ans=['316,981','Bengaluru 3,21,23,772; Mumbai 2,91,64,027; Gurugram 1,70,17,373; Hyderabad 1,68,15,853 (Rs)','16.89%','Night Rs 475.08; day Rs 575.30','Night 80.31%; day 66.58%','Night Rs -21.52; day Rs 97.17','Hyderabad (Rs -52.14)','85.72%','Night 2.719%; day 1.810%','3,702','102,224','Free 0.7467; control 0.6501; lift +14.85%']
qs=[q.strip()+';' for q in open('sql/02_questions.sql').read().split(';') if q.strip()]
text=[l[3:] for l in open('raw/questions.md').read().splitlines() if l[:1].isdigit()] if False else ['Delivered orders','Net GMV by city','Night share','AOV','On-time %','Margin per order','Worst city per night order','Night repeat rate','Refund rate','Duplicates removed','UTC raw rows','Experiment night orders per user']
code=lambda q:Preformatted(q.split('\n',1)[1],ss['Code'],maxLineLength=58,newLineChars='')
t=Table([['Question and answer','Query']]+[[P(f'<b>{i+1}. {text[i]}</b><br/>{a}'),code(q)] for i,(a,q) in enumerate(zip(ans,qs))],colWidths=[140,365],repeatRows=1)
t.setStyle(TableStyle([('GRID',(0,0),(-1,-1),.4,colors.grey),('VALIGN',(0,0),(-1,-1),'TOP')])); s.append(t)
open('answers.md','w').write('# Answer table\n\n'+''.join(f'## {i+1}. {text[i]}\n**{a}**\n\n```sql\n{q.split(chr(10),1)[1]}\n```\n\n' for i,(a,q) in enumerate(zip(ans,qs))))
fc=pd.read_csv('data/night_forecast.csv')
s+=[H('M5. Dashboard'),P('app.py (Streamlit): filters for city, hour band, week and experiment group; drill-down from city to store to orders, plus an Ask the data box (question to SQL, needs an API key).'),
 H('M7. AI judgment'),*B(['AI (Claude) profiled the data and drafted the SQL, experiment code, dashboard and this report.','Checks run: the row funnel adds up exactly; all 10,005 refunds match a delivered parent; duplicate pairs share the same IST time and GMV; the raw UTC count matches the legacy_pos row count.','Where AI was wrong: its first orders-by-hour table did not filter by status, so it appeared to show night orders before launch. These were refund rows stamped 6 hours after their parent orders. The fix was to date every refund by its parent; using the refund stamp would distort the night refund rate.']),
 H('Bonus'),P(f'Night users do not order more by day (day orders per user since launch: 3.44 for night users, 3.44 for others; before launch 3.45 and 3.40; selection effects apply). Night demand forecast: about {fc.forecast_night_orders[:7].sum():,.0f} orders a week for 23 Nov to 20 Dec 2026 (weekday average of the last 4 weeks; 1-week holdout error {mape:.1f}%). It assumes current pricing and stores, and ignores holidays.')]
s+=[T([['Week starting','Forecast night orders']]+[[fc.date[i],f'{fc.forecast_night_orders[i:i+7].sum():,.0f}'] for i in range(0,28,7)])]
SimpleDocTemplate('Zippto_Night_Owl_Report.pdf',leftMargin=45,rightMargin=45,topMargin=36,bottomMargin=36).build(s)
