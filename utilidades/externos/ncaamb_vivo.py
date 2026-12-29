# -*- coding: utf-8 -*-
# Medicion de los datos externos contra la linea de la casa (29-dic-2026). No la usa produccion. Ver LEEME.md
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from evaluador import *
src=open(AQUI+'ncaamb_grupos.py').read().split("p,be=rep('todas'")[0]; exec(src)
na=[f for f in F if 'aus' not in f]; R['p2'],_=corre(na); R['p1'],_=corre(F)
s=pd.read_csv(REPO+'salida/odds_snapshots_2026.csv',encoding='utf-8-sig',low_memory=False); s=s[(s.liga=='ncaamb')&s.spread_home.notna()]; s['t']=pd.to_datetime(s.ts_utc,utc=True); s['f']=pd.to_datetime(s.fecha_utc,utc=True); s=s[s.t<s.f]; s['game_id']=s.game_id.astype(str)
u=s.sort_values('t').groupby('game_id').last(); X=R[R.season==2027].merge(u[['spread_home','spread_home_open','spread_home_odds','spread_away_odds','t','f']],left_on='game_id',right_index=True); X['ho']=dec(X.spread_home_odds); X['ao']=dec(X.spread_away_odds); print('juegos con linea previa',len(X),'de',(R.season==2027).sum(),'| dif con la linea usada',(X.spread_home-X.sp).abs().describe().round(2).to_dict())
print('horas antes',((X.f-X.t).dt.total_seconds()/3600).describe().round(1).to_dict())
for p in('p2','p1'):
    for cut in(.5,.52,.54,.55,.56):
        x=X[np.maximum(X[p],1-X[p])>=cut]; L=x[p]>.5; r=(x.mg+x.spread_home)*np.where(L,1,-1); o=np.where(L,x.ho,x.ao); o=np.where(np.isfinite(o),o,1.909); ok=r!=0; roi=np.where(r>0,o-1,np.where(r<0,-1,0)); clv=(x.spread_home_open-x.spread_home)*np.where(L,1,-1)
        print(p,cut,f'{(r>0).sum()}/{ok.sum()} {100*(r>0).sum()/max(1,ok.sum()):.1f} % ROI {100*roi.mean():+.1f} momio medio {o.mean():.3f} | la linea se movio a favor {clv.mean():+.2f} pts')
print('--- lineas de The Odds API (Pinnacle o consenso), oct-dic')
c=pd.read_csv(REPO+'salida/cuotas_sharp_2026.csv',encoding='utf-8-sig',low_memory=False); c=c[(c.sport=='basketball_ncaab')&(c.mercado=='spreads')].copy(); c['t']=pd.to_datetime(c.ts_utc,utc=True); c['f']=pd.to_datetime(c.commence_time,utc=True); c=c[c.t<c.f]
print(c.lado.unique(),c.fuente.value_counts().to_dict()); c=c[c.lado=='home'] if (c.lado=='home').any() else c
E_=pd.read_parquet(EXT+'ncaamb/equipos/2027.parquet',columns=['game_id','game_date','team_display_name','team_home_away']); E_['n']=E_.team_display_name.str.lower().str.replace(r'[^a-z ]','',regex=True).str.replace(r'\bstate\b','st',regex=True)
W=E_.pivot_table(index=['game_id','game_date'],columns='team_home_away',values='n',aggfunc='first').reset_index(); W['game_id']=W.game_id.astype(str); W['d']=pd.to_datetime(W.game_date)
nz=lambda s:s.str.lower().str.replace(r'[^a-z ]','',regex=True).str.replace(r'\bstate\b','st',regex=True); c['home_']=nz(c.home); c['away_']=nz(c.away); c['d']=pd.to_datetime((c.f-pd.Timedelta(hours=5)).dt.date).astype(W.d.dtype)
fi=c.sort_values('t').groupby('event_id').agg(l0=('linea','first'),l1=('linea','last'),t1=('t','last'),f=('f','first'),d=('d','first'),home=('home_','first'),away=('away_','first'),n=('t','size'))
J=fi.merge(W,on=['d','home','away']).drop_duplicates('game_id'); print('eventos',len(fi),'cruzados',len(J)); X=R[R.season==2027].merge(J[['game_id','l0','l1','t1','f','n']],on='game_id'); print('con prediccion',len(X),'horas antes',((X.f-X.t1).dt.total_seconds()/3600).median(),'dif con linea usada',(X.l1-X.sp).abs().mean().round(2))
for p in('p2','p1'):
  for ln in('l0','l1','sp'):
    for cut in(.52,.54,.56):
        x=X[np.maximum(X[p],1-X[p])>=cut]; L=x[p]>.5; r=(x.mg+x[ln])*np.where(L,1,-1); print(p,ln,cut,f'{(r>0).sum()}/{(r!=0).sum()} {100*(r>0).sum()/max(1,(r!=0).sum()):.1f} % | movio a favor {((x.l0-x.l1)*np.where(L,1,-1)).mean():+.2f}')
x=X[(np.maximum(X.p2,1-X.p2)>=.52)]; m=(x.l0-x.l1)*np.where(x.p2>.5,1,-1); print('CLV sin ausencias p>=52: media %.2f z %.2f, a favor %d en contra %d'%(m.mean(),z(m),(m>0).sum(),(m<0).sum()))
