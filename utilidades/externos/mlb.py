# -*- coding: utf-8 -*-
# Medicion de los datos externos contra la linea de la casa (29-dic-2026). No la usa produccion. Ver LEEME.md
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from evaluador import *
D=pd.read_pickle(TMP+'mlb.pkl'); D['fecha']=pd.to_datetime(D.fecha)
z=pd.read_csv(EXT+'limpio/mlb_casas_2021_2025.csv.gz'); z=z[z.cierre_confiable==1]; print(z.groupby(['mercado','foto']).size().to_dict())
from importlib import import_module
sys.path.insert(0,REPO)
NB={'Arizona Diamondbacks':['AZ','ARI'],'Atlanta Braves':['ATL'],'Baltimore Orioles':['BAL'],'Boston Red Sox':['BOS'],'Chicago Cubs':['CHC'],'Chicago White Sox':['CWS','CHW'],'Cincinnati Reds':['CIN'],'Cleveland Guardians':['CLE'],'Cleveland Indians':['CLE'],'Colorado Rockies':['COL'],'Detroit Tigers':['DET'],'Houston Astros':['HOU'],'Kansas City Royals':['KC'],'Los Angeles Angels':['LAA'],'Los Angeles Dodgers':['LAD'],'Miami Marlins':['MIA'],'Milwaukee Brewers':['MIL'],'Minnesota Twins':['MIN'],'New York Mets':['NYM'],'New York Yankees':['NYY'],'Oakland Athletics':['OAK','ATH'],'Athletics':['ATH','OAK'],'Philadelphia Phillies':['PHI'],'Pittsburgh Pirates':['PIT'],'San Diego Padres':['SD'],'San Francisco Giants':['SF'],'Seattle Mariners':['SEA'],'St. Louis Cardinals':['STL'],'Tampa Bay Rays':['TB'],'Texas Rangers':['TEX'],'Toronto Blue Jays':['TOR'],'Washington Nationals':['WSH']}
cod=lambda s:s.map(lambda t:NB.get(t,[None])[0]); D['h']=D.ht.replace({'ARI':'AZ','ATH':'OAK','CHW':'CWS'}); D['a_']=D['at'].replace({'ARI':'AZ','ATH':'OAK','CHW':'CWS'})
z['h']=cod(z['local']).replace({'ATH':'OAK'}); z['a_']=cod(z.visita).replace({'ATH':'OAK'}); z['fecha']=pd.to_datetime(z.fecha).astype(D.fecha.dtype); z=z[z.h.notna()&z.a_.notna()]
print('ejemplo lados',z[z.mercado=='moneyline'].groupby('foto').apply(lambda d:((d.momio_a<d.momio_b)==(d.carreras_visita>d.carreras_local)).mean()).to_dict())
key=['fecha','h','a_','carreras_local','carreras_visita']; D['carreras_local']=D.hs; D['carreras_visita']=D.as_
FS=[c for c in D if c.startswith('d_')]; FT=[c for c in D if c.startswith('t_')]
gr=lambda F:{'abridor':[f for f in F if f[2:4] in('a_','c_') or f[2:] in('mues','vel','dvel','dab')],'relevo':[f for f in F if f[2:4]=='r_' or f[2:]=='carga'],'alineacion':[f for f in F if f[2:4]=='b_' or f[2:]=='l_hist']}
for foto in sorted(z.foto.unique()):
    m=z[(z.mercado=='moneyline')&(z.foto==foto)].groupby(key)[['momio_a','momio_b']].median().reset_index()
    # en moneyline a = visita o local: se decide por el resultado
    X=D.merge(m,on=key,how='inner'); X=X[X.hs!=X.as_]; la=((X.momio_a<X.momio_b)==(X.hs>X.as_)).mean(); 
    if la>.5: X['a'],X['b']=X.momio_a,X.momio_b
    else: X['a'],X['b']=X.momio_b,X.momio_a
    v=1/X.a+1/X.b; X['q']=((1/X.a)/v).where(v.between(1.0,1.1)); X['y']=(X.hs>X.as_)*1.; print(foto,'local=a' if la>.5 else 'local=b',round(la,3)); evaluar('MLB ganador '+foto,X[['season','fecha','q','a','b','y']+FS],FS,min_temp=1,grupos=gr(FS))
    t=z[(z.mercado!='moneyline')&z.linea.notna()&(z.foto==foto)&z.mercado.str.contains('tot|over',case=False)]
    if not len(t): print('sin totales',z.mercado.unique()); continue
    ln=t.groupby(key).linea.agg(lambda s:s.mode().iloc[0]).rename('ln').reset_index(); t=t.merge(ln,on=key); t=t[t.linea==t.ln].groupby(key+['ln'])[['momio_a','momio_b']].median().reset_index(); X=D.merge(t,on=key); X['a'],X['b']=X.momio_a,X.momio_b; T=X.hs+X.as_; v=1/X.a+1/X.b; X['q']=((1/X.a)/v).where(v.between(1.0,1.1)); X['y']=np.where(T==X.ln,np.nan,(T>X.ln)*1.); X['t_ln']=X.ln; evaluar('MLB total '+foto,X[['season','fecha','q','a','b','y']+FT+['t_ln']],FT+['t_ln'],min_temp=1,grupos=gr(FT))
