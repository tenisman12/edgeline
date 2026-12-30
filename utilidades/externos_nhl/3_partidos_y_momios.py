import sys; sys.path.insert(0,'/tmp/n')
from evaluador import *
REPO='/home/user/edgeline/'
import re
ID={1:'NJD',2:'NYI',3:'NYR',4:'PHI',5:'PIT',6:'BOS',7:'BUF',8:'MTL',9:'OTT',10:'TOR',11:'ATL',12:'CAR',13:'FLA',14:'TBL',15:'WSH',16:'CHI',17:'DET',18:'NSH',19:'STL',20:'CGY',21:'COL',22:'EDM',23:'VAN',24:'ANA',25:'DAL',26:'LAK',28:'SJS',29:'CBJ',30:'MIN',52:'WPG',53:'ARI',54:'VGK',55:'SEA',59:'UTA',68:'UTA'}
NK={'Devils':'NJD','Islanders':'NYI','Rangers':'NYR','Flyers':'PHI','Penguins':'PIT','Bruins':'BOS','Sabres':'BUF','Canadiens':'MTL','Senators':'OTT','Maple Leafs':'TOR','Thrashers':'ATL','Hurricanes':'CAR','Panthers':'FLA','Lightning':'TBL','Capitals':'WSH','Blackhawks':'CHI','Red Wings':'DET','Predators':'NSH','Blues':'STL','Flames':'CGY','Avalanche':'COL','Oilers':'EDM','Canucks':'VAN','Ducks':'ANA','Stars':'DAL','Kings':'LAK','Sharks':'SJS','Blue Jackets':'CBJ','Wild':'MIN','Jets':'WPG','Coyotes':'ARI','Golden Knights':'VGK','Kraken':'SEA'}
S=pd.read_pickle('/tmp/n/tiros.pkl'); fh=S[S.g==1].groupby(['gameId','h']).size().unstack(fill_value=0).reindex(S.gameId.unique(),fill_value=0)
gg=pd.concat([pd.read_pickle(f'/tmp/n/gg_{y}.pkl') for y in range(2011,2028)]); GM=gg.assign(season=S.drop_duplicates('gameId').set_index('gameId').season.reindex(gg.index)).dropna(); GM['ht']=GM.ht.astype(int).map(ID); GM['at']=GM['at'].astype(int).map(ID); GM.index.name='gameId'
GM=GM.join(fh.rename(columns={True:'hg',False:'ag'})).reset_index().sort_values('gameId')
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
GM.reset_index(drop=True).to_pickle('/tmp/n/GM.pkl'); print(GM.shape,GM.columns.tolist())
