import sys; sys.path.insert(0,'/tmp/n')
from evaluador import *
import json
tag=sys.argv[1]; F=pd.read_pickle(f'/tmp/n/F_{tag}.pkl'); GM=F['GM']; pr=json.load(open('/tmp/n/prod.json')); GM['prod']=[pr.get(str(g),{}).get('p',np.nan) for g in GM.gameId]
def wf(X,off=None,lam=300.,ini=2015,y=None):
    X=X.astype(float); y=GM.win.values if y is None else y; o=np.zeros(len(X)) if off is None else off; P=np.full(len(X),np.nan); V=np.isfinite(y)&np.isfinite(o); X=X.copy(); 
    for s in range(ini,2028):
        a=V&(GM.season<s).values&(GM.season>2012).values; b=(GM.season==s).values&np.isfinite(o); mu,sd=X[a].mean(),X[a].std().replace(0,1); Z=((X-mu)/sd).clip(-4,4).fillna(0).values; Z=np.c_[np.ones(len(Z)),Z]; be=np.zeros(Z.shape[1]); L=np.diag(np.r_[1e-3,np.full(Z.shape[1]-1,lam)])
        for _ in range(10):
            p=sg(o[a]+Z[a]@be); be=be+np.linalg.solve(Z[a].T@(Z[a]*(p*(1-p))[:,None])+L,Z[a].T@(y[a]-p)-L@be)
        P[b]=sg(o[b]+Z[b]@be)
    return P,dict(zip(['c']+list(X),be.round(3)))
y=GM.win.values; q=GM.q.values
def cmp(n,p,b,m=None):
    k=np.isfinite(p)&np.isfinite(b)&np.isfinite(y)&(np.ones(len(y),bool) if m is None else m); print(f'{n:34s} n {k.sum()} acierto {((p[k]>.5)==y[k]).mean():.4f} vs {((b[k]>.5)==y[k]).mean():.4f} | {par(ll(b[k],y[k])-ll(p[k],y[k]))}')
def main():
    for v in('real','proy'):
        h,a=F[v]; D=h-a; E=[c for c in D if c.startswith('e_')]; J=['ofe','dfe','punt','vol','mins','pptal']; G=['port','port_c']; B=['desc','b2b']; M=D.assign(mkt=GM.mkt)
        for n,c in(('equipo',E+G+B),('jugadores',J+G+B),('eq+jug',E+J+G+B),('eq+jug+momios pasados',E+J+G+B+['mkt'])):
            p,be=wf(M[c]); cmp(f'{v} {n} vs prod',p,GM['prod'].values); cmp('     vs casa',p,q)
        print(be)
        for n,c in(('port',G),('jug',J),('todo',E+J+G+B),('jug+port',J+G),('todo+mkt',E+J+G+B+['mkt'])):
            p,be=wf(M[c],lg(q),1000.); cmp(f'{v} casa+{n} vs casa',p,q)
        print(be)
    k=np.isfinite(q)&np.isfinite(GM['prod'].values); cmp('prod vs casa',GM['prod'].values,q)
if __name__=='__main__': main()
