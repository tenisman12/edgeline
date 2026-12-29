# -*- coding: utf-8 -*-
# Medicion de los datos externos contra la linea de la casa (29-dic-2026). No la usa produccion. Ver LEEME.md
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from evaluador import *
from concurrent.futures import ProcessPoolExecutor
import pyarrow.parquet as pq
lg_=sys.argv[1]; B=EXT+f'{lg_}/'
def pbp(y):
    c=['game_id','team_id','home_team_id','away_team_id','is_field_goal','is_made_shot','text','score_value','type_text','shot_distance','shot_family','is_garbage_time','is_transition','sc_play_pts','offense_team_id','possession_number','is_live_ball_turnover','is_putback','is_assisted','is_free_throw','game_spread','home_favorite','game_spread_available','home_team_spread']
    f=pq.ParquetFile(B+f'pbp/{y}.parquet'); c=[x for x in c if x in f.schema_arrow.names]; p=f.read(columns=c).to_pandas()
    sp=p.groupby('game_id')[['home_team_spread','game_spread_available']].first()
    s=p[p.is_field_goal.fillna(False).astype(bool)&p.team_id.notna()].copy(); s['tres']=s.text.astype(str).str.contains('three point|3-pt|3 point',case=False,regex=True)|((s.score_value==3)&s.is_made_shot.fillna(False).astype(bool))
    dist=pd.to_numeric(s.shot_distance,errors='coerce') if lg_=='nba' else pd.Series(-1.,index=s.index)
    s['bin']=s.tres.astype(int).astype(str)+'_'+s.shot_family.astype(str)+'_'+pd.cut(dist.fillna(-1),[-2,-.5,3,8,14,19,23.5,26,99]).astype(str)
    s['made']=s.is_made_shot.fillna(False).astype(float); s['pts']=s.made*np.where(s.tres,3,2)
    b=s.groupby('bin').pts.agg(['sum','size'])
    s['aro']=s.shot_family.isin(['layup','dunk','tip']).astype(float); s['ast']=s.is_assisted.fillna(False).astype(float)
    g=p[~p.is_garbage_time.fillna(False).astype(bool)&p.offense_team_id.notna()]
    q=g.groupby(['game_id','offense_team_id']).agg(pt=('sc_play_pts','sum'),po=('possession_number','nunique'),tr=('is_transition','mean')).reset_index().rename(columns={'offense_team_id':'team_id'}); q['lim']=100*q.pt/q.po.clip(lower=20)
    s['season']=y
    n=s.groupby(['game_id','team_id','bin']).agg(k=('pts','size'),pts=('pts','sum')).reset_index()
    a=s.groupby(['game_id','team_id']).agg(aro=('aro','mean'),ast=('ast','mean')).reset_index()
    return y,b,n,a,q[['game_id','team_id','lim','tr']],sp
if __name__=='__main__':
    Y=range(2010,2028); E=pd.concat([pd.read_parquet(B+f'equipos/{y}.parquet') for y in Y]); E=E.drop_duplicates(['game_id','team_id']); E['fecha']=pd.to_datetime(E.game_date)
    with ProcessPoolExecutor(3) as ex: R=list(ex.map(pbp,Y))
    ac=None; P=[]; SP=pd.concat([r[5] for r in R])
    for y,b,n,a,q,_ in R:
        ref=b if ac is None else ac; r=(ref['sum']/ref['size']); m=ref['sum'].sum()/ref['size'].sum(); n['x']=n.k*n.bin.map(r).fillna(m); ac=b if ac is None else ac.mul(.5).add(b,fill_value=0)
        z_=n.groupby(['game_id','team_id'])[['k','pts','x']].sum(); z_['xefg']=z_.x/z_.k; z_['suerte']=(z_.pts-z_.x)/z_.k; P.append(z_[['xefg','suerte']].reset_index().merge(a,on=['game_id','team_id']).merge(q,on=['game_id','team_id'],how='left'))
    P=pd.concat(P); E=E.merge(P,on=['game_id','team_id'],how='left')
    num=lambda c: pd.to_numeric(E[c],errors='coerce')
    fga,fta,tor,orb=num('field_goals_attempted'),num('free_throws_attempted'),num('turnovers'),num('offensive_rebounds')
    E['pos']=num('sc_poss').where(num('sc_poss')>40,fga+.44*fta-orb+tor); E['ort']=100*num('team_score')/E.pos; E['tpp']=num('three_point_field_goals_made')/num('three_point_field_goals_attempted').clip(lower=1); E['tpa']=num('three_point_field_goals_attempted')/fga; E['ftr']=fta/fga; E['ftp']=num('free_throws_made')/fta.clip(lower=1); E['tov']=tor/E.pos; E['orb']=orb/fga; E['ptsf']=num('team_score')
    # jugadores
    c=['game_id','season','game_date_time','athlete_id','team_id','minutes','points','field_goals_attempted','field_goals_made','free_throws_attempted','free_throws_made','offensive_rebounds','defensive_rebounds','assists','steals','blocks','turnovers','fouls']+(['plus_minus'] if lg_=='nba' else [])
    J=pd.concat([pd.read_parquet(B+f'jugadores/{y}.parquet',columns=[k for k in c if k in pq.ParquetFile(B+f'jugadores/{y}.parquet').schema_arrow.names]) for y in Y]).drop_duplicates(['game_id','athlete_id']); num2=lambda k:pd.to_numeric(J[k],errors='coerce').fillna(0.)
    J['m']=num2('minutes'); J['gs']=num2('points')+.4*num2('field_goals_made')-.7*num2('field_goals_attempted')-.4*(num2('free_throws_attempted')-num2('free_throws_made'))+.7*num2('offensive_rebounds')+.3*num2('defensive_rebounds')+num2('steals')+.7*num2('assists')+.7*num2('blocks')-.4*num2('fouls')-num2('turnovers')
    J['pm']=pd.to_numeric(J.plus_minus,errors='coerce').fillna(0.) if lg_=='nba' else 0.
    J=J[J.m>0].sort_values(['game_date_time','game_id']); T=E[['game_id','season','team_id','game_date_time']].sort_values(['game_date_time','game_id']); T['i']=T.groupby(['season','team_id']).cumcount(); J=J.merge(T[['game_id','team_id','i']],on=['game_id','team_id'])
    rows=[]
    for (s,t),x in J.groupby(['season','team_id'],sort=False):
        n=T[(T.season==s)&(T.team_id==t)] if False else None
        piv=lambda k:x.pivot(index='i',columns='athlete_id',values=k)
        M=piv('m'); idx=range(0,int(M.index.max())+1); M=M.reindex(idx); GS=piv('gs').reindex(idx); PM=piv('pm').reindex(idx)
        pl=M.notna().values; ew=lambda D:D.fillna(0).where(D.notna()).ewm(halflife=6,ignore_na=True).mean().shift(1).ffill().values
        mm=ew(M); g=(GS.fillna(0).cumsum().shift(1)/(M.fillna(0).cumsum().shift(1)+100)).values; p=(PM.fillna(0).cumsum().shift(1)/(M.fillna(0).cumsum().shift(1)+400)).values
        ult=pd.DataFrame(np.where(pl,np.arange(len(M))[:,None],np.nan)).ffill().shift(1).values; act=(np.arange(len(M))[:,None]-ult<=25)&(mm>=12)
        au=act&~pl; f=lambda w,v:np.nansum(np.where(w,v,0),axis=1)
        mu=np.where(act,mm,np.nan); st=au&(np.arange(len(M))[:,None]-ult==1) # ausencia nueva
        rows.append(pd.DataFrame({'season':s,'team_id':t,'i':list(idx),'aus_m':f(au,mm)/48,'aus_gs':f(au,mm*g),'aus_pm':f(au,mm*p),'aus_nueva':f(st,mm*g),'aus_estrella':np.nanmax(np.where(au,np.nan_to_num(mm*g),0),axis=1)}))
    A=pd.concat(rows); T=T.merge(A,on=['season','team_id','i'],how='left'); E=E.merge(T.drop(columns=['game_date_time']),on=['game_id','season','team_id'],how='left')
    AU=['aus_m','aus_gs','aus_pm','aus_nueva','aus_estrella']; E[AU]=E[AU].fillna(0)
    V=['pos','ort','tpp','tpa','ftr','ftp','tov','orb','xefg','suerte','aro','ast','lim','tr']; E[V]=E[V].replace([np.inf,-np.inf],np.nan)
    O=E[['game_id','team_id']+V].rename(columns={'team_id':'opponent_team_id',**{v:'r_'+v for v in V}}); E=E.merge(O,on=['game_id','opponent_team_id'],how='left'); W=V+['r_'+v for v in V]
    for v in W: E[v]=E[v]-E.groupby('season')[v].transform('mean') if False else E[v]
    E=E.sort_values(['fecha','game_id']).reset_index(drop=True)
    X1=asof(E,['season','team_id'],W,4,('fecha','game_id')); X2=asof(E,['season','team_id'],W,20,('fecha','game_id')); X1.columns=['c_'+v for v in W]; X2.columns=['l_'+v for v in W]
    E=pd.concat([E,X1,X2],axis=1); E['desc']=E.groupby(['season','team_id']).fecha.diff().dt.days.clip(1,8); E['aus_hist']=E.groupby(['season','team_id']).aus_gs.transform(lambda s:s.shift(1).ewm(halflife=8,min_periods=1).mean()); E['aus_dif']=E.aus_gs-E.aus_hist.fillna(0)
    K=[c for c in E if c[:2] in('c_','l_')]+AU+['desc','aus_dif']; h=E[E.team_home_away=='home'].set_index('game_id'); a=E[E.team_home_away=='away'].set_index('game_id'); a=a.reindex(h.index)
    D=pd.DataFrame({'season':h.season,'fecha':h.fecha,'hs':h.ptsf,'as_':a.ptsf,'hn':h.team_name,'an':a.team_name,'i':h.i,'spt':h.season_type})
    fs={'d_'+k:h[k]-a[k] for k in K}; ft={'t_'+k:h[k]+a[k] for k in K}; D=pd.concat([D,pd.DataFrame(fs),pd.DataFrame(ft)],axis=1).reset_index()
    D=D.merge(SP.reset_index(),on='game_id',how='left'); D.to_pickle(TMP+f'{lg_}.pkl'); print(lg_,D.shape,D.d_l_ort.notna().mean(),D.game_spread_available.mean(),D.groupby('season').agg(n=('hs','size'),sp=('home_team_spread','std'),av=('game_spread_available','mean'),au=('t_aus_m','mean'),lim=('d_l_lim',lambda s:s.notna().mean()),x=('d_l_xefg',lambda s:s.notna().mean())))
