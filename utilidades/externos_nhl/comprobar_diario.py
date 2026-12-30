import sys,json,pandas as pd,numpy as np; sys.path.insert(0,'/home/user/edgeline')
import nucleo.nhl_jugadores as N, os
pf=pd.read_pickle('/tmp/n/pf.pkl'); hk=pd.read_csv('/home/user/edgeline/trabajo/datos/datos/hockey.csv',encoding='utf-8-sig',low_memory=False); hk=hk[(hk.league=='NHL')&(hk.is_home==1)].set_index(hk.gamePk.astype(str).str.split('.').str[0]) if 0 else hk[(hk.league=='NHL')&(hk.is_home==1)]
hk['gameId']=hk.gamePk.astype(int); m=pf.merge(hk[['gameId','starter_goalie','starter_goalie_opp','game_date']],on='gameId')
N._C[os.path.join(N.BASE,'modelos','nhl_jugadores.json')]=json.load(open('/home/user/edgeline/modelos/nhl_jugadores.json')); X=[]
for d in('2026-11-10','2026-12-05','2026-12-28'):
    E=json.load(open(f'/tmp/par/{d}.json')); E['datos_hasta']=str(pd.Timestamp.today().date()); N._C[os.path.join(N.BASE,'salida','nhl_jugadores.json')]=E
    for r in m[m.game_date.str[:10]==d].itertuples():
        p=N.predecir(r.ht,r.at,d,r.starter_goalie,r.starter_goalie_opp); X.append((d,r.ht,r.at,round(r.pf,4),p.get('p_home'),p.get('porteros'),p.get('motivo'),p.get('partes_pp')))
x=pd.DataFrame(X); print(x.to_string()); print((x[3]-x[4]).abs().describe(),np.corrcoef(x[3],x[4]))
