import sys; tag=sys.argv[1]; pl=len(sys.argv)>2; sys.argv=['x',tag]; exec(open('/tmp/n/p5.py').read().split("if __name__")[0])
if pl:
    rs=np.random.RandomState(int(3)); u=rs.rand(len(GM)); w=(u<np.nan_to_num(q,nan=.54)).astype(float); GM['win']=np.where(GM.win.isna(),np.nan,w); y=GM.win.values   # resultado sorteado con la p de la casa
def apila(ms):
    X=pd.DataFrame({'q':lg(q),**{str(i):lg(m) for i,m in enumerate(ms)}}); k=np.isfinite(X).all(axis=1).values; P=np.full(len(X),np.nan)
    for s in range(2018,2028):
        tr=k&np.isfinite(y)&(GM.season<s).values; b=k&(GM.season==s).values; Z=np.c_[np.ones(len(X)),X.fillna(0).values]; be=np.zeros(Z.shape[1])
        for _ in range(10): r=sg(Z[tr]@be); be+=np.linalg.solve(Z[tr].T@(Z[tr]*(r*(1-r))[:,None])+1e-3*np.eye(Z.shape[1]),Z[tr].T@(y[tr]-r))
        P[b]=sg(Z[b]@be)
    return P,be
def bets(P,n):
    for ini,fin in((2018,2022),(2023,2027)):
        k=GM.season.between(ini,fin).values&np.isfinite(y)&np.isfinite(P)&np.isfinite(q); p=np.r_[P[k],1-P[k]]; o=np.r_[GM.mh[k],GM.ma[k]]; w=np.r_[y[k],1-y[k]]; r=np.where(w==1,o-1,-1); t=[]
        for ev,pm in((.02,0),(.02,.55),(.0,.55)):
            e=(p*o-1>=ev)&(o>=1.8)&(p>=pm); t.append(f'EV{ev} p{pm}: {int(w[e].sum())}/{e.sum()} {100*w[e].mean():.1f}% ROI {100*r[e].mean():+.1f}')
        print('    ',n,ini,fin,' | '.join(t))
if __name__=='__main__':
    for v in('real','proy'):
        h,a=F[v]; D=(h-a).assign(mkt=GM.mkt); p,_=wf(D); P,be=apila([p]); cmp(f'{tag} {v} solo vs casa',p,q); cmp('  apilado vs casa',P,q); print('   ',be.round(2)); bets(P,v)
