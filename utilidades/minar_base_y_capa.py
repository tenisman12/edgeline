"""Acierto base por liga, filtro a 1.80 y capa de decision (29-dic-2026). Solo medicion, celdas en orden.
Resultados: trabajo/minar/2026-12-29_base_y_capa.md"""

# %%

import pickle,numpy as np,pandas as pd,json,re
C='/root/claude-science-work/user-b98d692c/.cache/'
L=pickle.load(open(C+'sl_ligas.pkl','rb'))
for k,v in L.items():
    print(k,type(v),len(v),[type(x).__name__+str(getattr(x,'shape',len(x) if hasattr(x,'__len__') else x)) for x in (v if isinstance(v,(list,tuple)) else v.values())][:12])
    f=v[0]; print(list(f.columns)); 
print(f.iloc[-1].to_dict())
b=pd.read_csv(C+'bayes.csv'); print(b.shape,list(b.columns)); print(b.iloc[-1].to_dict())
for n in('nba','hockey','beisbol'):
    J=json.load(open(C+f'linea_{n}.json')); 
    print(n,type(J),list(J)[:5] if isinstance(J,dict) else J[:2]); 
    if isinstance(J,dict):
        x=J[list(J)[0]]; print(str(x)[:900])

# %%

RL=pickle.load(open(C+'sl_rl.pkl','rb')); g,q0,M,F,FD,OUc,AHc,B=pickle.load(open(C+'sl_lmp.pkl','rb')); Z=np.load(C+'sl_lmp_total2.npz'); PT2=Z['PT2']; Zw=np.load(C+'sl_lmp_sw.npz')['P']
print({k:v[0].shape for k,v in RL.items()}); print(g.shape,list(g.columns),q0.shape,list(q0.columns),PT2.shape,Zw.shape,B.shape,list(B.columns)[:8])
def sel(p,c1,c2,y,PM=.5,CM=1.,hi=9,m=None,CX=99):
    s=p>=.5; ps=np.where(s,p,1-p); c=np.where(s,c1,c2); k=np.isfinite(p)&np.isfinite(y)&(ps>=PM)&(ps<hi)&(c>=CM)&(c<=CX); 
    if m is not None: k&=m
    w=(s==(y==1))[k]; return f"{w.sum()}/{k.sum()}={100*w.mean():.1f}%({100*np.where(w,c[k]-1,-1).mean():+.1f})" if k.sum() else '0'
rows=[]
for (l,m),(P,y,q,c1,c2,f) in RL.items():
    k=np.isfinite(P[:,-1]); q_=np.where(k,q,np.nan); print(l,m,'col0==q',np.nanmax(np.abs(P[k,0]-q[k])).round(4),str(f[k].min())[:10],str(f[k].max())[:10],'\n   casa todo',sel(q_,c1,c2,y),'| 1.80+',sel(q_,c1,c2,y,CM=1.8),'\n   SL todo',sel(P[:,-1],c1,c2,y),'| 1.80+',sel(P[:,-1],c1,c2,y,CM=1.8),'| p55+',sel(P[:,-1],c1,c2,y,.55,1.8),'| p58+',sel(P[:,-1],c1,c2,y,.58,1.8),'| p60+',sel(P[:,-1],c1,c2,y,.6,1.8))
print('PRODUCCION')
for n in('nba','hockey','beisbol'):
    J=json.load(open(C+f'linea_{n}.json'))
    for l,R in J.items():
        d=pd.DataFrame(R,columns=['f','gp','a','b','m','p','q','y','w'][:len(R[0])]) 
        for m,x in d.groupby('m'):
            V=1.045; c1,c2=1/(x.q*V),1/((1-x.q)*V); print(l,m,x.f.min(),x.f.max(),'modelo',sel(x.p.values,c1.values,c2.values,x.y.values),'1.80+',sel(x.p.values,c1.values,c2.values,x.y.values,CM=1.8),'p60 1.80+',sel(x.p.values,c1.values,c2.values,x.y.values,.6,1.8))

# %%

import warnings; warnings.filterwarnings('ignore')
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.ensemble import HistGradientBoostingClassifier as HGB
from scipy.stats import beta as Be
lg=lambda p:np.log(np.clip(p,1e-6,1-1e-6)/(1-np.clip(p,1e-6,1-1e-6)))
T=g.temp_.values; lin=q0.lin.values.astype(float); co=q0.co.values.astype(float); cu=q0.cu.values.astype(float); tot=(g.rh+g.ra).values
yT=np.where(np.isfinite(lin)&(tot!=lin),(tot>lin)*1.,np.nan); mo=B.todo_mo.values; dob=g.dh.astype(bool).values if g.dh.dtype!=object else g.dh.notna().values
yW=np.where(g.rh==g.ra,np.nan,(g.rh>g.ra)*1.); mh,ma=q0.ml_h.values.astype(float),q0.ml_a.values.astype(float); qm=(1/mh)/(1/mh+1/ma); qo=(1/co)/(1/co+1/cu)
P1=(T>=2018)&(T<=2022); P2=(T>=2023)
for nm,m0 in(('sin doble',~dob),('todo',np.ones(len(T),bool))):
  for a,per in (('18-22',P1),('23-26',P2)):
    k=per&m0; print(nm,a,'TOTAL casa',sel(qo,co,cu,yT,m=k),'modelo',sel(mo,co,cu,yT,m=k),'| 1.80+',sel(mo,co,cu,yT,CM=1.8,m=k),'| 1.75 p60',sel(mo,co,cu,yT,.6,1.75,m=k),'| 1.80 p55-60',sel(mo,co,cu,yT,.55,1.8,.6,m=k),'p60',sel(mo,co,cu,yT,.6,1.8,m=k),'p62',sel(mo,co,cu,yT,.62,1.8,m=k),'p65',sel(mo,co,cu,yT,.65,1.8,m=k))
    print('   GANADOR casa',sel(qm,mh,ma,yW,m=k),'1.80+',sel(qm,mh,ma,yW,CM=1.8,m=k),'bayes',sel(B.todo_p.values,mh,ma,yW,m=k),'mezcla',sel(B.todo_mz.values,mh,ma,yW,m=k),'1.80+ mezcla',sel(B.todo_mz.values,mh,ma,yW,CM=1.8,m=k),'p60',sel(B.todo_mz.values,mh,ma,yW,.6,1.8,m=k))
# ----- capa de decision (meta-modelo) en las demas ligas: candidatos a 1.80+ de cada partido
R=[]
for (l,m),(P,y,q,c1,c2,f) in RL.items():
    for s in (1,0):
        ps=P if s else 1-P; c=c1 if s else c2; w=(y==1) if s else (y==0)
        k=np.isfinite(P[:,-1])&np.isfinite(y)&(c>=1.8)&(c<=2.6); E=lg(ps[k]); 
        d=pd.DataFrame(E,columns=[f'e{i}' for i in range(E.shape[1])]); d['lq']=d.e0; d['votos']=(E[:,1:-1]>E[:,[0]]).sum(1); d['disp']=E[:,1:-1].std(1); d['minimo']=E[:,1:].min(1)-E[:,0]; d['sl']=E[:,-1]; d['lado']=s; d['c']=c[k]; d['w']=w[k]*1; d['f']=f[k]; d['l']=l; d['m']=m; d['g']=np.where(k)[0]; R.append(d)
R=pd.concat(R).sort_values('f',kind='stable').reset_index(drop=True); R['mes']=pd.to_datetime(R.f).dt.month; print(len(R),R.w.mean())
def ic(w): x,n=w.sum(),len(w); return f"{x}/{n}={100*x/max(n,1):.1f}% [{100*Be.ppf(.025,x+.5,n-x+.5):.0f}-{100*Be.ppf(.975,x+.5,n-x+.5):.0f}]"
XX=R[[c for c in R if c.startswith('e')]+['votos','disp','minimo','lado','c','mes']].copy(); D_=pd.get_dummies(R.l+'_'+R.m).astype(float); X=np.c_[XX.values,D_.values]
R['log']=R['bst']=np.nan; cor=pd.date_range('2023-07-01','2027-01-01',freq='6MS'); fd=pd.to_datetime(R.f)
for a,b_ in zip(cor[:-1],cor[1:]):
    tr=(fd<a).values; te=((fd>=a)&(fd<b_)).values
    if te.sum()==0: continue
    R.loc[te,'log']=make_pipeline(StandardScaler(),LogisticRegression(C=.01,max_iter=500)).fit(X[tr],R.w[tr]).predict_proba(X[te])[:,1]
    R.loc[te,'bst']=HGB(max_depth=3,learning_rate=.03,max_iter=150,min_samples_leaf=200,l2_regularization=20).fit(X[tr],R.w[tr]).predict_proba(X[te])[:,1]
R['meta']=(R.log+R.bst)/2; O=R[R.meta.notna()]; print('prueba',len(O),str(O.f.min())[:10],str(O.f.max())[:10])
for nm in('log','bst','meta','sl'):
    for fr in(.1,.02,.005,.001): 
        k=O[O[nm]>=O[nm].quantile(1-fr)]; print(nm,'mejor',fr,ic(k.w.values),'roi',round(100*np.where(k.w==1,k.c-1,-1).mean(),1),end=' | ')
    print()
print('consenso: todos los metodos sobre la casa y SL>=.55'); k=O[(O.votos==O.votos.max())&(O.sl>lg(.55))]; print(ic(k.w.values)); k=k[k.meta>=.55]; print(' y meta>=.55',ic(k.w.values))
for (l,m),x in O.groupby(['l','m']): a=x[x.meta>=x.meta.quantile(.95)]; print(l,m,'5% mejor',ic(a.w.values),'p media',round(a.meta.mean(),3))

# %%

sl_=PT2[:,-1]; ml=~dob; s1=mo>=.5
side=lambda p:np.where(s1,p,1-p); pa,ps,pc,ph=side(mo),side(sl_),side(qo),side(Zw[:,-1]*0+.5)
c=np.where(s1,co,cu); w=np.where(np.isfinite(yT),s1==(yT==1),False); base_=ml&np.isfinite(yT)&np.isfinite(mo)&np.isfinite(ps)&(c>=1.8)
V4=np.c_[[side(B[x+'_mo'].values) for x in('base','parque','elegido','todo')]].T; votos=(PT2[:,:-1]>=.5); votos=np.where(s1[:,None],votos,~votos).mean(1); mn=V4.min(1); val=pa-pc
def two(nm,k):
    print(f"{nm:46s}",*(f"{a} {ic(w[base_&k&p])} roi {100*np.where(w,c-1,-1)[base_&k&p].mean():+.0f}" for a,p in(('18-22',P1),('23-26',P2),('todo',P1|P2)) if (base_&k&p).any()),sep=' | ')
A=np.ones(len(T),bool)
for nm,k in (('todo',A),('p55',pa>=.55),('p58',pa>=.58),('p60',pa>=.6),('p62',pa>=.62),('p65',pa>=.65),('p60 y SL55',(pa>=.6)&(ps>=.55)),('p60 y SL58',(pa>=.6)&(ps>=.58)),('p60 y SL60',(pa>=.6)&(ps>=.6)),('prom>=.62',(pa+ps)/2>=.62),('p60 y minimo 4 bayes>=.58',(pa>=.6)&(mn>=.58)),('p60 y minimo>=.60',(pa>=.6)&(mn>=.6)),('p60 y todos los metodos',(pa>=.6)&(votos>=.999)),('p60 under',(pa>=.6)&~s1),('p60 over',(pa>=.6)&s1),('p60 linea 8-9.5',(pa>=.6)&(lin>=8)&(lin<=9.5)),('p60 linea 10+',(pa>=.6)&(lin>=10)),('p60 val>=.12',(pa>=.6)&(val>=.12)),('p60 c<=1.9',(pa>=.6)&(c<=1.9)),('p60 c>1.9',(pa>=.6)&(c>1.9))): two(nm,k)
# meta walk-forward por temporada con candidatos 1.80+
XL=np.c_[lg(pa),lg(ps),lg(pc),lg(mn),votos,s1,lin,c]; pm=np.full(len(T),np.nan)
for t in range(2020,2027):
    tr=base_&(T<t)&(pa>=.52); te=base_&(T==t)&(pa>=.52)
    pm[te]=make_pipeline(StandardScaler(),LogisticRegression(C=.03)).fit(XL[tr],w[tr]).predict_proba(XL[te])[:,1]
for th in(.58,.6,.62,.65,.68): k=base_&(pm>=th); print('meta',th,'20-22',ic(w[k&(T<=2022)]),'23-26',ic(w[k&(T>=2023)]))
print({int(t):f"p60 {w[base_&(pa>=.6)&(T==t)].sum()}/{(base_&(pa>=.6)&(T==t)).sum()} p65 {w[base_&(pa>=.65)&(T==t)].sum()}/{(base_&(pa>=.65)&(T==t)).sum()}" for t in range(2018,2027)})
v=json.load(open('/home/user/eg2/salida/validacion_mercados.json')); print(str(v)[:1200])

# %%

for d,x in v['deportes'].items():
    for k,m in x.items():
        if isinstance(m,dict) and 'acierto' in m and (k.startswith('Ganador') or 'esultado' in k or k in('Gana local',)): print(d,k,m['n'],m['acierto'],m['estado'],m.get('uso'))
vc=json.load(open('/home/user/eg2/salida/validacion_linea_casa.json'))['ligas']
fu=[l for l in vc if 'Gana local' in vc[l]]; 
for q_ in('modelo','casa'): n=sum(vc[l]['Total']['n'] for l in fu if 'Total' in vc[l]); print(q_,'futbol O/U',n,round(sum(vc[l]['Total']['n']*vc[l]['Total'][q_]['acierto'] for l in fu if 'Total' in vc[l])/n,4),{l:vc[l]['Total'][q_]['acierto'] for l in fu if 'Total' in vc[l]})
F3=pd.read_csv('/tmp/dt/datos/mercado/futbol_cuotas.csv',encoding='utf-8-sig',low_memory=False)
o=F3[['fd_AvgCH','fd_AvgCD','fd_AvgCA']].apply(pd.to_numeric,errors='coerce'); h=pd.to_numeric(F3.fd_FTHG.fillna(F3.fd_HG),errors='coerce'); a=pd.to_numeric(F3.fd_FTAG.fillna(F3.fd_AG),errors='coerce')
k=o.notna().all(1)&h.notna()&a.notna()&(F3.game_date>='2022-07-01'); r=np.where(h>a,0,np.where(h==a,1,2)); fav=o.fillna(99).values.argmin(1); print('1X2 favorito',ic((fav==r)[k]),pd.Series((fav==r)[k]).groupby(F3.league[k].values).agg(['size','mean']).round(3).to_string()); cf=o.fillna(99).values.min(1); z=k&(cf>=1.8); print('favorito a 1.80+',ic((fav==r)[z]),'roi',np.where((fav==r)[z],cf[z]-1,-1).mean())
i=~dob&np.isfinite(yT)&(pa>=.6)&(c>=1.75)&(c<1.8); print('1.75-1.79',ic(w[i&P1]),ic(w[i&P2]))
