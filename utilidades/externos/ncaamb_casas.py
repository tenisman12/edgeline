# -*- coding: utf-8 -*-
# Medicion de los datos externos contra la linea de la casa (29-dic-2026). No la usa produccion. Ver LEEME.md
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from evaluador import *
src=open(AQUI+'ncaamb_grupos.py').read().split("p,be=rep('todas'")[0]; exec(src)
na=[f for f in F if 'aus' not in f]; p1,_=corre(F); p2,_=corre(na); R['p1']=p1;R['p2']=p2

c=pd.read_csv(REPO+'trabajo/datos/datos/mercado/espn_cuotas.csv',low_memory=False); c=c[(c.liga=='ncaamb')&~c.casa.str.lower().str.contains('live odds|teamrankings|accuscore|numberfire')]; c['game_id']=c.game_id.astype(str).str.split('.').str[0]
c=c[c.spread_home.notna()].merge(R[['game_id','season','mg','p1','p2','sp']],on='game_id')
print('dispersion entre casas',(c.spread_home-c.sp).abs().describe().round(2).to_dict())
def m(x,p,sp,cut=.54):
    x=x[np.maximum(x[p],1-x[p])>=cut]; r=(x.mg+x[sp])*np.where(x[p]>.5,1,-1); g=(r>0).sum(); l=(r<0).sum(); return f'{g}/{g+l} {100*g/max(1,g+l):.1f} %'
for k,x in c.groupby('casa'): 
    if len(x)>1500: print(f'{k:36s} n {len(x)}  con ausencias {m(x,"p1","spread_home")}   sin {m(x,"p2","spread_home")}')
w=c.groupby('game_id').agg(mn=('spread_home','min'),mx=('spread_home','max'),nc=('casa','size'),p1=('p1','first'),p2=('p2','first'),mg=('mg','first'),season=('season','first')).reset_index(); w=w[w.nc>=3]
for p in('p1','p2'):
    w['peor']=np.where(w[p]>.5,w.mn,w.mx); w['mejor']=np.where(w[p]>.5,w.mx,w.mn); print(p,'peor linea',m(w,p,'peor'),'mejor linea',m(w,p,'mejor'))
for cut in(.52,.53,.54,.55,.56,.57,.58): 
    x=R[R.p1.notna()]; print(cut,'todas',m(x,'p1','sp',cut),'| sin aus',m(x,'p2','sp',cut),'| 2024+',m(x[x.season>=2024],'p1','sp',cut),m(x[x.season>=2024],'p2','sp',cut))
for s,x in R[R.p1.notna()].groupby('season'): print(s,m(x,'p1','sp'),m(x,'p2','sp'))
