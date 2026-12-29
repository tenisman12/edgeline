# -*- coding: utf-8 -*-
# Congela el modelo de spread de NCAAB (temporadas hasta 2025-26) para utilidades/spread_ncaamb.py y comprueba que ese programa da lo mismo que la medicion.
#   python entrenar_spread_ncaamb.py <repo con spread_ncaamb.py>
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
src=open(os.path.dirname(os.path.abspath(__file__))+'/ncaamb_grupos.py').read().split("p,be=rep('todas'")[0]; exec(src)
import json; DEST=sys.argv[1]; sys.path.insert(0,DEST)
from utilidades import spread_ncaamb as Q
na=[f for f in F if 'aus' not in f]; a=(R.season<=2026).values; X=R[na].astype(float); mu,sd=X[a].mean(),X[a].std(); Z=np.c_[np.ones(len(R)),((X-mu)/sd).clip(-4,4).fillna(0).values]; Wt=np.diag(np.r_[10,np.full(len(na),1600.)]); be=np.zeros(Z.shape[1])
for _ in range(8): p=sg(Z[a]@be); be=be+np.linalg.solve(Z[a].T@(Z[a]*(p*(1-p))[:,None])+Wt,Z[a].T@(y[a]-p)-Wt@be)
ac=None
for s in range(2010,2027):
    t=Q.tiros(pd.read_parquet(EXT+f'ncaamb/pbp/{s}.parquet',columns=['team_id','text','score_value','is_field_goal','is_made_shot','shot_family','is_assisted'])); b=t.groupby('bin').pts.agg(['sum','size']); ac=b if ac is None else ac.mul(.5).add(b,fill_value=0)
bins={k:round(float(v),5) for k,v in (ac['sum']/ac['size']).items()}; bins['_media']=round(float(ac['sum'].sum()/ac['size'].sum()),5)
json.dump(dict(que='spread NCAAB, seguimiento sin dinero; congelado el 29-dic-2026',temporadas='2013-2026',n=int(a.sum()),const=float(be[0]),vars=[f[2:] for f in na],media=mu.round(8).tolist(),desv=sd.round(8).tolist(),coef=be[1:].round(8).tolist(),bins=bins),open(DEST+'/modelos/spread_ncaamb.json','w'),indent=1)
M=json.load(open(DEST+'/modelos/spread_ncaamb.json')); R['pm']=sg(Z@be)
E=Q.por_juego(pd.read_parquet(EXT+'ncaamb/equipos/2027.parquet'),pd.read_parquet(EXT+'ncaamb/pbp/2027.parquet',columns=Q.COL_PBP),M['bins']); r27=R[R.season==2027]; difs=[]
for d in ('2026-12-05','2026-12-12','2026-12-19'):
    L=Q.como_llegan(E[E.fecha<d]); 
    for g,pm in r27[pd.to_datetime(r27.fecha)==d][['game_id','pm']].values:
        e=E[E.game_id==int(g)].set_index('team_home_away'); h,v=(L[str(e.team_id[k])] for k in('home','away')); ds=[min(8,max(1,(pd.Timestamp(d)-pd.Timestamp(k['ultimo'])).days)) for k in(h,v)]; difs.append(abs(Q.p_cubre(M,h,v,*ds)-pm))
print('paridad: juegos',len(difs),'dif maxima',max(difs),'media',np.mean(difs))
x=r27; q=np.maximum(x.pm,1-x.pm); w=(x.pm>.5)==(x.y==1); print('2026-27 modelo congelado p>=54',int(w[q>=.54].sum()),int((q>=.54).sum()))
