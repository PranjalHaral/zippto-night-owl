import pandas as pd, plotly.express as px, streamlit as st
st.set_page_config(page_title="Zippto Night Owl", layout="wide")
@st.cache_data
def load():
    o=pd.read_parquet("data/orders_clean.parquet"); s=pd.read_csv("data/store_nights.csv",parse_dates=["night"])
    start=pd.Timestamp("2026-08-03")
    o["week"]=(o.ts_ist.dt.normalize()-start).dt.days//7+1; s["week"]=(s.night-start).dt.days//7+1
    o["band"]=pd.cut(o.hr,[-1,3,5,11,21,23],labels=["00-04","04-06","06-12","12-22","22-24"]).astype(str)
    return o,s
o,s=load()
st.title("Zippto Night Owl: do late nights make money?")
f=st.sidebar
city=f.multiselect("City",sorted(o.city.unique()),sorted(o.city.unique()))
band=f.multiselect("Hour band (IST)",["00-04","04-06","06-12","12-22","22-24"],["00-04","04-06","06-12","12-22","22-24"])
wk=f.slider("Week (9 = launch, 28 Sep)",1,16,(9,16))
grp=f.radio("Experiment group",["All","free_delivery","control"])
base=o[o.city.isin(city)&o.week.between(*wk)]
d=base[base.band.isin(band)]
if grp!="All": d=d[d.grp==grp]
def kpis(by):
    """Store cost of each city-week is shared over its night orders, so filtered views stay additive."""
    cost=s[s.city.isin(city)&s.week.between(*wk)].groupby(["city","week"]).cost.sum()
    n=base[base.period=="night"].groupby(["city","week"]).size()
    x=d.join((cost/n).rename("sc"),on=["city","week"])
    x["cm"]=x.net_revenue-x.rider_cost-x.packaging-x.sc.where(x.period=="night",0).fillna(0)
    g=x.groupby(by,observed=True)
    t=g.agg(orders=("order_id","size"),gmv=("gmv","sum"),aov=("gmv","mean"),margin_per_order=("cm","mean"),on_time=("on_time","mean"))
    nc=x[x.period=="night"].groupby(by+["customer_id"],observed=True).size()
    t["night_repeat"]=(nc>=2).groupby(level=list(range(len(by)))).mean()
    t["on_time"]*=100; t["night_repeat"]*=100
    return t.reset_index()
if d.empty: st.warning("No orders match these filters."); st.stop()
k=kpis(["period"])
for _,r in k.iterrows():
    st.subheader(r.period.title())
    c=st.columns(6)
    for col,(lab,val) in zip(c,[("Orders",f"{r.orders:,.0f}"),("GMV",f"₹{r.gmv/1e5:,.1f} L"),("AOV",f"₹{r.aov:,.0f}"),("Margin/order",f"₹{r.margin_per_order:,.2f}"),("On-time",f"{r.on_time:.1f}%"),("Night repeat","–" if pd.isna(r.night_repeat) else f"{r.night_repeat:.1f}%")]):
        col.metric(lab,val)
m=st.selectbox("Trend metric",["margin_per_order","orders","gmv","aov","on_time","night_repeat"])
st.plotly_chart(px.line(kpis(["week","period"]),x="week",y=m,color="period",markers=True),width="stretch")
st.plotly_chart(px.bar(kpis(["city","period"]),x="city",y=m,color="period",barmode="group"),width="stretch")
st.header("Drill down: city → store → orders")
c1=st.selectbox("City to open",city)
st.dataframe(kpis(["city","store_id","period"]).query("city==@c1"),hide_index=True)
sid=st.selectbox("Store",sorted(d[d.city==c1].store_id.unique()))
if sid: st.dataframe(d[d.store_id==sid].sort_values("ts_ist",ascending=False).head(500),hide_index=True)
st.caption("Cleaned, delivered orders. Margin excludes refunds (cost-sheet definition).")

st.header("Ask the data")
key=st.text_input("Anthropic API key (not stored)",type="password")
q=st.text_input("Question",placeholder="Night orders by city since launch?")
if key and q:
    import duckdb, requests
    con=duckdb.connect(); con.register("src",o); con.execute("CREATE TABLE orders AS SELECT * FROM src"); con.execute("SET enable_external_access=false")
    prompt=("Write one DuckDB SELECT for table orders("+", ".join(o.columns)+"). period is 'night' or 'day'; since_launch is boolean; "
            "net GMV = gmv - refund; net_revenue-rider_cost-packaging is margin BEFORE night store cost. Reply with SQL only.\n"+q)
    try:
        r=requests.post("https://api.anthropic.com/v1/messages",timeout=60,headers={"x-api-key":key,"anthropic-version":"2023-06-01"},
            json={"model":"claude-haiku-5-5","max_tokens":1000,"messages":[{"role":"user","content":prompt}]})
        r.raise_for_status()
        sql="".join(b.get("text","") for b in r.json()["content"]).replace("```sql","").replace("```","").strip().rstrip(";")
        st.code(sql,language="sql")
        stm=con.extract_statements(sql)
        if len(stm)!=1 or stm[0].type!=duckdb.StatementType.SELECT: st.error("Only a single SELECT is allowed.")
        else: st.dataframe(con.execute(sql).df().head(200),hide_index=True)
    except Exception as ex: st.error(f"Could not answer: {ex}")
