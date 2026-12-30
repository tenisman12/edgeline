import sys; sys.path.insert(0,'/tmp/n'); sys.path.insert(0,'/home/user/edgeline')
from evaluador import *; import json
from scipy.stats import poisson,skellam
from modelos import hockey as H
g=pd.read_pickle('/tmp/n/pf.pkl'); GM=pd.read_pickle('/tmp/n/P.pkl')[['gameId','goals','goals_opp','hg','ag']]; g=g.merge(GM,on='gameId'); P=json.load(open('/tmp/n/prod.json')); g['xh']=[P.get(str(i),{}).get('xh',np.nan) for i in g.gameId]; g['xa']=[P.get(str(i),{}).get('xa',np.nan) for i in g.gameId]; g=g.dropna(subset=['xh','pf','win'])
def ph(a,b): return 1-skellam.cdf(0,a,b)+.55*skellam.pmf(0,a,b)
lo=np.full(len(g),-1.8); hi=-lo; xh,xa=g.xh.values,g.xa.values
for _ in range(30):
    m=(lo+hi)/2; v=ph(np.maximum(xh+m,.3),np.maximum(xa-m,.3)); lo=np.where(v<g.pf,m,lo); hi=np.where(v<g.pf,hi,m)
nh,na=np.maximum(xh+m,.3),np.maximum(xa-m,.3); mar=(g.hg-g.ag).values   # sin penales
def c(n,a,b,y): print(n,len(y),par(ll(a,y)-ll(b,y)),'calib',(b.mean()-y.mean()).round(3),'antes',(a.mean()-y.mean()).round(3))
c('local -1.5',1-skellam.cdf(1,xh,xa),1-skellam.cdf(1,nh,na),(mar>=2)*1.); c('visita -1.5',skellam.cdf(-2,xh,xa),skellam.cdf(-2,nh,na),(mar<=-2)*1.)
for L in(2,3): c(f'goles local {L}.5',1-poisson.cdf(L,xh),1-poisson.cdf(L,nh),(g.hg.values>L)*1.); c(f'goles visita {L}.5',1-poisson.cdf(L,xa),1-poisson.cdf(L,na),(g.ag.values>L)*1.)
