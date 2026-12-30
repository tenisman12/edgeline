import sys; sys.argv=['x','400_200000']; exec(open('/tmp/n/p8.py').read().split("if __name__=='__main__'")[0])
from scipy.stats import poisson
v='proy' ; 
def total(v):
    h,a=F[v]; X=(h+a).drop(columns=['desc']); tg=GM.tg.values.astype(float); base=GM.assign(tg=GM.tg).groupby('fecha').tg.agg(['sum','count']).cumsum().shift(1); e=GM.groupby('fecha').tg.agg(['sum','count']).shift(1).ewm(halflife=60).mean(); mu0=(e['sum']/e['count']).reindex(GM.fecha).values
    pt=np.array([pr.get(str(g),{}).get('t',np.nan) for g in GM.gameId]); pc=np.array([pr.get(str(g),{}).get('t_capa',np.nan) for g in GM.gameId]); P=np.full(len(X),np.nan)
    for s in range(2015,2028):
        a_=np.isfinite(tg)&np.isfinite(mu0)&(GM.season<s).values&(GM.season>2012).values; b=(GM.season==s).values; m,sd=X[a_].mean(),X[a_].std(); Z=np.c_[np.ones(len(X)),((X-m)/sd).clip(-4,4).fillna(0).values]; be=np.linalg.solve(Z[a_].T@Z[a_]+np.diag(np.r_[1,np.full(X.shape[1],1000.)]),Z[a_].T@(tg-mu0)[a_]); P[b]=mu0[b]+Z[b]@be
    for n,o in(('prod',pt),('capa',pc),('media liga',mu0),('linea casa',GM.tot.values)):
        k=np.isfinite(P)&np.isfinite(o)&np.isfinite(tg); d1=abs(o-tg)[k]; d2=abs(P-tg)[k]; print(v,'total MAE vs',n,k.sum(),d1.mean().round(4),d2.mean().round(4),par(d1-d2),'MSE',par(((o-tg)**2-(P-tg)**2)[k]))
    ov=GM.ov.where(GM.ov.between(1.5,2.6)&GM.un.between(1.5,2.6)); un=GM.un.where(ov.notna()); L=GM.tot.values; qo=((1/ov)/(1/ov+1/un)).fillna(.5).values
    y_=np.where(np.isnan(L)|(tg==L),np.nan,(tg>L)*1.); L0=np.nan_to_num(L,nan=6.); w=1-poisson.cdf(np.floor(L0),np.nan_to_num(P,nan=6.)); l=poisson.cdf(np.ceil(L0)-1,np.nan_to_num(P,nan=6.)); po=np.where(np.isfinite(P),w/(w+l),np.nan); po2=po
    X2=pd.DataFrame({'q':lg(qo),'m':lg(po)}); R=np.full(len(X2),np.nan)
    for s in range(2018,2028):
        tr=np.isfinite(y_)&np.isfinite(po)&(GM.season<s).values; b=np.isfinite(po)&(GM.season==s).values; Z=np.c_[np.ones(len(X2)),X2.fillna(0).values]; be=np.zeros(3)
        for _ in range(8): r=sg(Z[tr]@be); be+=np.linalg.solve(Z[tr].T@(Z[tr]*(r*(1-r))[:,None])+1e-3*np.eye(3),Z[tr].T@(y_[tr]-r))
        R[b]=sg(Z[b]@be)
    for n,c in(('solo',po),('apilado',R)):
        k=np.isfinite(c)&np.isfinite(y_)&ov.notna().values; print('  O/U',n,'vs casa',k.sum(),par(ll(qo[k],y_[k])-ll(c[k],y_[k])),'acierto',((c[k]>.5)==y_[k]).mean().round(4))
        for m in(.52,.55,.57): j=k&(np.maximum(c,1-c)>=m); od=np.where(c>=.5,ov,un); g_=np.where(c>=.5,y_,1-y_); jj=j&(od>=1.8); print('     p>=',m,int(g_[jj].sum()),jj.sum(),(g_[jj].mean() if jj.any() else 0).round(3),'ROI',np.where(g_[jj]==1,od[jj]-1,-1).mean().round(3) if jj.any() else 0)
    print('  pesos',be.round(2))
total('real'); total('proy')
# portero desconocido: mezcla de los porteros del equipo en sus ultimos 15 inicios
h,a=F['proy']; T=pd.concat([GM[['gameId','ht','season','fecha']].rename(columns={'ht':'t'}).assign(h=1,port=h.port.values,port_c=h.port_c.values),GM[['gameId','at','season','fecha']].rename(columns={'at':'t'}).assign(h=0,port=a.port.values,port_c=a.port_c.values)]).sort_values(['fecha','gameId'])
for c in('port','port_c'): T[c]=T.groupby('t')[c].transform(lambda s:s.shift(1).rolling(15,min_periods=1).mean()).fillna(0)
H=T[T.h==1].set_index('gameId').reindex(GM.gameId); A=T[T.h==0].set_index('gameId').reindex(GM.gameId); D=(h-a).assign(mkt=GM.mkt); D2=D.assign(port=(H.port-A.port).values,port_c=(H.port_c-A.port_c).values); p2,_=wf(D2); cmp('sin saber portero vs prod',p2,GM['prod'].values); cmp('   vs casa',p2,q); P2,_=apila([p2]); cmp('   apilado vs casa',P2,q)
p,_=wf(D)
for i,f in((2019,2022),(2023,2027)):
    m=GM.season.between(i,f).values; cmp(f'proy vs prod {i}-{f}',p,GM['prod'].values,m)
k=np.isfinite(p)&np.isfinite(y)
for lo,hi in((.5,.55),(.55,.6),(.6,.65),(.65,.7),(.7,1)):
    c=np.maximum(p,1-p); j=k&(c>=lo)&(c<hi)&(GM.season>=2019).values; print(lo,j.sum(),c[j].mean().round(3),((p[j]>.5)==y[j]).mean().round(3))
