import sys; sys.argv=['x','400_200000']; exec(open('/tmp/n/p8.py').read().split("if __name__=='__main__'")[0])
h,a=F['proy']; D=(h-a).astype(float); p,_=wf(D); P,be=apila([p]); cmp('final (sin momios pasados) vs prod',p,GM['prod'].values); cmp('final vs casa',p,q); cmp('apilado vs casa',P,q); bets(P,'final'); print('casa',be)
h2,a2=F['real']; p2,_=wf((h2-a2).astype(float)); P2,b2=apila([p2]); cmp('real vs prod',p2,GM['prod'].values); cmp('real apilado vs casa',P2,q); bets(P2,'real')
cal=np.isfinite(p)&np.isfinite(y); print('calibracion',p[cal].mean()-y[cal].mean())
tr=np.isfinite(y)&(GM.season>2012).values; mu,sd=D[tr].mean(),D[tr].std(); Z=((D-mu)/sd).clip(-4,4).fillna(0).values; Z=np.c_[np.ones(len(Z)),Z]; b=np.zeros(Z.shape[1]); L=np.diag(np.r_[1e-3,np.full(Z.shape[1]-1,300.)])
for _ in range(12): r=sg(Z[tr]@b); b+=np.linalg.solve(Z[tr].T@(Z[tr]*(r*(1-r))[:,None])+L,Z[tr].T@(y[tr]-r)-L@b)
# estado base (antes de 2024-25) de punteria y porteros, y xG congelado
S=pd.read_pickle('/tmp/n/tiros.pkl'); TJ=pd.concat([pd.read_pickle(f'/tmp/n/tj_{s}.pkl') for s in range(2011,2025)]); dd=GM.set_index('gameId').fecha
t=S[S.xg.notna()&S.tir.notna()&(S.season<2025)].groupby(['gameId','tir']).agg(xg=('xg','sum'),gl=('g','sum')).reset_index().rename(columns={'gameId':'g','tir':'p'}); t['p']=t.p.astype(int); sk=TJ[~TJ.G&(TJ.tot>0)].merge(t,on=['g','p'],how='left').fillna({'xg':0,'gl':0}); sk=sk.sort_values('g')
vivos=set(pd.concat([pd.read_pickle(f'/tmp/n/tj_{s}.pkl') for s in(2025,2026,2027)]).p)
def fin(e,x,hl):
    u=v=0.; k=.5**(1/hl)
    for i,j in zip(e,x): u=u*k+i; v=v*k+j
    return [round(u,3),round(v,3)]
pb={str(p_):fin((d.gl-d.xg).values,d.xg.values,250) for p_,d in sk[sk.p.isin(vivos)].groupby('p')}
n=S[S.xg.notna()&(S.season<2025)]; g=n.groupby(['gameId','goaliePlayerIdAgainst','h']).size(); T=n.groupby(['gameId','h']).agg(xg=('xg','sum'),gl=('g','sum'),gol=('goaliePlayerIdAgainst','first')).reset_index().sort_values('gameId')
po={str(int(k)):fin((d.xg-d.gl).values,d.xg.values,60)+fin((d.xg-d.gl).values,d.xg.values,8) for k,d in T.groupby('gol') if int(k) in vivos}
raw=pd.read_parquet('/tmp/hf/NHL_PBPS_GC_20262027.parquet',columns=['shotType']); 
import glob; cats=sorted(set().union(*[set(pd.read_parquet(f,columns=['shotType']).shotType.dropna()) for f in glob.glob('/tmp/hf/NHL_PBPS_GC_*')])); tt={c:i for i,c in enumerate(cats)}
XF=['distance','angle','st','ru','rb','md']; k=S.season.isin([2025,2026])&~S.en; print(cats,S.st.max()); m=lgb.train(dict(objective='binary',num_leaves=15,learning_rate=.12,min_data_in_leaf=300,verbose=-1,num_threads=4),lgb.Dataset(S.loc[k,XF].astype('float32'),S.g[k]),50); m.save_model('/home/user/edgeline/modelos/nhl_xg.txt')
gr={'ofe':'jugadores','dfe':'jugadores','punt':'jugadores','vol':'jugadores','mins':'jugadores','pptal':'jugadores','port':'portero','port_c':'portero','desc':'descanso','b2b':'descanso'}
json.dump(dict(version='2026-12-30',n=int(tr.sum()),c=round(float(b[0]),5),beta={c:round(float(v),5) for c,v in zip(D.columns,b[1:])},mu={c:round(float(v),6) for c,v in mu.items()},sd={c:round(float(v),6) for c,v in sd.items()},grupo={c:gr.get(c,'equipo') for c in D},con_casa=[round(float(v),4) for v in be],tipos_tiro=tt,punteria_base=pb,porteros_base=po),open('/home/user/edgeline/modelos/nhl_jugadores.json','w'),separators=(',',':'))
GM['pf']=p; GM[['gameId','fecha','ht','at','win','pf','prod']].to_pickle('/tmp/n/pf.pkl'); print(len(pb),len(po),b.round(3))
