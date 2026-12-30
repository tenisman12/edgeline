import sys; sys.argv=['x','400_200000']; exec(open('/tmp/n/p8.py').read().split("if __name__=='__main__'")[0])
sys.path.insert(0,'/home/user/edgeline'); from nucleo.lineas_hist import NHL as NN,_equipo
inv={_equipo('nhl',v_):k for k,v_ in NN.items()}
o=pd.read_csv('/home/user/edgeline/salida/odds_snapshots_2026.csv',encoding='utf-8-sig',low_memory=False); o=o[(o.liga=='nhl')&o.ml_home.notna()&o.ml_away.notna()]; o['t']=pd.to_datetime(o.ts_utc,utc=True); o['c']=pd.to_datetime(o.fecha_utc,utc=True); o=o[(o.t<o.c)]; print(o.casa.value_counts().to_dict())
o['ht']=o.home.map(lambda t:inv.get(_equipo('nhl',t))); o['at']=o.away.map(lambda t:inv.get(_equipo('nhl',t))); o['fecha']=(o.c-pd.Timedelta(hours=7)).dt.tz_localize(None).dt.normalize(); o=o.sort_values('t')
def d2(x): return dec(x)
o['a']=d2(o.ml_home); o['b']=d2(o.ml_away); v_=1/o.a+1/o.b; o=o[v_.between(1,1.12)]; U=o.groupby(['fecha','ht','at']).last()[['a','b','t','c']].reset_index(); F1=o.groupby(['fecha','ht','at']).first()[['a','b']].reset_index(); print(len(U),'h antes',((U.c-U.t).dt.total_seconds()/3600).median())
g=GM[GM.season==2027][['gameId','fecha','ht','at','win','prod']]; 
for vv in('real','proy'):
    h,a=F[vv]; D=(h-a).assign(mkt=GM.mkt); p,_=wf(D); 
    # apilado con pesos hasta 2025-26
    X=np.c_[np.ones(len(GM)),lg(q),lg(p)]; tr=np.isfinite(X).all(1)&np.isfinite(y)&(GM.season<2027).values; be=np.zeros(3)
    for _ in range(10): r=sg(X[tr]@be); be+=np.linalg.solve(X[tr].T@(X[tr]*(r*(1-r))[:,None])+1e-3*np.eye(3),X[tr].T@(y[tr]-r))
    G=g.assign(p=p[g.index]); G['fecha']=pd.to_datetime(G.fecha).astype('datetime64[ns]'); U['fecha']=U.fecha.astype('datetime64[ns]'); m=G.merge(U,on=['fecha','ht','at']); m=m[m.win.notna()]; m['q']=(1/m.a)/(1/m.a+1/m.b); m['s']=sg(be[0]+be[1]*lg(m.q)+be[2]*lg(m.p)); print(vv,'temporada 26-27 n',len(m),'de',len(G),be.round(2)); 
    for c in('q','prod','p','s'): print('  ',c,ll(m[c],m.win).mean().round(4),((m[c]>.5)==m.win).mean().round(4))
    print('   apilado vs casa',par(ll(m.q,m.win)-ll(m.s,m.win)),'| modelo vs casa',par(ll(m.q,m.win)-ll(m.p,m.win)),'| vs prod',par(ll(m['prod'],m.win)-ll(m.p,m.win)))
    P_=np.r_[m.s,1-m.s]; O=np.r_[m.a,m.b]; w=np.r_[m.win,1-m.win]; r=np.where(w==1,O-1,-1)
    for ev,pm in((0,0),(.02,0),(0,.55),(.02,.55)): e=(P_*O-1>=ev)&(O>=1.8)&(P_>=pm); print('    ',ev,pm,int(w[e].sum()),e.sum(),r[e].mean().round(3) if e.any() else '')
