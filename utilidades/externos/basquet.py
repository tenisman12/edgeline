# -*- coding: utf-8 -*-
# Medicion de los datos externos contra la linea de la casa (29-dic-2026). No la usa produccion. Ver LEEME.md
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from evaluador import *
l=sys.argv[1]; D=pd.read_pickle(TMP+f'{l}.pkl'); D['game_id']=D.game_id.astype(str); D=D.drop(columns=['season_type'],errors='ignore')
c=pd.read_csv(REPO+'trabajo/datos/datos/mercado/espn_cuotas.csv',low_memory=False); c=c[(c.liga==l)&~c.casa.str.lower().str.contains('live odds|teamrankings|accuscore|numberfire')]; c['game_id']=c.game_id.astype(str).str.split('.').str[0]
for a,b in(('ml_home','mh'),('ml_away','ma'),('over','ov'),('under','un')): c[b]=dec(c[a])
md=lambda s:s.dropna().mode().iloc[0] if s.notna().any() else np.nan
M=c.groupby('game_id').agg(mh=('mh','median'),ma=('ma','median'),sp=('spread_home',md),tot=('total',md)).reset_index()
x=c.merge(M[['game_id','tot']],on='game_id'); x=x[x.total==x.tot].groupby('game_id')[['ov','un']].median(); D=D.merge(M,on='game_id',how='left').merge(x.reset_index(),on='game_id',how='left')
if l=='nba':
    z=pd.read_csv(EXT+'limpio/nba_2011_2021.csv.gz'); z['fecha']=pd.to_datetime(z.date); al={'Trailblazers':'Trail Blazers'}; z['hn']=z.home_team.replace(al); z['an']=z.away_team.replace(al)
    z=z.drop_duplicates(['fecha','hn','an']); D['fecha']=pd.to_datetime(D.fecha); z['fecha']=z.fecha.astype(D.fecha.dtype); D=D.merge(z[['fecha','hn','an','home_close_ml','away_close_ml','home_close_spread','close_over_under','home_final']],on=['fecha','hn','an'],how='left')
    ok=(D.home_final==D.hs); print('cruce SBR',D[D.season.between(2012,2022)].home_final.notna().mean(),'marcador igual',ok[D.home_final.notna()].mean())
    for a,b in(('mh','home_close_ml'),('ma','away_close_ml'),('sp','home_close_spread'),('tot','close_over_under')): D[a]=D[a].fillna(D[b].where(ok))
else:
    g=D.home_team_spread.where(D.game_spread_available.fillna(False).astype(bool)); v=D[D.sp.notna()&g.notna()]; print('spread pbp vs espn',len(v),(g[v.index]-v.sp).abs().median(),(g[v.index]+v.sp).abs().median()); s=1 if (g[v.index]-v.sp).abs().median()<(g[v.index]+v.sp).abs().median() else -1
    m=D.hs-D.as_; print('corr pbp spread con margen',D.assign(g=g,m=m).groupby('season')[['g','m']].corr().iloc[0::2,1].round(2).to_dict()); D['sp']=D.sp.fillna(s*g)
v=(D.i>=6); D=D[v]
FS=[k for k in D if k.startswith('d_')]; FT=[k for k in D if k.startswith('t_')]
FS=[k for k in FS if D[k].notna().mean()>.4]; FT=[k for k in FT if D[k].notna().mean()>.4]
def gr(F): return {'ausencias':[f for f in F if 'aus' in f],'tiro_y_suerte':[f for f in F if f.split('_')[-1] in('xefg','suerte','aro','ast','tpp','ftp')],'ritmo_pos':[f for f in F if f.split('_')[-1] in('pos','ort','lim','tr','tov','orb','ftr','tpa')],'descanso':[F[0][:2]+'desc']}
b=['season','fecha']; mg=D.hs-D.as_; t=D.hs+D.as_
sel=sys.argv[2]
if sel=='sp':
    q=mg+D.sp; X=D[b+FS].assign(q=.5,a=1.909,b=1.909,y=np.where(D.sp.isna()|(q==0),np.nan,(q>0)*1.)); evaluar(l+' spread',X,FS,grupos=gr(FS))
if sel=='ml':
    q=(1/D.mh)/(1/D.mh+1/D.ma); vig=1/D.mh+1/D.ma; q=q.where(vig.between(.98,1.12)); X=D[b+FS].assign(q=q,a=D.mh,b=D.ma,y=(mg>0)*1.); evaluar(l+' ganador',X,FS,min_temp=3 if l=='nba' else 1,grupos=gr(FS))
if sel=='to':
    ov,un=D.ov.where(D.ov.between(1.6,2.4)&D.un.between(1.6,2.4)).fillna(1.909),D.un.where(D.ov.between(1.6,2.4)&D.un.between(1.6,2.4)).fillna(1.909); q=(1/ov)/(1/ov+1/un); X=D[b+FT].assign(q=q,a=ov,b=un,y=np.where(D.tot.isna()|(t==D.tot),np.nan,(t>D.tot)*1.)); evaluar(l+' total',X,FT,min_temp=3 if l=='nba' else 1,grupos=gr(FT))
