# rasgos por partido. uso: p4.py rapm_tag
import sys; sys.path.insert(0,'/tmp/n')
from evaluador import *
tag=sys.argv[1]; GM=pd.read_pickle('/tmp/n/GM.pkl'); wk=pd.read_pickle('/tmp/n/wk.pkl'); GM['w']=wk.reindex(GM.gameId).values; GM=GM[GM.w.notna()].copy(); GM['w']=GM.w.astype(int)
TJ=pd.concat([pd.read_pickle(f'/tmp/n/tj_{y}.pkl') for y in range(2011,2028)]); sk=TJ[~TJ.G&(TJ.tot>0)].copy(); S=pd.read_pickle('/tmp/n/tiros.pkl')
ordg={g:i for i,g in enumerate(pd.concat([pd.Series(sorted(x for x in TJ.g.unique() if x<2011000000)),GM.sort_values(['fecha','gameId']).gameId]).tolist())}; sk['o']=sk.g.map(ordg); sk=sk[sk.o.notna()].sort_values(['o'])
def dec(s,hl,K,pr):   # media as-of con olvido y encogida a pr
    a=s.values; o=np.empty(len(a)); u=v=0.; dd=.5**(1/hl)
    for i,q in enumerate(a): o[i]=(u+K*pr)/(v+K); u=u*dd+q; v=v*dd+1
    return pd.Series(o,index=s.index)
gp=sk.groupby('p',sort=False); sk['aev']=gp.ev.transform(lambda s:dec(s,15,3,600.)); sk['app']=gp.pp.transform(lambda s:dec(s,15,3,60.)); sk['ash']=gp.sh.transform(lambda s:dec(s,15,3,60.)); sk['atot']=gp.tot.transform(lambda s:dec(s,15,3,800.))
# punteria y volumen del tirador
t=S[S.xg.notna()&S.tir.notna()].groupby(['gameId','tir']).agg(xg=('xg','sum'),gl=('g','sum')).reset_index().rename(columns={'gameId':'g','tir':'p'}); t['p']=t.p.astype(int); sk=sk.merge(t,on=['g','p'],how='left').fillna({'xg':0,'gl':0}); sk=sk.sort_values('o'); gp=sk.groupby('p',sort=False)
def fin(d):
    e=(d.gl-d.xg).values; x=d.xg.values; o=np.empty(len(d)); u=v=0.; dd=.5**(1/250)
    for i in range(len(d)): o[i]=u/(v+20.); u=u*dd+e[i]; v=v*dd+x[i]
    return pd.Series(o,index=d.index)
sk['fin']=pd.concat([fin(d) for _,d in gp[['gl','xg']]]); sk['axg']=gp.xg.transform(lambda s:dec(s,25,8,.12))
sk['w']=sk.g.map(wk); R=pd.read_pickle(f'/tmp/n/rapm_{tag}.pkl')[['w','p','o','d']].rename(columns={'o':'O','d':'D_'}); R['w']=R.w.astype(int); sk=sk[sk.w.notna()]; sk['w']=sk.w.astype(int); sk=sk[sk.g>2011000000]
def equipo(L):   # L: g,h,p + columnas as-of
    L=L.merge(R,on=['w','p'],how='left').fillna({'O':-.03,'D_':.02}); q=L.groupby(['g','h']); L['we']=5*L.aev/q.aev.transform('sum'); L['wp']=L.app/q.app.transform('sum')
    L['f1']=L.we*L.O; L['f2']=L.we*L.D_; L['f3']=L.axg*L.fin; L['f4']=L.wp*L.axg; q=L.groupby(['g','h']); return pd.DataFrame(dict(ofe=q.f1.sum(),dfe=q.f2.sum(),punt=q.f3.sum(),vol=q.axg.sum(),mins=q.atot.sum()/q.size(),pptal=q.f4.sum()))
real=equipo(sk[['g','h','p','w','aev','app','atot','fin','axg']])
# alineacion proyectada: la del juego anterior del equipo en la temporada, con el valor de cada quien a la fecha de hoy
tg=pd.concat([GM[['gameId','ht','season','fecha','w']].rename(columns={'ht':'team'}).assign(h=True),GM[['gameId','at','season','fecha','w']].rename(columns={'at':'team'}).assign(h=False)]).sort_values(['fecha','gameId']); tg['ga']=tg.groupby(['season','team']).gameId.shift(1); tg['ha']=tg.groupby(['season','team']).h.shift(1)
v=tg[tg.ga.notna()].copy(); v['ga']=v.ga.astype(int); v['ha']=v.ha.astype(bool); pr=v[['gameId','h','ga','ha','w']].merge(sk[['g','h','p','aev','app','atot','fin','axg']].rename(columns={'g':'ga','h':'ha'}),on=['ga','ha']).rename(columns={'gameId':'g'}); proy=equipo(pr[['g','h','p','w','aev','app','atot','fin','axg']])
# equipo as-of: tiros y especiales
n=S[S.xg.notna()].copy(); n['pp']=n.md>0; n['e5']=n.md==0
T=n.groupby(['gameId','h']).agg(xg=('xg','sum'),gl=('g','sum'),gol=('goaliePlayerIdAgainst','first')).join(n[n.e5].groupby(['gameId','h']).agg(xg5=('xg','sum'),f5=('g','size'))).join(n[n.pp].groupby(['gameId','h']).agg(xpp=('xg','sum'))).fillna({'xpp':0,'xg5':0,'f5':0}).reset_index()
T=T.merge(T.assign(h=~T.h)[['gameId','h','xg','gl','gol','xg5','f5','xpp']],on=['gameId','h'],suffixes=('','_r')).merge(tg[['gameId','h','team','season','fecha']],on=['gameId','h']).sort_values(['fecha','gameId']).reset_index(drop=True)
W=['xg5','f5','xpp','xg5_r','f5_r','xpp_r']; X=asof(T,['team'],W,25,('fecha','gameId')).add_prefix('e_'); T=pd.concat([T,X],axis=1)
T['gs']=T.xg_r-T.gl_r; g=T[T.gol_r.notna()].groupby('gol_r')
def gk(d,hl,K):
    e=d.gs.values; x=d.xg_r.values; o=np.empty(len(d)); u=v=0.; dd=.5**(1/hl)
    for i in range(len(d)): o[i]=u/(v+K); u=u*dd+e[i]; v=v*dd+x[i]
    return pd.Series(o,index=d.index)
T['port']=pd.concat([gk(d,60,100.) for _,d in g]); T['port_c']=pd.concat([gk(d,8,60.) for _,d in g]); T['port']=T.port.fillna(0); T['port_c']=T.port_c.fillna(0); T['nport']=g.cumcount().clip(upper=50)
T['desc']=T.groupby(['season','team']).fecha.diff().dt.days.clip(1,5).fillna(3); T['b2b']=(T.desc==1)*1.
# portero habitual (proyectado): el de mas inicios en los ultimos 10 -> solo como referencia de cuanto vale saberlo
T=T.set_index(['gameId','h'])
def junta(L): 
    K=T.join(L,how='left')[['ofe','dfe','punt','vol','mins','pptal']+['e_'+w for w in W]+['port','port_c','desc','b2b']]; K.index.names=['gameId','h']; return K.xs(True,level='h').reindex(GM.gameId).reset_index(drop=True),K.xs(False,level='h').reindex(GM.gameId).reset_index(drop=True)
real.index.names=proy.index.names=['gameId','h']
# fuerza por momios pasados
GM=GM.sort_values(['fecha','gameId']).reset_index(drop=True); q=((1/GM.mh)/(1/GM.mh+1/GM.ma)).where((1/GM.mh+1/GM.ma).between(.99,1.12)); GM['q']=q
r={}; se={}; pm=np.full(len(GM),np.nan); lq=lg(q).values; pend=[]; fa=None
for i,(h,a,s,f) in enumerate(zip(GM.ht,GM['at'],GM.season,GM.fecha)):
    if f!=fa:
        for h_,a_,e in pend: r[h_]=r.get(h_,0)+.12*e; r[a_]=r.get(a_,0)-.12*e
        pend=[]; fa=f
    for x in(h,a):
        if se.get(x)!=s: r[x]=.7*r.get(x,0); se[x]=s
    pm[i]=r[h]-r[a]
    if lq[i]==lq[i]: pend.append((h,a,lq[i]-.2-pm[i]))
GM['mkt']=pm
out={'GM':GM}
for k,L in(('real',real),('proy',proy)): out[k]=junta(L)
pd.to_pickle(out,f'/tmp/n/F_{tag}.pkl'); k=q.notna(); print(tag,len(GM),np.corrcoef(pm[k],lq[k])[0,1]); d=out['real'][0]-out['real'][1]; print(d[k.values].corrwith(pd.Series(lq)[k]).round(3).to_dict()); print(d.corrwith(GM.win).round(3).to_dict())
