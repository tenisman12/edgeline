# -*- coding: utf-8 -*-
# Medicion de los datos externos contra la linea de la casa (29-dic-2026). No la usa produccion. Ver LEEME.md
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from evaluador import *
import re
B=EXT+'nfl/'
C=['game_id','season','posteam','defteam','epa','success','pass','rush','qb_dropback','cpoe','wp','down','yardline_100','sack','qb_hit','interception','fumble_lost','yards_gained','game_seconds_remaining','fixed_drive','xpass','pass_oe','no_huddle','penalty_yards','special','air_yards','yards_after_catch']
import pyarrow.parquet as pq
R=[]
for y in range(2009,2027):
    f=pq.ParquetFile(B+f'pbp/{y}.parquet'); c=[x for x in C if x in f.schema_arrow.names]; p=f.read(columns=c).to_pandas()
    p=p[p.posteam.notna()&p.epa.notna()]; q=p[(p['pass']==1)|(p['rush']==1)].copy(); q['comp']=q.wp.between(.05,.95)
    q['exp']=(q.yards_gained>=np.where(q['pass']==1,20,12)).astype(float); q['to']=q.interception.fillna(0)+q.fumble_lost.fillna(0); q['pres']=q.sack.fillna(0)+q.qb_hit.fillna(0)
    k=['game_id','season','posteam','defteam']; w=q[q.comp]
    a=q.groupby(k).agg(jug=('epa','size'),epa=('epa','mean'),suc=('success','mean'),exp=('exp','mean'),to=('to','sum'),dr=('fixed_drive','nunique'))
    a['epa_p']=w[w['pass']==1].groupby(k).epa.mean(); a['epa_r']=w[w['rush']==1].groupby(k).epa.mean(); a['cpoe']=q.groupby(k).cpoe.mean(); a['pres']=q[q['pass']==1].groupby(k).pres.mean(); a['proe']=w.groupby(k).pass_oe.mean(); a['epa_temp']=w[w.down<=2].groupby(k).epa.mean()
    a['esp']=p[p.special==1].groupby(k).epa.sum() if 'special' in p else 0
    a['zr']=q[q.yardline_100<=20].groupby(k).epa.mean(); a['rit']=q.groupby(k).no_huddle.mean(); R.append(a.reset_index())
T=pd.concat(R); G=pd.read_csv(B+'games_1999_hoy.csv'); G=G[(G.season>=2009)&G.home_score.notna()&G.spread_line.notna()].copy(); G['fecha']=pd.to_datetime(G.gameday)
T=T.merge(G[['game_id','fecha']],on='game_id'); M=['jug','epa','suc','exp','to','dr','epa_p','epa_r','cpoe','pres','proe','epa_temp','esp','zr','rit']
T[M]=T[M].fillna(T.groupby('season')[M].transform('mean')); T=T.reset_index(drop=True)
for h,n in((5,'r'),(16,'l')):
    T[[f'o{n}_{m}' for m in M]]=asof(T,'posteam',M,h)[M]; T[[f'd{n}_{m}' for m in M]]=asof(T,'defteam',M,h)[M]
cols=[c for c in T if re.match(r'^[od][rl]_',c)]
O=T.set_index(['game_id','posteam'])[[c for c in cols if c[0]=='o']]; D=T.set_index(['game_id','defteam'])[[c for c in cols if c[0]=='d']]
# lesiones x snaps previos
sn=pd.concat([pd.read_parquet(B+f'snaps/{y}.parquet') for y in range(2012,2027)]); sn['pct']=sn[['offense_pct','defense_pct']].max(axis=1); sn['nm']=sn.player.str.lower().str.replace(r"[^a-z ]",'',regex=True).str.replace(r' (jr|sr|ii|iii|iv)$','',regex=True)
sn=sn.sort_values(['season','week']); sn['uso']=sn.groupby(['nm','team']).pct.transform(lambda s:s.ewm(halflife=3).mean())
inj=[]
for y in range(2012,2027):
    i=pd.read_parquet(B+f'lesiones/{y}.parquet'); inj.append(i[['season','week','team','full_name','position','report_status']])
inj=pd.concat(inj); inj['nm']=inj.full_name.str.lower().str.replace(r"[^a-z ]",'',regex=True).str.replace(r' (jr|sr|ii|iii|iv)$','',regex=True)
print('estatus',inj.report_status.value_counts().to_dict(), inj.groupby('season').size().to_dict())
inj=inj.dropna(subset=['season','week']); inj['w']=inj.report_status.map({'Out':1.,'Doubtful':.85,'Questionable':.3}).fillna(0); inj=inj[inj.w>0].copy(); inj['t']=(inj.season*100+inj.week).astype('int64')
sn['t']=(sn.season*100+sn.week).astype('int64'); u=sn[['nm','team','t','uso']].sort_values('t'); inj=pd.merge_asof(inj.sort_values('t'),u,on='t',by=['nm','team'],allow_exact_matches=False)
gp={'QB':'qb','T':'ol','G':'ol','C':'ol','OL':'ol','OT':'ol','WR':'hab','TE':'hab','RB':'hab','FB':'hab','DE':'fr','DT':'fr','NT':'fr','DL':'fr','LB':'fr','OLB':'fr','ILB':'fr','MLB':'fr','CB':'sec','S':'sec','SS':'sec','FS':'sec','DB':'sec'}
inj['g']=inj.position.map(gp); inj['v']=inj.w*inj.uso.fillna(0); I=inj.pivot_table(index=['season','week','team'],columns='g',values='v',aggfunc='sum').fillna(0); print('cobertura lesion',round(inj.uso.notna().mean(),2))
mk={'STL':'LA','SD':'LAC','OAK':'LV'}
for l in('home','away'):
    g=G[f'{l}_team']; 
    x=O.reindex(pd.MultiIndex.from_arrays([G.game_id,g.replace(mk)])); 
    G[[f'{l}_{c}' for c in x]]=x.values
    x=D.reindex(pd.MultiIndex.from_arrays([G.game_id,g.replace(mk)])); G[[f'{l}_{c}' for c in x]]=x.values
    x=I.reindex(pd.MultiIndex.from_arrays([G.season,G.week,g])); y=I.reindex(pd.MultiIndex.from_arrays([G.season,G.week,g.replace(mk)])); x=x.fillna(pd.DataFrame(y.values,index=x.index,columns=x.columns)) if len(x)==len(y) and x.index.is_unique else pd.DataFrame(np.where(np.isnan(x.values),y.values,x.values),columns=I.columns)
    G[[f'{l}_les_{c}' for c in I.columns]]=np.nan_to_num(x.values)
print('cobertura pbp',round(G.home_ol_epa.notna().mean(),3),'lesiones>0',{s:round(v,2) for s,v in (G[[c for c in G if '_les_' in c]].sum(axis=1)>0).groupby(G.season).mean().items()})
fs={};ft={}
for n in'rl':
    for m in M:
        fs[f's{n}_{m}']=(G[f'home_o{n}_{m}']+G[f'away_d{n}_{m}'])-(G[f'away_o{n}_{m}']+G[f'home_d{n}_{m}']); ft[f't{n}_{m}']=G[f'home_o{n}_{m}']+G[f'away_d{n}_{m}']+G[f'away_o{n}_{m}']+G[f'home_d{n}_{m}']
for c in I.columns: fs[f'les_{c}']=G[f'away_les_{c}']-G[f'home_les_{c}']; ft[f'lest_{c}']=G[f'away_les_{c}']+G[f'home_les_{c}']
fs['desc']=(G.home_rest-G.away_rest).clip(-7,7); ft['viento']=G.wind.fillna(0)*(G.roof=='outdoors'); ft['temp']=G.temp.fillna(65); ft['techo']=G.roof.isin(['dome','closed'])*1.
X=pd.concat([G[['game_id','season','fecha']],pd.DataFrame(fs),pd.DataFrame(ft)],axis=1)
def mercado(a,b): a,b=dec(a),dec(b); return a,b,(1/a)/(1/a+1/b)
a,b,q=mercado(G.home_spread_odds.fillna(-110),G.away_spread_odds.fillna(-110)); m=G.home_score-G.away_score-G.spread_line; ds=X.assign(a=a,b=b,q=q,y=np.where(m==0,np.nan,m>0))
a,b,q=mercado(G.home_moneyline,G.away_moneyline); m=G.home_score-G.away_score; dm=X.assign(a=a,b=b,q=q,y=np.where(m==0,np.nan,m>0))
a,b,q=mercado(G.over_odds.fillna(-110),G.under_odds.fillna(-110)); m=G.home_score+G.away_score-G.total_line; dt=X.assign(a=a,b=b,q=q,y=np.where(m==0,np.nan,m>0))
FS,FT=list(fs),list(ft); gs={'jugadas':[f for f in FS if f[:2] in('sr','sl')],'lesiones':[f for f in FS if f.startswith('les')],'descanso':['desc']}; gt={'jugadas':[f for f in FT if f[:2] in('tr','tl')],'lesiones':[f for f in FT if f.startswith('lest')],'clima':['viento','temp','techo']}
k=lambda d:d[d.season>=2012]
evaluar('NFL spread',k(ds),FS,grupos=gs); evaluar('NFL ganador',k(dm),FS,grupos=gs); evaluar('NFL total',k(dt),FT,grupos=gt)
