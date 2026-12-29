# -*- coding: utf-8 -*-
# Evaluador comun: offset = casa sin comision, ridge y LightGBM por temporada (solo pasado). Ver LEEME.md
import os
AQUI=os.path.dirname(os.path.abspath(__file__))+'/'; REPO=os.path.dirname(os.path.dirname(AQUI[:-1]))+'/'
EXT=os.environ.get('EDGELINE_EXT','/mnt/project-files/datos-externos-29dic/'); HF=os.environ.get('EDGELINE_HF',EXT+'hf/'); TMP=os.environ.get('EDGELINE_TMP','/tmp/externos/'); os.makedirs(TMP,exist_ok=True)
import numpy as np,pandas as pd,warnings; warnings.filterwarnings('ignore')
import lightgbm as lgb
lg=lambda p:np.log(np.clip(p,1e-4,1-1e-4)/(1-np.clip(p,1e-4,1-1e-4))); sg=lambda x:1/(1+np.exp(-np.clip(x,-30,30)))
ll=lambda p,y:-(y*np.log(np.clip(p,1e-6,1))+(1-y)*np.log(np.clip(1-p,1e-6,1)))
def z(d): d=np.asarray(d,float); return d.mean()/d.std(ddof=1)*len(d)**.5
def par(d): d=np.asarray(d,float); h=len(d)//2; return f'{1000*d.mean():+.2f} z {z(d):+.2f} [{1000*d[:h].mean():+.1f}, {1000*d[h:].mean():+.1f}]'
def dec(x):
    x=pd.to_numeric(x,errors='coerce').astype(float); x=x.where(x.abs()>=100); return pd.Series(np.where(x>0,1+x/100,1-100/x),index=x.index)
def ridge(X,y,o,lam):
    b=np.zeros(X.shape[1]); P=np.eye(X.shape[1])*lam
    for _ in range(12):
        p=sg(o+X@b); b=b+np.linalg.solve(X.T@(X*(p*(1-p))[:,None])+P,X.T@(y-p)-P@b)
    return b
def reg(n,a,b,p,y,cm=1.75,pm=.6):
    """apuesta el lado con p>=pm a momio>=cm"""
    s1=(p>=pm)&(a>=cm); s2=((1-p)>=pm)&(b>=cm); w=np.r_[y[s1],1-y[s2]]; m=np.r_[a[s1],b[s2]]
    e1=(p*a-1>=.03)&(a>=cm); e2=((1-p)*b-1>=.03)&(b>=cm); we=np.r_[y[e1],1-y[e2]]; me=np.r_[a[e1],b[e2]]
    f=lambda w,m:'0 picks' if not len(w) else f'{int(w.sum())}/{len(w)} ({100*w.mean():.1f} %, ROI {100*(np.where(w==1,m-1,-1)).mean():+.1f})'
    return f'p>=60: {f(w,m)} | EV>=3 %: {f(we,me)}'
def evaluar(nombre,d,feats,min_temp=3,grupos=None):
    """d: season, orden cronologico, q (prob casa lado 1), a, b (momios), y (1/0/nan). feats firmados hacia el lado 1."""
    d=d[d.q.notna()&d.y.notna()&d.a.notna()&d.b.notna()].sort_values('fecha').reset_index(drop=True); S=sorted(d.season.unique())
    Xr=d[feats].astype(float); out={k:np.full(len(d),np.nan) for k in('rec','ridge','gbm')}; y=d.y.values.astype(float); o=lg(d.q.values)
    gr={k:np.full(len(d),np.nan) for k in(grupos or {})}
    for s in S[min_temp:]:
        a=(d.season<s).values; b=(d.season==s).values; mu,sd=Xr[a].mean(),Xr[a].std().replace(0,1).fillna(1); X=((Xr-mu)/sd).clip(-4,4).fillna(0).values
        X1=np.c_[np.ones(len(d)),o,X]; L=lambda k,l:np.r_[np.array([10.,10.]),np.full(k,l)]
        def fit(c,l,m): 
            M=X1[:,[0,1]+[2+i for i in c]]; W=np.diag(L(len(c),l)); be=np.zeros(M.shape[1])
            for _ in range(12):
                p=sg(o[m]+M[m]@be); be=be+np.linalg.solve(M[m].T@(M[m]*(p*(1-p))[:,None])+W,M[m].T@(y[m]-p)-W@be)
            return lambda t: sg(o[t]+M[t]@be)
        out['rec'][b]=fit([],1,a)(b)
        val=(d.season==max(d.season[a])).values; tr=a&~val; todas=list(range(len(feats)))
        l=min((100.,400.,1600.,6400.),key=lambda l:ll(fit(todas,l,tr)(val),y[val]).mean()); out['ridge'][b]=fit(todas,l,a)(b)
        for k in gr: gr[k][b]=fit([feats.index(f) for f in grupos[k]],l,a)(b)
        P=dict(objective='binary',num_leaves=7,learning_rate=.02,min_data_in_leaf=max(60,a.sum()//60),feature_fraction=.5,bagging_fraction=.7,bagging_freq=1,lambda_l2=50,verbose=-1,num_threads=1,seed=1)
        m=lgb.train(P,lgb.Dataset(X[a],y[a],init_score=o[a]),150); out['gbm'][b]=sg(o[b]+m.predict(X[b],raw_score=True))
    t=np.isfinite(out['rec']); base=ll(d.q.values[t],y[t]); print(f'== {nombre}: n {t.sum()}, temporadas {S[min_temp]}-{S[-1]}, acierto casa {((d.q.values[t]>.5)==(y[t]==1)).mean():.3f}')
    A,B_=d.a.values[t],d.b.values[t]
    for k in('rec','ridge','gbm'): print(f'   {k:6s} contra la casa {par(base-ll(out[k][t],y[t]))} | acierto {((out[k][t]>.5)==(y[t]==1)).mean():.3f} | {reg(k,A,B_,out[k][t],y[t])}')
    for k in gr: print(f'      grupo {k:14s} sobre casa recalibrada {par(ll(out["rec"][t],y[t])-ll(gr[k][t],y[t]))}')
    return d.assign(**out)
def asof(L,key,vals,hl,orden=('fecha',),lag=1):
    """media exponencial por juego, solo juegos anteriores. L ordenado; varios juegos."""
    L=L.sort_values(list(orden)); g=L.groupby(key)
    return pd.DataFrame({v:g[v].transform(lambda s:s.shift(lag).ewm(halflife=hl,min_periods=3).mean()) for v in vals},index=L.index).reindex(L.index)
