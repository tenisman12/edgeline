import pandas as pd,numpy as np,lightgbm as lgb,warnings; warnings.filterwarnings('ignore')
from concurrent.futures import ProcessPoolExecutor as PE
B='/tmp/hf/NHL_%s_%d%d.parquet'
sk=[f'{s}Skater{i}PlayerId' for s in('home','away') for i in range(1,6)]
def rd(y):
    c=['gameId','gameTypeId','sortOrder','periodType','secondsElapsedInGame','isHome','eventTypeDescKey','isEmptyNetAgainst','homeSkaterCount','awaySkaterCount','homeIsEmptyNet','awayIsEmptyNet','goaliePlayerIdAgainst','homeGoaliePlayerId','awayGoaliePlayerId','distance','angle','shotType','isRush','isRebound','shootingPlayerId','scoringPlayerId','homeGoals','awayGoals']
    d=pd.read_parquet(B%('PBPS_GC',y,y+1),columns=c); d=d[d.gameTypeId.isin([2,3])&(d.periodType!='SO')&d.eventTypeDescKey.isin(['goal','shot-on-goal','missed-shot'])].copy(); d['season']=y+1; return d
if __name__=='__main__':
    with PE(4) as ex: S=pd.concat(ex.map(rd,range(2010,2027)))
    S=S.sort_values(['gameId','sortOrder']); S['g']=(S.eventTypeDescKey=='goal')*1; S['h']=S.isHome.astype(bool); S['en']=S.isEmptyNetAgainst.fillna(False).astype(bool); S['tir']=S.scoringPlayerId.fillna(S.shootingPlayerId)
    S['st']=S.shotType.astype('category').cat.codes; S['ru']=S.isRush.fillna(False).astype(int); S['rb']=S.isRebound.fillna(False).astype(int)
    S['md']=(np.where(S.h,1,-1)*(S.homeSkaterCount-S.awaySkaterCount)).clip(-2,2)
    XF=['distance','angle','st','ru','rb','md']; S['xg']=np.nan; Xs=S[XF].astype('float32')
    for s in range(2011,2028):
        tr=(S.season.between(s-2,s-1) if s>2011 else S.season==2011)&~S.en
        m=lgb.train(dict(objective='binary',num_leaves=15,learning_rate=.12,min_data_in_leaf=300,verbose=-1,num_threads=4),lgb.Dataset(Xs[tr],S.g[tr]),50); k=(S.season==s)&~S.en; S.loc[k,'xg']=m.predict(Xs[k])
    k=S[S.xg.notna()&(S.season>2012)]; from sklearn.metrics import roc_auc_score as auc; print('AUC',auc(k.g,k.xg)); print((k.groupby('season').g.sum()/k.groupby('season').xg.sum()).round(3).to_dict())
    S.drop(columns=['shotType','isRush','isRebound','shootingPlayerId','scoringPlayerId']).to_pickle('/tmp/n/tiros.pkl'); print(len(S),S.tir.isna().mean())
