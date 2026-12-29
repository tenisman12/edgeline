# -*- coding: utf-8 -*-
# Medicion de los datos externos contra la linea de la casa (29-dic-2026). No la usa produccion. Ver LEEME.md
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from evaluador import *
import pyarrow.parquet as pq
P=HF+'Jensen-holm__statcast-era-pitches/data/statcast_era_pitches.parquet'
if not os.path.exists(TMP+'pa.pkl'):
    c=['game_pk','game_date','game_year','game_type','home_team','away_team','batter','pitcher','stand','p_throws','description','events','inning','inning_topbot','at_bat_number','pitch_number','release_speed','pitch_type','estimated_woba_using_speedangle','woba_value','woba_denom','post_home_score','post_away_score','zone']
    f=pq.ParquetFile(P); R=[]
    for i in range(f.num_row_groups):
        d=f.read_row_group(i,columns=c).to_pandas(); d=d[d.game_type.isin(['R','F','D','L','W'])]
        if not len(d): continue
        d['whiff']=d.description.isin(['swinging_strike','swinging_strike_blocked','foul_tip'])*1; d['csw']=d.whiff|(d.description=='called_strike'); d['ff']=d.release_speed.where(d.pitch_type.isin(['FF','SI','FT','FC'])); d['chase']=((d.zone>10)&d.description.isin(['swinging_strike','swinging_strike_blocked','foul_tip','foul','hit_into_play']))*1
        d['xw']=d.estimated_woba_using_speedangle.where(d.events.notna()).fillna(d.woba_value); R.append(d.drop(columns=['description','zone','pitch_type','release_speed','estimated_woba_using_speedangle']))
    d=pd.concat(R); d=d.sort_values(['game_pk','at_bat_number','pitch_number'])
    a=d.groupby(['game_pk','at_bat_number'],sort=False).agg(fecha=('game_date','first'),season=('game_year','first'),gt=('game_type','first'),ht=('home_team','first'),at=('away_team','first'),bat=('batter','last'),pit=('pitcher','last'),st=('stand','last'),th=('p_throws','last'),top=('inning_topbot','first'),inn=('inning','first'),ev=('events','last'),xw=('xw','last'),wd=('woba_denom','last'),wv=('woba_value','last'),n=('whiff','size'),wh=('whiff','sum'),csw=('csw','sum'),ch=('chase','sum'),ff=('ff','mean'),hs=('post_home_score','last'),as_=('post_away_score','last')).reset_index(); a.to_pickle(TMP+'pa.pkl')
A=pd.read_pickle(TMP+'pa.pkl'); print(len(A),A.groupby('season').game_pk.nunique().to_dict())

A=A.sort_values(['fecha','game_pk','at_bat_number']).reset_index(drop=True); A['fecha']=pd.to_datetime(A.fecha); A['top']=A.top.eq('Top'); A['tm']=np.where(A.top,A['at'],A.ht); A['op']=np.where(A.top,A.ht,A['at'])
A['k']=A.ev.astype(str).str.startswith('strikeout')*1.; A['bb']=A.ev.isin(['walk','hit_by_pitch'])*1.; A['xw']=pd.to_numeric(A.xw,errors='coerce').fillna(0).where(pd.to_numeric(A.wd,errors='coerce').fillna(0)>0); A['uno']=1.; lgx=.315
A['wv']=pd.to_numeric(A.wv,errors='coerce')
# por lanzador y juego
G=A.groupby(['game_pk','fecha','season','pit','op'],sort=False).agg(bf=('uno','sum'),k=('k','sum'),bb=('bb','sum'),xs=('xw','sum'),xn=('xw','count'),ws=('wv','sum'),n=('n','sum'),wh=('wh','sum'),csw=('csw','sum'),ch=('ch','sum'),ff=('ff','mean'),i0=('at_bat_number','min')).reset_index().rename(columns={'op':'team'}); G['orden']=G.groupby(['game_pk','team']).i0.rank(); G['ab']=(G.orden==1)
G=G.sort_values(['fecha','game_pk']).reset_index(drop=True); C=['bf','k','bb','xs','xn','ws','n','wh','csw','ch']
def acum(G,key,cols,hl):
    dias=G.fecha.values.astype('datetime64[D]').astype(int); X=G[cols].values.astype(float); out=np.zeros_like(X); st={}
    for i,k in enumerate(G[key].values):
        e=st.get(k)
        if e is None: st[k]=[X[i].copy(),dias[i]]; continue
        f=.5**((dias[i]-e[1])/hl); out[i]=e[0]*f; e[0]=e[0]*f+X[i]; e[1]=dias[i]
    return pd.DataFrame(out,columns=cols,index=G.index)
S=G[G.ab].reset_index(drop=True); base={c:S[c].sum() for c in C}
def tasas(U,m,p):
    g=lambda a,b,r,k:(U[a]+r*k)/(U[b]+k)
    return pd.DataFrame({p+'xw':g('xs','xn',.315,m),p+'k':g('k','bf',.22,m*.5),p+'bb':g('bb','bf',.085,m),p+'wh':g('wh','n',.115,m*3),p+'csw':g('csw','n',.28,m*3),p+'ch':g('ch','n',.14,m*3),p+'su':(U['ws']-U['xs'])/(U['xn']+m)})
G2=G.copy(); U=acum(G2,'pit',C,250); Uc=acum(G2,'pit',C,30); T=pd.concat([G2[['game_pk','team','ab','pit','bf','fecha','season','ff']],tasas(U,150,'a_'),tasas(Uc,80,'c_')],axis=1); T['mues']=np.log1p(U.bf); g=T.groupby('pit'); T['vel']=g.ff.transform(lambda s:s.shift(1).ewm(halflife=10,ignore_na=True).mean()); T['dvel']=g.ff.transform(lambda s:s.shift(1)-s.shift(1).ewm(halflife=12,ignore_na=True).mean()); T['dab']=g.fecha.diff().dt.days.clip(1,30)
ab=T[T.ab].drop_duplicates(['game_pk','team']).set_index(['game_pk','team'])
# relevo por equipo
B=G[~G.ab].groupby(['game_pk','fecha','team'],sort=False)[C].sum().reset_index().sort_values(['fecha','game_pk']).reset_index(drop=True); R=pd.concat([B[['game_pk','team','fecha','n']],tasas(acum(B,'team',C,45),200,'r_')],axis=1)
R['carga']=0.; 
pi=B.pivot_table(index='fecha',columns='team',values='n',aggfunc='sum'); pi=pi.reindex(pd.date_range(pi.index.min(),pi.index.max())).fillna(0); ca=pi.shift(1).rolling(3).sum().stack(); R['carga']=pd.MultiIndex.from_arrays([R.fecha,R.team]).map(ca.to_dict()); R=R.drop_duplicates(['game_pk','team']).set_index(['game_pk','team'])
# bateadores: por mano del lanzador
H=A.groupby(['game_pk','fecha','bat','tm','th'],sort=False).agg(bf=('uno','sum'),k=('k','sum'),bb=('bb','sum'),xs=('xw','sum'),xn=('xw','count'),ws=('wv','sum')).reset_index().sort_values(['fecha','game_pk']).reset_index(drop=True); H['key']=H.bat.astype(str)+H.th.astype(str); cb=['bf','k','bb','xs','xn','ws']
# alineacion: primeros 9 bateadores distintos
q=A.drop_duplicates(['game_pk','tm','bat']); q=q[q.groupby(['game_pk','tm']).cumcount()<9][['game_pk','fecha','tm','bat','op']]; q['th']=pd.MultiIndex.from_arrays([q.game_pk,q.op]).map(A.drop_duplicates(['game_pk','op']).set_index(['game_pk','op']).th.to_dict())
E1=q.assign(bf=0,k=0,bb=0,xs=0,xn=0,ws=0,z=0); E1['key']=E1.bat.astype(str)+E1.th.astype(str)
def look(H,E,key,hl):
    Z=pd.concat([H.assign(z=1)[['fecha','game_pk','z',key]+cb],E[['fecha','game_pk','z',key]+cb].assign(id=np.arange(len(E)))]).sort_values(['fecha','game_pk','z']).reset_index(drop=True); O=acum(Z,key,cb,hl); m=Z.id.notna(); O=O[m]; O.index=Z.id[m].astype(int); return O.sort_index()
E1=E1.reset_index(drop=True); O=look(H,E1,'key',400); Ob=look(H,E1.assign(bat=E1.bat),'bat',400); Oc=look(H,E1,'bat',20)
fx=lambda a,b,r,m:(a+r*m)/(b+m)
E1['b_t']=fx(Ob['xs'],Ob.xn,.315,150).values; E1['b_xw']=((O['xs']+E1.b_t.values*200)/(O.xn+200)).values; E1['b_k']=fx(Ob.k,Ob.bf,.22,80).values; E1['b_c']=fx(Oc['xs'],Oc.xn,.315,60).values; E1['b_su']=((Ob.ws-Ob['xs'])/(Ob.xn+150)).values
LU=E1.groupby(['game_pk','tm'])[['b_xw','b_k','b_c','b_su']].mean()
# fuerza habitual de la alineacion: para medir la de hoy contra la normal
g=A.groupby('game_pk').agg(fecha=('fecha','first'),season=('season','first'),gt=('gt','first'),ht=('ht','first'),at=('at','first'),hs=('hs','max'),as_=('as_','max')).reset_index().sort_values(['fecha','game_pk']).reset_index(drop=True)
FA=['a_xw','a_k','a_bb','a_wh','a_csw','a_ch','a_su','c_xw','c_k','c_wh','c_su','mues','vel','dvel','dab']; FR=['r_xw','r_k','r_wh','r_su','carga']; FL=['b_xw','b_k','b_c','b_su']
def side(t): 
    ix=pd.MultiIndex.from_arrays([g.game_pk,g[t]]); return pd.concat([ab.reindex(ix)[FA].reset_index(drop=True),R.reindex(ix)[FR].reset_index(drop=True),LU.reindex(ix)[FL].reset_index(drop=True)],axis=1)
h,a=side('ht'),side('at'); h['l_hist']=h.b_xw-h.b_xw.groupby(g.ht).transform(lambda s:s.shift(1).rolling(15,min_periods=5).mean()); a['l_hist']=a.b_xw-a.b_xw.groupby(g['at']).transform(lambda s:s.shift(1).rolling(15,min_periods=5).mean())
Xs=(h-a).add_prefix('d_'); Xt=(h+a).add_prefix('t_'); g['tot']=g.hs+g.as_; g['parque']=g.groupby('ht').tot.transform(lambda s:s.shift(1).ewm(halflife=100,min_periods=20).mean())-g.tot.shift(1).ewm(halflife=1000).mean(); Xt['t_parque']=g.parque; Xt['t_nivel']=g.tot.shift(16).ewm(halflife=300).mean()
pd.concat([g,Xs,Xt],axis=1).to_pickle(TMP+'mlb.pkl'); print(g.shape,Xs.notna().mean().round(2).to_dict()); print('corr margen',Xs.corrwith(g.hs-g.as_).round(3).to_dict()); print('corr total',Xt.corrwith(g.tot).round(3).to_dict())
