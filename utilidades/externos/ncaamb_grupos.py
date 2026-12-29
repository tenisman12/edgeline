# -*- coding: utf-8 -*-
# Medicion de los datos externos contra la linea de la casa (29-dic-2026). No la usa produccion. Ver LEEME.md
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from evaluador import *
R=pd.read_pickle(TMP+'nc_sp.pkl'); y=R.y.values; F=[c for c in R if c.startswith('d_')]
def corre(fs,l=1600,y=y,R=R):
    out=np.full(len(R),np.nan); X=R[fs].astype(float)
    for s in range(2016,2028):
        a=(R.season<s).values; b=(R.season==s).values; mu,sd=X[a].mean(),X[a].std().replace(0,1).fillna(1); Z=np.c_[np.ones(len(R)),((X-mu)/sd).clip(-4,4).fillna(0).values]; W=np.diag(np.r_[10,np.full(len(fs),float(l))]); be=np.zeros(Z.shape[1])
        for _ in range(6): p=sg(Z[a]@be); be=be+np.linalg.solve(Z[a].T@(Z[a]*(p*(1-p))[:,None])+W,Z[a].T@(y[a]-p)-W@be)
        out[b]=sg(Z[b]@be)
    return out,be
def rep(n,fs,mask=None):
    p,be=corre(fs); t=np.isfinite(p)&(R.season<=2027).values
    if mask is not None: t&=mask
    q=np.maximum(p,1-p); w=((p>.5)==(y==1)); e=t&(q>=.54); d=np.log(2)-ll(p[t],y[t]); f=t&(q>=.56); r=t&(R.season>=2024).values&(q>=.54)
    print(f'{n:26s} {par(d)} | p>=54: {w[e].sum()}/{e.sum()} {100*w[e].mean():.1f} | p>=56 {w[f].sum()}/{f.sum()} {100*w[f].mean():.1f} | 2024+ {w[r].sum()}/{r.sum()} {100*w[r].mean():.1f}'); return p,be
p,be=rep('todas',F); na=[f for f in F if 'aus' not in f]; rep('sin ausencias',na); rep('solo ausencias',[f for f in F if 'aus' in f]); rep('sin ausencias, solo largas',[f for f in na if '_l_' in f]); rep('sin ausencias, cortas',[f for f in na if '_c_' in f])
box=[f for f in na if f.split('_')[-1] in('pos','ort','tpp','tpa','ftr','ftp','tov','orb','desc')]; rep('box solo',box); rep('pbp solo',[f for f in na if f not in box])
s=pd.Series(be[1:],F).sort_values(key=abs,ascending=False); print(s.head(14).round(3).to_string())
R['fav']=np.where(R.sp<0,1,0); q=np.maximum(p,1-p); w=((p>.5)==(y==1)); e=np.isfinite(p)&(q>=.54); t=R[e].assign(w=w[e],dog=((p[e]>.5)!=(R.sp[e]<0)),casa=p[e]>.5); print(t.groupby('dog').w.agg(['size','mean']),t.groupby('casa').w.agg(['size','mean']),t.groupby(pd.cut(t.sp.abs(),[0,3,6,10,15,50])).w.agg(['size','mean']),t.groupby(t.fecha.dt.month).w.agg(['size','mean']))
