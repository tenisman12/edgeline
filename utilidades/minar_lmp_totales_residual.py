"""Minado 1-dic-2026 (claude/afinacion-lmp-2026-12-01.md). Walk-forward por temporada contra el cierre de BetExplorer. Fuera de Actions (numpy, scipy)."""
import sys, os, math, glob, io, csv, datetime as dt, collections, json
import numpy as np
from scipy.optimize import minimize
import os; REPO=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,REPO); sys.path.insert(0,REPO+'/utilidades')
import entrenar_filtro_perro_lmp as EF
from nucleo import abridor_asof as AB
A=AB.Abridores('LMP')
def lg(p): p=np.clip(p,1e-6,1-1e-6); return np.log(p/(1-p))
def sg(x): return 1/(1+np.exp(-x))
# ---------- datos BetExplorer con totales
rows=[]
for f in sorted(glob.glob(REPO+'/mercado/betexplorer/lmp_*_principal.csv')):
    temp=int(os.path.basename(f)[4:8])
    for r in csv.DictReader(io.open(f,encoding='utf-8-sig')):
        if (r.get('etapa') or '') not in ('Main','') or not r.get('fecha'): continue
        try: cl,cv=float(r['carreras_local']),float(r['carreras_visita'])
        except: continue
        d=dict(fecha=r['fecha'][:10],temp=temp,loc=EF.NOMBRES.get(r['local'],r['local']),vis=EF.NOMBRES.get(r['visita'],r['visita']),cl=cl,cv=cv)
        for k in ('ml_local','ml_visita','total','over','under'):
            try: d[k]=float(r[k])
            except: d[k]=None
        rows.append(d)
rows.sort(key=lambda d:(d['fecha']))
print('juegos BetExplorer',len(rows))
# ---------- rasgos as-of de totales
hist=collections.defaultdict(list)   # equipo -> [(fecha,temp,rf,ra,local?)]
park=collections.defaultdict(list)    # estadio(local) -> totales
liga=[]
T=[]
def media(l,n): l=l[-n:]; return sum(l)/len(l) if l else None
for d in rows:
    t=d['temp']
    def eq(e):
        h=[g for g in hist[e] if g[1]==t]
        rf10=media([g[2] for g in h],10); ra10=media([g[3] for g in h],10)
        rft=media([g[2] for g in h],999); rat=media([g[3] for g in h],999)
        return rf10,ra10,rft,rat,len(h)
    lm=media(liga,300); ok=lm is not None
    if ok and d['total'] and d['over'] and d['under']:
        h=eq(d['loc']); a=eq(d['vis'])
        pk=park[d['loc']][-162:]; pkf=(sum(pk)/len(pk)/lm) if len(pk)>=40 else 1.0
        def nz(v): return lm/2 if v is None else v
        fecha=dt.date.fromisoformat(d['fecha'])
        sh=A.del_juego((fecha-dt.timedelta(days=1)).isoformat(),d['loc']) or A.del_juego(d['fecha'],d['loc'])
        sa=A.del_juego((fecha-dt.timedelta(days=1)).isoformat(),d['vis']) or A.del_juego(d['fecha'],d['vis'])
        po=(1/d['over'])/((1/d['over'])+(1/d['under']))
        T.append(dict(temp=t,fecha=d['fecha'],line=d['total'],over=d['over'],under=d['under'],po=po,real=d['cl']+d['cv'],
            lm=lm, x=[nz(h[0])+nz(a[1]), nz(a[0])+nz(h[1]), nz(h[2])+nz(a[3]), nz(a[2])+nz(h[3]), pkf*lm, lm,
                      (sh or {}).get('sp_fip',0.0)+(sa or {}).get('sp_fip',0.0), 1.0 if min(h[4],a[4])<10 else 0.0]))
    hist[d['loc']].append((d['fecha'],t,d['cl'],d['cv'])); hist[d['vis']].append((d['fecha'],t,d['cv'],d['cl']))
    park[d['loc']].append(d['cl']+d['cv']); liga.append(d['cl']+d['cv'])
print('juegos con linea de total y rasgos',len(T))
NB=['ataque_local+def_visita L10','ataque_vis+def_local L10','idem temporada','idem temporada vis','parque x media','media liga','FIP abridores','temprano']
X=np.array([q['x'] for q in T]); line=np.array([q['line'] for q in T]); real=np.array([q['real'] for q in T])
po=np.array([q['po'] for q in T]); temps=np.array([q['temp'] for q in T]); co=np.array([q['over'] for q in T]); cu=np.array([q['under'] for q in T])
valid=real!=line; yo=(real>line).astype(float)
def ridge(Xt,yt,lam=5.0):
    mu=Xt.mean(0); sd=Xt.std(0)+1e-9; Z=(Xt-mu)/sd
    w=np.linalg.solve(Z.T@Z+lam*np.eye(Z.shape[1]),Z.T@(yt-yt.mean()))
    return lambda Xn: yt.mean()+((Xn-mu)/sd)@w
def fit_logit(F,y,off,C=0.1):
    k=F.shape[1]
    def f(w):
        e=off+w[0]+F@w[1:]; p=sg(e)
        return (np.sum(np.logaddexp(0,e)-y*e)+0.5*np.sum(w[1:]**2)/C, np.r_[np.sum(p-y),F.T@(p-y)+w[1:]/C])
    return minimize(f,np.zeros(k+1),jac=True,method='L-BFGS-B').x
def ll(p,y): p=np.clip(p,1e-9,1-1e-9); return -(y*np.log(p)+(1-y)*np.log(1-p))
P=np.full(len(T),np.nan); PRED=np.full(len(T),np.nan); PBASE=np.full(len(T),np.nan)
for t in sorted(set(temps)):
    tr=(temps<t); te=temps==t
    if tr.sum()<600: continue
    m=ridge(X[tr],real[tr]); pr_tr=m(X[tr]); pr_te=m(X[te]); PRED[te]=pr_te
    # residual del mercado: offset logit(po), rasgo (pred - linea) y (pred-linea)*...
    F_tr=np.c_[pr_tr-line[tr]]; F_te=np.c_[pr_te-line[te]]
    vt=tr&valid
    w=fit_logit(F_tr[valid[tr]],yo[vt],lg(po[vt]))
    P[te]=sg(lg(po[te])+w[0]+F_te@w[1:])
    # base tipo 'ajustado': solo sesgo constante del total sobre la linea, sin modelo
    wb=fit_logit(np.zeros((vt.sum(),1)),yo[vt],lg(po[vt])); PBASE[te]=sg(lg(po[te])+wb[0])
ok=~np.isnan(P)&valid
print('\n== TOTALES LMP walk-forward por temporada (n %d)'%ok.sum())
mae_m=np.mean(np.abs(PRED[ok]-real[ok])); mae_l=np.mean(np.abs(line[ok]-real[ok]))
print('MAE total: modelo %.2f vs linea de cierre %.2f'%(mae_m,mae_l))
d=ll(po[ok],yo[ok])-ll(P[ok],yo[ok]); db=ll(po[ok],yo[ok])-ll(PBASE[ok],yo[ok])
z=d.mean()/d.std()*math.sqrt(len(d)); zb=db.mean()/db.std()*math.sqrt(len(db))
h=len(d)//2
print('log-loss vs mercado: modelo %+.2f milesimas (z %.2f, mitades %+.2f / %+.2f) | solo sesgo constante %+.2f (z %.2f)'%(1000*d.mean(),z,1000*d[:h].mean(),1000*d[h:].mean(),1000*db.mean(),zb))
for t in sorted(set(temps[ok])):
    s=ok&(temps==t); dd=ll(po[s],yo[s])-ll(P[s],yo[s]); print('  %d n %3d  %+6.2f  over real %.1f%%'%(t,s.sum(),1000*dd.mean(),100*yo[s].mean()))
def apuestas(pp,et):
    for um in (0.02,0.04,0.06):
        evo=pp*co-1; evu=(1-pp)*cu-1
        sel=ok&((evo>um)|(evu>um))
        ladoO=evo>=evu
        g=np.where(ladoO,np.where(real>line,co-1,-1),np.where(real<line,cu-1,-1))[sel]
        print('  %s EV>%d%%: n %4d ROI %+5.1f%% z %+.2f'%(et,100*um,sel.sum(),100*g.mean(),g.mean()/g.std()*math.sqrt(len(g))))
apuestas(P,'modelo'); apuestas(PBASE,'sesgo')
np.save('/tmp/lmp_tot.npy',np.c_[P,po,co,cu,real,line,temps])
