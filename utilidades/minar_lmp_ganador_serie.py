"""Minado 1-dic-2026 (claude/afinacion-lmp-2026-12-01.md). Walk-forward por temporada contra el cierre de BetExplorer. Fuera de Actions (numpy, scipy)."""
import sys, math, datetime as dt, collections
import numpy as np
import os; REPO=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,REPO); sys.path.insert(0,REPO+'/utilidades')
import entrenar_filtro_perro_lmp as EF
from nucleo import rasgos_equipo as RE, abridor_asof as AB
H=RE.Historial('LMP'); F=H.juegos(); A=AB.Abridores('LMP')
# estado de serie: juegos seguidos entre los mismos dos equipos (<=2 dias entre juegos)
ult=collections.defaultdict(list)
for r in sorted(F,key=lambda r:r['fecha']):
    k=frozenset((r['local'],r['visita'])); s=ult[k]
    if s and (dt.date.fromisoformat(r['fecha'])-dt.date.fromisoformat(s[-1][0])).days>2: s.clear()
    wl=sum(1 for g in s if g[1]==r['local']); wa=len(s)-wl
    r['serie']=(len(s), wl, wa)
    s.append((r['fecha'], r['local'] if r['y']==1 else r['visita']))
idx={}
for r in F: idx.setdefault((r['fecha'],r['local'],r['visita']),[]).append(r)
fil=[]
for m in EF.mercado():
    r=None
    for dd in (-1,0,1):
        f=(dt.date.fromisoformat(m['fecha'])+dt.timedelta(days=dd)).isoformat()
        for c in idx.get((f,m['local'],m['visita']),[]):
            if abs(c['total']-(m['cl']+m['cv']))<0.5 and c['y']==m['y'] and not c.get('_u'): r=c;break
        if r: break
    if r is None: continue
    r['_u']=True
    pm=(1/m['dl'])/(1/m['dl']+1/m['dv'])
    sh,sa=A.del_juego(r['fecha'],m['local']),A.del_juego(r['fecha'],m['visita'])
    v=EF.vector(r['x'],pm,sh,sa)
    n,wl,wa=r['serie']
    anti=(1.0 if (n==2 and wl==0) else (-1.0 if (n==2 and wa==0) else 0.0))
    v=v+[anti, 1.0 if n==0 else 0.0]
    fil.append(dict(fecha=r['fecha'],temp=int(str(r['temp'])[:4]),pm=pm,dl=m['dl'],dv=m['dv'],y=m['y'],v=v))
fil.sort(key=lambda q:q['fecha'])
X=np.array([q['v'] for q in fil]); y=np.array([q['y'] for q in fil]); pm=np.array([q['pm'] for q in fil])
temps=np.array([q['temp'] for q in fil]); dl=np.array([q['dl'] for q in fil]); dv=np.array([q['dv'] for q in fil])
off=np.log(pm/(1-pm)); names=EF.RASGOS+['anti_barrida','primer_juego_serie']
mu=X.mean(0); sd=X.std(0)+1e-9; Z=(X-mu)/sd
print('juegos',len(fil),'anti-barrida activos',int((X[:,-2]!=0).sum()))
P=np.full(len(fil),np.nan)
for t in sorted(set(temps)):
    if t<2016: continue
    tr=temps<t; te=temps==t
    C=EF.elegir_C(Z[tr],y[tr],off[tr],t,temps[tr])
    w=EF.ajustar(Z[tr],y[tr],off[tr],C); P[te]=1/(1+np.exp(-(off[te]+w[0]+Z[te]@w[1:])))
ok=~np.isnan(P)
ll=lambda p,yy: -(yy*np.log(np.clip(p,1e-9,1))+(1-yy)*np.log(np.clip(1-p,1e-9,1)))
d=ll(pm[ok],y[ok])-ll(P[ok],y[ok]); h=len(d)//2
print('GANADOR todos los juegos: log-loss vs cierre %+.2f milesimas z %.2f mitades %+.2f/%+.2f n %d'%(1000*d.mean(),d.mean()/d.std()*math.sqrt(len(d)),1000*d[:h].mean(),1000*d[h:].mean(),len(d)))
evh=P*dl-1; eva=(1-P)*dv-1
out=[]
for um in (0.04,0.06,0.08):
    sel=ok&((evh>um)|(eva>um)); Hh=evh>=eva
    g=np.where(Hh,np.where(y==1,dl-1,-1),np.where(y==0,dv-1,-1))
    for nm,s in (('todas',sel),('local',sel&Hh),('visita',sel&~Hh),('local perro',sel&Hh&(pm<0.5)),('2024+',sel&(temps>=2024))):
        if s.sum(): print('  EV>%d%% %-11s n %4d ROI %+5.1f%% z %+.2f'%(100*um,nm,s.sum(),100*g[s].mean(),g[s].mean()/g[s].std()*math.sqrt(s.sum())))
# pesos finales
C=EF.elegir_C(Z,y,off,2027,temps); w=EF.ajustar(Z,y,off,C)
print('coef anti_barrida %+.3f  primer juego %+.3f (logit por sd)'%(w[-2],w[-1]))
np.save('/tmp/lmp_gan.npy',np.c_[P,pm,dl,dv,y,temps])
