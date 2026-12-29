# -*- coding: utf-8 -*-
# Medicion de los datos externos contra la linea de la casa (29-dic-2026). No la usa produccion. Ver LEEME.md
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from evaluador import *
import os
B=HF+'RentoSaijo__NHL_DB/data/game/pbps/gc/NHL_PBPS_GC_%d%d.parquet'
ID={1:'NJD',2:'NYI',3:'NYR',4:'PHI',5:'PIT',6:'BOS',7:'BUF',8:'MTL',9:'OTT',10:'TOR',11:'ATL',12:'CAR',13:'FLA',14:'TBL',15:'WSH',16:'CHI',17:'DET',18:'NSH',19:'STL',20:'CGY',21:'COL',22:'EDM',23:'VAN',24:'ANA',25:'DAL',26:'LAK',28:'SJS',29:'CBJ',30:'MIN',52:'WPG',53:'ARI',54:'VGK',55:'SEA',59:'UTA',68:'UTA'}
NK={'Devils':'NJD','Islanders':'NYI','Rangers':'NYR','Flyers':'PHI','Penguins':'PIT','Bruins':'BOS','Sabres':'BUF','Canadiens':'MTL','Senators':'OTT','Maple Leafs':'TOR','Thrashers':'ATL','Hurricanes':'CAR','Panthers':'FLA','Lightning':'TBL','Capitals':'WSH','Blackhawks':'CHI','Red Wings':'DET','Predators':'NSH','Blues':'STL','Flames':'CGY','Avalanche':'COL','Oilers':'EDM','Canucks':'VAN','Ducks':'ANA','Stars':'DAL','Kings':'LAK','Sharks':'SJS','Blue Jackets':'CBJ','Wild':'MIN','Jets':'WPG','Coyotes':'ARI','Golden Knights':'VGK','Kraken':'SEA'}
if not os.path.exists(TMP+'nhl_s.pkl'):
    c=['gameId','gameTypeId','sortOrder','periodType','secondsElapsedInGame','eventOwnerTeamId','isHome','eventTypeDescKey','isEmptyNetAgainst','manDifferential','goaliePlayerIdAgainst','distance','angle','shotType','isRush','isRebound','homeGoals','awayGoals']
    P=[]
    for y in range(2010,2027):
        d=pd.read_parquet(B%(y,y+1),columns=c); d=d[d.gameTypeId.isin([2,3])&(d.periodType!='SO')&d.eventTypeDescKey.isin(['goal','shot-on-goal','missed-shot'])]; d['season']=y+1; P.append(d)
    pd.concat(P).to_pickle(TMP+'nhl_s.pkl')
S=pd.read_pickle(TMP+'nhl_s.pkl').sort_values(['gameId','sortOrder']); S['g']=(S.eventTypeDescKey=='goal')*1; S['h']=S.isHome.astype(bool); S['en']=S.isEmptyNetAgainst.fillna(False).astype(bool)
S['st']=S.shotType.astype('category').cat.codes; S['ru']=S.isRush.fillna(False).astype(int); S['rb']=S.isRebound.fillna(False).astype(int); S['md']=S.manDifferential.fillna(0).clip(-2,2)
XF=['distance','angle','st','ru','rb','md']; S['xg']=np.nan
for s in range(2011,2028):
    tr=S[(S.season.between(s-2,s-1) if s>2011 else S.season==2011)&~S.en]; m=lgb.train(dict(objective='binary',num_leaves=15,learning_rate=.1,min_data_in_leaf=300,verbose=-1,num_threads=3),lgb.Dataset(tr[XF],tr.g),60); k=(S.season==s)&~S.en; S.loc[k,'xg']=m.predict(S.loc[k,XF])
from sklearn.metrics import roc_auc_score as auc
k=S[S.xg.notna()&(S.season>2012)]; print('xG AUC',round(auc(k.g,k.xg),3),'goles/xG',round(k.g.sum()/k.xg.sum(),3))
S['ev5']=S.md.eq(0)&~S.en; S['pp']=S.md.gt(0)&~S.en; n=S[~S.en]
G=n.groupby(['season','gameId','h']).agg(xg=('xg','sum'),gl=('g','sum'),fen=('g','size'),gol=('goaliePlayerIdAgainst','first'),team=('eventOwnerTeamId','first'),dist=('distance','mean'),alto=('xg',lambda s:(s>.12).sum())).reset_index()
x=n[n.ev5].groupby(['gameId','h']).agg(xg5=('xg','sum'),g5=('g','sum'),f5=('g','size')).reset_index(); y=n[n.pp].groupby(['gameId','h']).agg(xgpp=('xg','sum'),npp=('g','size'),gpp=('g','sum')).reset_index(); G=G.merge(x,how='left',on=['gameId','h']).merge(y,how='left',on=['gameId','h']).fillna({'xgpp':0,'npp':0,'gpp':0})
# primeros 10 min empatados no: ventaja de marcador, solo xG con diferencia <=1
G['suerte']=G.gl-G.xg
f=S.groupby('gameId')[['homeGoals','awayGoals']].last(); lastg=S.groupby('gameId').tail(1).set_index('gameId'); fh=S[S.g==1].groupby(['gameId','h']).size().unstack(fill_value=0).reindex(S.gameId.unique(),fill_value=0)
H=G[G.h].set_index('gameId'); A=G[~G.h].set_index('gameId'); GM=pd.DataFrame({'season':H.season,'ht':H.team.map(ID),'at':A.team.reindex(H.index).map(ID)}).join(fh.rename(columns={True:'hg',False:'ag'})).reset_index().sort_values('gameId')
# momios
z=pd.read_csv(EXT+'limpio/nhl_2011_2021.csv.gz').drop_duplicates(['date','home_team','away_team']); NK.update({'Tampa':'TBL','Tampa Bay':'TBL','NY Islanders':'NYI','WinnipegJets':'WPG','Arizonas':'ARI','St.Louis':'STL','Phoenix':'ARI','SeattleKraken':'SEA'}); z['ht']=z.home_team.map(NK); z['at']=z.away_team.map(NK); print('sin mapa',set(z.home_team[z.ht.isna()])); z['season']=pd.to_datetime(z.date).apply(lambda d:d.year+(d.month>=9)); z.loc[(pd.to_datetime(z.date)>='2020-08-01')&(pd.to_datetime(z.date)<'2020-11-01'),'season']=2020
z=z[z.ht.notna()&z['at'].notna()].drop_duplicates(['date','ht','at']).sort_values('date'); z['r']=z.groupby(['season','ht','at']).cumcount(); z['nn']=z.groupby(['season','ht','at']).r.transform('size'); GM['r']=GM.groupby(['season','ht','at']).cumcount(); GM['nn']=GM.groupby(['season','ht','at']).r.transform('size')
GM=GM.merge(z[['season','ht','at','r','nn','date','home_final','away_final','home_close_ml','away_close_ml','close_over_under','close_over_under_odds']],on=['season','ht','at','r','nn'],how='left')
bad=~((GM.home_final-GM.hg).between(0,1)&(GM.away_final-GM.ag).between(0,1)); print('SBR con cruce',GM.date.notna().mean(),'marcador mal',(bad&GM.date.notna()).sum()); GM.loc[bad,['date','home_close_ml','away_close_ml','close_over_under']]=np.nan
hk=pd.read_csv(REPO+'trabajo/datos/datos/hockey.csv',encoding='utf-8-sig',low_memory=False); hk=hk[(hk.league=='NHL')&(hk.is_home==1)]; hk['gameId']=pd.to_numeric(hk.gamePk,errors='coerce'); GM=GM.merge(hk[['gameId','game_date','goals','goals_opp']].dropna(subset=['gameId']).drop_duplicates('gameId'),on='gameId',how='left')
GM['fecha']=pd.to_datetime(GM.game_date.fillna(GM.date)); GM=GM.sort_values('gameId'); GM['fecha']=GM.groupby('season').fecha.ffill(); GM['fecha']=GM.groupby('season').fecha.bfill()
en=pd.read_csv(REPO+'trabajo/datos/datos/equipos/espn_nhl_juegos.csv'); sys.path.insert(0,REPO)
from nucleo.lineas_hist import NHL as NN,_equipo
inv={_equipo('nhl',v):k for k,v in NN.items()}; inv['arizona coyotes']='ARI'
en['ht']=en.local.map(lambda t:inv.get(_equipo('nhl',t))); en['at']=en.visita.map(lambda t:inv.get(_equipo('nhl',t))); print('ESPN sin mapa',set(en.local[en.ht.isna()]))
c=pd.read_csv(REPO+'trabajo/datos/datos/mercado/espn_cuotas.csv',low_memory=False); c=c[(c.liga=='nhl')&~c.casa.str.lower().str.contains('live odds|teamrankings|accuscore|numberfire')]
for a,b in(('ml_home','mh'),('ml_away','ma'),('over','ov'),('under','un')): c[b]=dec(c[a])
v=(1/c.mh+1/c.ma); c.loc[~v.between(1.0,1.12),['mh','ma']]=np.nan
md=lambda s:s.dropna().mode().iloc[0] if s.notna().any() else np.nan
M=c.groupby('game_id').agg(mh=('mh','median'),ma=('ma','median'),tot=('total',md)).reset_index(); w=c.merge(M[['game_id','tot']],on='game_id'); w=w[w.total==w.tot].groupby('game_id')[['ov','un']].median().reset_index(); M=M.merge(w,on='game_id',how='left').merge(en[['game_id','game_date','ht','at']],on='game_id'); M['fecha']=pd.to_datetime(M.game_date).astype(GM.fecha.dtype)
M=M[M.ht.notna()&M['at'].notna()].drop(columns=['game_id','game_date']).drop_duplicates(['fecha','ht','at']).sort_values('fecha'); print('fechas ESPN',{k:M.merge(GM.assign(fecha=GM.fecha+pd.Timedelta(days=k))[['fecha','ht','at']],on=['fecha','ht','at']).shape[0] for k in(-1,0,1)},len(M))
GM=GM[GM.fecha.notna()&GM.ht.notna()&GM['at'].notna()].drop_duplicates('gameId').sort_values('fecha')
z['fecha']=pd.to_datetime(z.date).astype(GM.fecha.dtype); GM=GM.merge(z[['fecha','ht','at','home_close_ml','away_close_ml','close_over_under','close_over_under_odds','home_final','away_final']].add_suffix('_2').rename(columns={'fecha_2':'fecha','ht_2':'ht','at_2':'at'}),on=['fecha','ht','at'],how='left')
k2=GM.home_close_ml.isna()&(GM.home_final_2==GM.goals)&(GM.away_final_2==GM.goals_opp)
for k in('home_close_ml','away_close_ml','close_over_under','close_over_under_odds'): GM[k]=GM[k].where(~k2,GM[k+'_2'])
GM=pd.merge_asof(GM,M.assign(fm=M.fecha),on='fecha',by=['ht','at'],direction='nearest',tolerance=pd.Timedelta(days=1)); d_=GM.duplicated(['ht','at','fm'],keep=False)&GM.fm.notna(); GM.loc[d_,['mh','ma','tot','ov','un']]=np.nan; GM=GM.sort_values(['fecha','gameId'])
GM['mh']=GM.mh.fillna(GM.home_close_ml); GM['ma']=GM.ma.fillna(GM.away_close_ml); GM['tot']=GM.tot.fillna(GM.close_over_under)
hh=GM.goals.fillna(GM.home_final); aa=GM.goals_opp.fillna(GM.away_final); GM['win']=np.where(hh.isna()|aa.isna()|(hh==aa),np.nan,(hh>aa)*1.); GM['tg']=hh+aa; print('final max',GM.tg.max(),GM.groupby('season').agg(n=('mh','size'),ml=('mh','count'),tot=('tot','count'),y=('win','count')).T.to_string())
# as-of
L=G.merge(GM[['gameId','fecha']],on='gameId'); L=L.merge(L[['gameId','h','xg','gl','fen','xg5','g5','f5','xgpp','npp','suerte','alto','gol']].assign(h=lambda d:~d.h).rename(columns={k:'r_'+k for k in('xg','gl','fen','xg5','g5','f5','xgpp','npp','suerte','alto','gol')}),on=['gameId','h']); L=L.sort_values(['fecha','gameId']).reset_index(drop=True)
W=['xg','fen','xg5','f5','xgpp','npp','suerte','alto','r_xg','r_fen','r_xg5','r_f5','r_xgpp','r_npp','r_suerte','r_alto']
X1=asof(L,['team'],W,5,('fecha','gameId')); X2=asof(L,['team'],W,30,('fecha','gameId')); X1.columns=['c_'+k for k in W]; X2.columns=['l_'+k for k in W]; L=pd.concat([L,X1,X2],axis=1)
# portero propio = goaliePlayerIdAgainst de los tiros del rival (r_gol); GSAx = xg rival - goles rival
L['gs']=L.r_xg-L.r_gl; g=L[L.r_gol.notna()].groupby('r_gol'); L['cs']=g.gs.transform(lambda s:s.shift(1).ewm(halflife=60,ignore_na=True).mean()*0+s.shift(1).fillna(0).ewm(halflife=60,adjust=False).mean()*1); L['nx']=g.cumcount(); L['port']=(g.gs.transform(lambda s:s.shift(1).fillna(0).ewm(halflife=40).sum()) if hasattr(g.gs,'ewm') else 0)
dd=0.5**(1/40); 
def rk(s):
    a=s.values; o=np.empty(len(a)); u=v=0.
    for i,q in enumerate(a): o[i]=u/(v+25); u=u*dd+q; v=v*dd+1
    return pd.Series(o,index=s.index)
L['port']=g.gs.transform(rk); L['port']=L.port.fillna(0); L['port_c']=g.gs.transform(lambda s:s.shift(1).rolling(8,min_periods=1).sum()/ (s.shift(1).rolling(8,min_periods=1).count()+8)).fillna(0); L['desc']=L.groupby(['season','team']).fecha.diff().dt.days.clip(1,5).fillna(3)
K=['c_'+k for k in W]+['l_'+k for k in W]+['port','port_c','desc']; h=L[L.h].set_index('gameId').reindex(GM.gameId)[K].reset_index(drop=True); a=L[~L.h].set_index('gameId').reindex(GM.gameId)[K].reset_index(drop=True); GM=GM.reset_index(drop=True)
Xs=(h-a).add_prefix('d_'); Xt=(h+a).add_prefix('t_'); b=GM[['season','fecha']]; ok=(GM.groupby('season').cumcount()>=60)
gr=lambda F:{'xg':[f for f in F if re.search('xg|alto',f) and 'pp' not in f],'volumen':[f for f in F if re.search('fen|_f5',f)],'suerte':[f for f in F if 'suerte' in f],'portero':[f for f in F if 'port' in f],'especiales':[f for f in F if 'pp' in f],'descanso':[f for f in F if 'desc' in f]}
import re
q=(1/GM.mh)/(1/GM.mh+1/GM.ma); D=pd.concat([b,Xs],axis=1).assign(q=q.where((1/GM.mh+1/GM.ma).between(.99,1.12)),a=GM.mh,b=GM.ma,y=GM.win)[ok]; evaluar('NHL ganador',D[D.season>=2012],list(Xs),grupos=gr(list(Xs)))
o,u=GM.ov.where(GM.ov.between(1.5,2.6)&GM.un.between(1.5,2.6)),GM.un.where(GM.ov.between(1.5,2.6)&GM.un.between(1.5,2.6))
# SBR trae solo el momio del over; el under se completa con 4.5 % de comision
so=dec(GM.close_over_under_odds); so=so.where(so.between(1.6,2.5)); un=1/(1.045-1/so); o=o.fillna(1.909); u=u.fillna(1.909)
D=pd.concat([b,Xt],axis=1).assign(q=(1/o)/(1/o+1/u),a=o,b=u,y=np.where(GM.tot.isna()|GM.tg.isna()|(GM.tg==GM.tot),np.nan,(GM.tg>GM.tot)*1.))[ok]; evaluar('NHL total',D[D.season>=2012],list(Xt),grupos=gr(list(Xt)))
