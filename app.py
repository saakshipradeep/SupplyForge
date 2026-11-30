import math
import pandas as pd
import streamlit as st

st.set_page_config(page_title='SupplyForge', layout='wide')
st.title('SupplyForge | Manufacturing supply chain lab')
st.caption('Independent portfolio simulation • Fictional industrial pump manufacturer • All inputs are synthetic')

materials = pd.DataFrame([
 ('Housing',1,85,12,6,240,100),('Impeller',1,42,8,4,180,80),('Seal',2,12,5,3,320,150),('Motor',1,120,15,7,160,60),('Fastener kit',1,8,4,2,500,200)], columns=['Part','BOM qty','Unit cost','Lead days','Lead SD','On hand','Open PO'])
suppliers = pd.DataFrame([('A',85,12,84,96),('B',91,8,96,99),('C',79,16,78,94)],columns=['Supplier','Housing price','Lead days','OTD %','Quality %'])
st.sidebar.header('Scenario assumptions')
demand=st.sidebar.slider('Weekly pump demand',50,200,100,10)
weeks=st.sidebar.slider('Planning horizon (weeks)',2,8,4)
service=st.sidebar.selectbox('Target cycle service level',[90,95,99],index=1)
z={90:1.282,95:1.645,99:2.326}[service]
alt=st.sidebar.checkbox('Use alternate housing supplier B',True)
extra=st.sidebar.slider('Extra assembly hours per week',0,40,10)
launch=st.sidebar.slider('Additional launch units in final week',0,100,20)

s=suppliers.copy(); s['Score']=100*(.35*s['Housing price'].min()/s['Housing price']+.25*s['Lead days'].min()/s['Lead days']+.25*s['OTD %']/100+.15*s['Quality %']/100)

def inventory(alternate):
 m=materials.copy()
 if alternate:
  m.loc[0,['Unit cost','Lead days','Lead SD']]=[91,8,3]
 m['Daily demand']=demand*m['BOM qty']/5
 m['Daily SD']=.2*m['Daily demand']
 m['Safety stock']=(z*((m['Lead days']*m['Daily SD']**2)+(m['Daily demand']**2*m['Lead SD']**2))**.5).apply(math.ceil)
 m['Reorder point']=(m['Daily demand']*m['Lead days']+m['Safety stock']).apply(math.ceil)
 m['Annual usage value']=m['Daily demand']*250*m['Unit cost']
 m=m.sort_values('Annual usage value',ascending=False)
 share=m['Annual usage value'].cumsum()/m['Annual usage value'].sum(); prior=share-m['Annual usage value']/m['Annual usage value'].sum()
 m['ABC']=prior.map(lambda x:'A' if x<.8 else 'B' if x<.95 else 'C')
 m['EOQ']=(2*m['Daily demand']*250*75/(.2*m['Unit cost'])).pow(.5).apply(math.ceil)
 m['Inventory position']=m['On hand']+m['Open PO']
 m['Reorder flag']=m['Inventory position']<=m['Reorder point']
 return m

def plan(alternate, overtime):
 m=inventory(alternate).set_index('Part'); stock=m['On hand'].to_dict(); receipts={p:{1:int(r['Open PO'])} for p,r in m.iterrows()}; rows=[]; backlog=0; purchase=0
 for w in range(1,weeks+1):
  for p in stock: stock[p]+=receipts[p].get(w,0)
  required=demand+(launch if w==weeks else 0); backlog+=required
  capacity=min(160,math.floor((40+overtime)*60/30),120)
  available=min(int(stock[p]//m.loc[p,'BOM qty']) for p in stock)
  built=min(backlog,capacity,available); backlog-=built
  for p in stock:
   r=m.loc[p]; stock[p]-=built*r['BOM qty']; position=stock[p]+sum(q for t,q in receipts[p].items() if t>w)
   if position<=r['Reorder point']:
    qty=int(max(r['EOQ'],r['Reorder point']+demand*r['BOM qty']-position)); arrival=w+max(1,math.ceil(r['Lead days']/5)); receipts[p][arrival]=receipts[p].get(arrival,0)+qty; purchase+=qty*r['Unit cost']
  rows.append({'Week':w,'Demand':required,'Capacity':capacity,'Material limit':available,'Built':built,'Backlog':backlog,'Ending stock value':sum(stock[p]*m.loc[p,'Unit cost'] for p in stock),'PO spend to date':purchase})
 return pd.DataFrame(rows)

base=plan(False,0); scenario=plan(alt,extra); m=inventory(alt)
tabs=st.tabs(['Overview','Sourcing','Inventory & MRP','Production','Lean / VSM','Launch readiness','Validation'])
with tabs[0]:
 st.subheader('Baseline vs selected scenario')
 a,b,c=st.columns(3); a.metric('Demand fulfilled by horizon',f"{scenario.Built.sum()/scenario.Demand.sum():.1%}",f"{(scenario.Built.sum()/scenario.Demand.sum()-base.Built.sum()/base.Demand.sum())*100:+.1f} pp"); b.metric('Ending backlog',int(scenario.Backlog.iloc[-1]),int(scenario.Backlog.iloc[-1]-base.Backlog.iloc[-1]),delta_color='inverse'); c.metric('Ending material value',f"${scenario['Ending stock value'].iloc[-1]:,.0f}")
 st.line_chart(pd.DataFrame({'Baseline':base.Backlog,'Scenario':scenario.Backlog},index=base.index).set_axis(base.Week))
 st.dataframe(pd.DataFrame({'Metric':['Units built','Ending backlog','PO commitments ($)','Overtime cost ($)'],'Baseline':[base.Built.sum(),base.Backlog.iloc[-1],base['PO spend to date'].iloc[-1],0],'Scenario':[scenario.Built.sum(),scenario.Backlog.iloc[-1],scenario['PO spend to date'].iloc[-1],extra*weeks*45]}),hide_index=True)
 st.info('Choose a scenario based on service, backlog, purchase commitments and overtime together. Purchase commitments include orders arriving after the horizon; they are not total operating cost.')
with tabs[1]:
 st.subheader('Housing supplier evaluation'); st.dataframe(s.sort_values('Score',ascending=False),hide_index=True); st.write('Weights: price 35%, lead time 25%, delivery 25%, quality 15%. Alternate supplier selection is a scenario assumption, not a verified qualification.')
with tabs[2]:
 st.subheader('BOM-driven materials planning'); st.dataframe(m,hide_index=True); st.write('Safety stock accounts for independent demand and lead-time variability. EOQ assumes $75 ordering cost and 20% annual holding rate. Open POs arrive in week 1; subsequent orders use lead-time offsets. Five working days per week.'); st.download_button('Download material plan',m.to_csv(index=False),'materials.csv')
with tabs[3]:
 st.subheader('Finite capacity schedule'); st.dataframe(scenario,hide_index=True); st.bar_chart(scenario.set_index('Week')[['Demand','Built','Capacity']]); st.write('Machining: 160 units/week; assembly: 30 minutes/unit; test: 120 units/week. Backlog carries forward; material availability limits output. No partial builds.'); st.download_button('Download schedule',scenario.to_csv(index=False),'schedule.csv')
with tabs[4]:
 st.subheader('Current and proposed value stream'); v=pd.DataFrame({'Step':['Machining','Assembly','Test','Pack'],'Process minutes':[15,30,20,5],'Current wait minutes':[480,960,240,120],'Proposed wait minutes':[240,480,120,60]}); st.dataframe(v,hide_index=True); total=v['Process minutes'].sum(); current=total+v['Current wait minutes'].sum(); future=total+v['Proposed wait minutes'].sum(); st.metric('Modeled flow time reduction',f'{1-future/current:.1%}'); st.write(f'Process-time share: {total/current:.1%} current vs {total/future:.1%} proposed. Proposed waits are assumptions, not measured savings. This standalone VSM does not alter the weekly schedule.'); st.write('Countermeasures: smaller transfer batches, standard work, and visual queue limits. Validate through time studies before implementation.')
with tabs[5]:
 st.subheader('New product launch readiness'); last=scenario.iloc[-1]; st.metric('Final week backlog',int(last.Backlog)); st.write('Launch demand is modeled as additional units using the existing BOM and routing; engineering changes and supplier qualification are outside scope.'); st.write('Readiness gate:', 'PASS — no ending backlog' if last.Backlog==0 else 'HOLD — resolve material/capacity constraints'); st.dataframe(scenario.tail(1),hide_index=True)
with tabs[6]:
 checks={'Demand conservation':scenario.Demand.sum()==scenario.Built.sum()+scenario.Backlog.iloc[-1],'Capacity respected':bool((scenario.Built<=scenario.Capacity).all()),'Material constraint respected':bool((scenario.Built<=scenario['Material limit']).all()),'Nonnegative inventory value':bool((scenario['Ending stock value']>=0).all()),'Reorder points cover safety stock':bool((m['Reorder point']>=m['Safety stock']).all())}; st.dataframe(pd.DataFrame({'Check':checks.keys(),'Pass':checks.values()}),hide_index=True); st.write('These are model consistency checks, not validation against real factory data. Deterministic weekly simulation; no stochastic service-level guarantee or ERP integration.')

