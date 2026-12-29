"""Super Learner, variables del box score, simulacion por jugador y handicap (29-dic-2026). Solo medicion: no lo usa produccion.
Celdas en el orden en que se corrieron (# %%), incluidas las que se corrigieron despues; las primeras corridas de NHL llevan una fuga
(cuantos jugaron) corregida en la celda "NHL corregido". Las rutas son del equipo donde se midio. Requiere numpy, pandas, scipy,
scikit-learn, lightgbm, numba y statsmodels. Datos por jugador: publicaciones de sportsdataverse-data y nflverse-data en GitHub.
Resultados: trabajo/minar/2026-12-29_super_learner.md"""

# %%
import glob as _glob, os, pathlib
_plugins = os.environ.get("CS_PLUGINS") or (os.environ["CS_WORKDIR"].rpartition("/claude-science-work/")[0] if os.environ.get("CS_WORKDIR") else os.environ.get("HOME", "")) + "/.claude/plugins/synced/*"
_helper_files = [f for g in ("", "~g*") for f in _glob.glob(_plugins + "/claude-science" + g + "/skills/sci-core-lit-review/kernel.py") if os.path.isfile(f) and os.access(f, os.R_OK) and (_plugins == os.environ.get("CS_PLUGINS") or os.name == "posix" and all(not s.st_mode & (0o22 if s.st_gid else 2) and s.st_uid in (0, os.getuid()) for s in map(os.stat, [f, *list(pathlib.Path(f).parents)[:8]])))]
_helper = pathlib.Path(max(_helper_files, key=os.path.getctime) if len({f.rpartition("/claude-science")[0] for f in _helper_files}) == 1 else "/helpers-not-found")
LITREV_DIR = str(_helper.parent)
exec(_helper.read_text())
refs = """Walsh Joshi Machine learning for sports betting: Should model selection be based on accuracy or calibration? 2024
Hubáček Šourek Železný Exploiting sports-betting market using machine learning 2019 International Journal of Forecasting
Hubáček Šír Beating the market with a bad predictive model 2023 International Journal of Forecasting
Štrumbelj On determining probability forecasts from betting odds 2014 International Journal of Forecasting
Clarke Kovalchik Ingram Adjusting bookmaker's odds to allow for overround 2017
Wheatcroft A profitable model for predicting the over/under market in football 2020 International Journal of Forecasting
Angelini Candila De Angelis Weighted Elo rating for tennis match predictions 2022
Kovalchik Extension of the Elo rating system to margin of victory 2020
Wunderlich Memmert The betting odds rating system: Using soccer forecasts to forecast soccer 2018 PLOS ONE
Wunderlich Memmert Are betting returns a useful measure of accuracy in sports forecasting 2020
Paul Weinbach Weinbach The Impact of Atmospheric Conditions on the Baseball Totals Market 2014
Borghesi Weather biases in the NFL totals market 2008
Moskowitz Asset Pricing and Sports Betting 2021 Journal of Finance
Dmochowski A statistical theory of optimal decision-making in sports betting 2023
Brown Abraham Testing Market Efficiency in the Major League Baseball Over-Under Betting Market 2002
Bailey López de Prado The Deflated Sharpe Ratio 2014
Forrest Goddard Simmons Odds-setters as forecasters: the case of English football 2005
Levitt Why are gambling markets organised so differently from financial markets 2004
Snowberg Wolfers Explaining the favorite-longshot bias 2010
Uhrín Šourek Hubáček Železný Optimal sports betting strategies in practice: an experimental review 2021
Wilkens Sports prediction and betting models in the machine learning age: The case of tennis 2021
Winkelmann Ötting Deutscher Makarewicz Are betting markets inefficient? Evidence from simulations and real data 2024
Baker McHale Optimal betting under parameter uncertainty: improving the Kelly criterion 2013
Gandar Zuber Johnson Dare Re-examining the betting market on Major League Baseball games: is there a reverse favourite-longshot bias 2002""".split("\n")
import time
for r in refs:
    try:
        x = crossref_lookup(r); print(r[:60],'=>', x and (x['doi'],x['title'][:80],x['authors'],x['year']))
    except Exception as e: print(r[:60], 'ERR', str(e)[:150])

# %%
import subprocess,os,time
os.makedirs('/root/claude-science-work/user-b98d692c/.cache',exist_ok=True)
t=time.time()
r=subprocess.run(['python','utilidades/minar_bayes_lmp.py','--datos','/home/user/datos/datos','--salida','/root/claude-science-work/user-b98d692c/.cache/bayes.json'],cwd='/home/user/edgeline',capture_output=True,text=True)
print(time.time()-t, r.returncode, r.stdout[-9000:], r.stderr[-1500:])

# %%
import sys,os,csv,math,numpy as np,pandas as pd
R='/home/user/edgeline'; Dt='/home/user/datos/datos'
os.environ['EDGELINE_BASE']='/home/user/datos'; sys.path.insert(0,R)
def imp(a):
    a=pd.to_numeric(a,errors='coerce'); return np.where(a.abs()<100,np.nan,np.where(a>0,100/(a+100),-a/(-a+100)))
def dv(P):
    """P n x k implied. returns dict of devigged"""
    s=P.sum(1,keepdims=True); k=P.shape[1]; out={'prop':P/s}
    lo,hi=np.full(len(P),.5),np.full(len(P),3.)
    for _ in range(60):
        m=(lo+hi)/2; f=(P**m[:,None]).sum(1); lo=np.where(f>1,m,lo); hi=np.where(f>1,hi,m)
    out['power']=P**((lo+hi)/2)[:,None]
    lo,hi=np.full(len(P),-.2),np.full(len(P),.5)
    def sh(z): 
        z=z[:,None]; return (np.sqrt(np.maximum(z*z+4*(1-z)*P*P/s,0))-z)/(2*(1-z))
    for _ in range(60):
        m=(lo+hi)/2; f=sh(m).sum(1); lo=np.where(f>1,m,lo); hi=np.where(f>1,hi,m)
    out['shin']=sh((lo+hi)/2); out['shin']/=out['shin'].sum(1,keepdims=True)
    out['aditivo']=P-(s-1)/k
    return out
def par(d,g=None):
    d=np.asarray(d,float); d=d[np.isfinite(d)]; n=len(d); h=n//2
    return n, round(1000*d.mean(),2), round(d.mean()/d.std(ddof=1)*n**.5,2), (round(1000*d[:h].mean(),2),round(1000*d[h:].mean(),2))
# --- partidos
q=pd.read_csv(Dt+'/mercado/espn_cuotas.csv',encoding='utf-8-sig',low_memory=False)
print(q.liga.value_counts().to_dict()); print(q.casa.value_counts().head(15).to_dict()); print(q.estado.value_counts().head(8).to_dict())
q=q[~q.casa.fillna('').str.lower().str.contains('live odds|teamrankings|accuscore|numberfire')]
q['gid']=q.game_id.astype(str).str.split('.').str[0]
def res(dep):
    d=pd.read_csv(f'{Dt}/{dep}.csv',encoding='utf-8-sig',low_memory=False); return d
import glob
for f in ['nba','hockey','americano','futbol']:
    d=pd.read_csv(f'{Dt}/{f}.csv',encoding='utf-8-sig',low_memory=False,nrows=3); print(f,list(d.columns)[:14],d.iloc[0,:6].tolist())
for f in glob.glob(Dt+'/equipos/espn_*_juegos.csv')+[Dt+'/equipos/espn_nba_equipos.csv',Dt+'/equipos/espn_ncaamb_equipos.csv']:
    d=pd.read_csv(f,encoding='utf-8-sig',nrows=2,low_memory=False); print(os.path.basename(f),list(d.columns)[:16],d.iloc[0,:10].tolist())

# %%
import inspect
from nucleo import io, lineas_hist as LH
print(inspect.getsource(io.cargar_juegos)[:2500])
_orig_f=LH._filas; memo={}
def _fm(*p):
    if p not in memo: memo[p]=list(_orig_f(*p))
    return memo[p]
LH._filas=_fm
prop=LH.sin_vig
def two(f):
    def g(a,b):
        x,y=LH._imp(a),LH._imp(b)
        if x is None or y is None or not .98<=x+y<=1.2: return None
        return f(x,y)
    return g
def pw(x,y):
    lo,hi=.5,3.
    for _ in range(40):
        m=(lo+hi)/2
        if x**m+y**m>1: lo=m
        else: hi=m
    return x**lo
def orr(x,y): # razon de momios: logit(x)-c + logit(y)-c =0
    l=lambda p: math.log(p/(1-p)); return 1/(1+math.exp(-(l(x)-l(y))/2))
M={'prop':prop,'shin':two(lambda x,y:x-(x+y-1)/2),'power':two(pw),'razon':two(orr)}
Ls={}
for m,f in M.items():
    LH.sin_vig=f; LH._CACHE.clear()
    for lg in ('nba','ncaamb','nfl','ncaafb','nhl','mlb'): Ls[(m,lg)]=LH.cargar(lg)
LH.sin_vig=prop
print({k:len(v.por_id) for k,v in Ls.items() if k[0]=='prop'})

# %%
DEP={"nba":("nba","points"),"ncaamb":("nba","points"),"nfl":("americano","points"),"ncaafb":("americano","points"),"nhl":("hockey","goals"),"mlb":("beisbol","runs")}
lgt=lambda p: np.log(np.clip(p,1e-4,1-1e-4)/(1-np.clip(p,1e-4,1-1e-4))); sig=lambda z:1/(1+np.exp(-z))
ll=lambda p,y: -(y*np.log(np.clip(p,1e-6,1))+(1-y)*np.log(np.clip(1-p,1e-6,1)))
G={}
for lg,(dep,col) in DEP.items():
    rows=[]
    for r in io.cargar_juegos(dep,lg):
        if str(r.get('is_home')) not in('1','1.0'): continue
        a,b=LH._f(r.get(col)),LH._f(r.get(col+'_opp'))
        if a is None or b is None: continue
        f=r['game_date'][:10]; h,v=r['team'],r.get('opp') or r.get('opponent'); gp=str(r['gamePk'])
        x={'f':f,'h':h,'a':v,'gh':a,'ga':b,'gp':gp,'season':r.get('season')}
        for m in M:
            d=Ls[(m,lg)].get(gp,f,h,v) or {}
            x['q_'+m]=d.get('q_home'); x['o_'+m]=d.get('q_over'); x['tot']=d.get('total'); x['sp']=d.get('spread_home')
        rows.append(x)
    d=pd.DataFrame(rows).sort_values(['f','gp']).reset_index(drop=True); d=d.drop_duplicates(['f','h','a','gh','ga','gp']); G[lg]=d
from scipy.optimize import minimize_scalar
def fitb(l,y): return minimize_scalar(lambda b: ll(sig(b*l),y).mean(),bounds=(.5,1.6),method='bounded').x
def tabla(lg,kind):
    d=G[lg]; pre='q_' if kind=='G' else 'o_'
    k=d[pre+'prop'].notna(); d=d[k]
    y=(d.gh>d.ga).astype(float) if kind=='G' else ((d.gh+d.ga)>d.tot).astype(float)
    ok=(d.gh!=d.ga) if kind=='G' else ((d.gh+d.ga)!=d.tot); d,y=d[ok],y[ok].values
    base=ll(d[pre+'prop'].values.astype(float),y); o={}
    for m in ('shin','power','razon'): o[m]=par(base-ll(d[pre+m].values.astype(float),y))
    # pendiente walk-forward por ano
    yr=d.f.str[:4].astype(int).values+ (d.f.str[5:7].astype(int).values>=8); l=lgt(d[pre+'prop'].values.astype(float)); g=np.full(len(d),np.nan); B=[]
    for s in sorted(set(yr)):
        t=yr<s
        if t.sum()<800: continue
        b=fitb(l[t],y[t]); b=1+(b-1)*t.sum()/(t.sum()+2000); B.append(round(b,3)); g[yr==s]=base[yr==s]-ll(sig(b*l[yr==s]),y[yr==s])
    o['pendiente']=par(g) if np.isfinite(g).sum()>50 else None
    return o,B,fitb(l,y)
for lg in G:
    for k in 'GT':
        o,B,b=tabla(lg,k); print(lg,k,{a:b_ for a,b_ in o.items()},'beta',round(b,3),B)

# %%
F=pd.read_csv(Dt+'/mercado/futbol_cuotas.csv',encoding='utf-8-sig',low_memory=False)
gh=pd.to_numeric(F.fd_FTHG,errors='coerce').fillna(pd.to_numeric(F.fd_HG,errors='coerce')); ga=pd.to_numeric(F.fd_FTAG,errors='coerce').fillna(pd.to_numeric(F.fd_AG,errors='coerce'))
def tresv(cols):
    O=F[cols].apply(pd.to_numeric,errors='coerce').values; k=np.isfinite(O).all(1)&(O>1).all(1)&gh.notna().values&ga.notna().values
    P=1/O[k]; s=P.sum(1); k2=(s>1)&(s<1.25); P=P[k2]; idx=np.where(k)[0][k2]
    r=np.where(gh.values[idx]>ga.values[idx],0,np.where(gh.values[idx]==ga.values[idx],1,2)); D=dv(P); f=F.game_date.values[idx]; o=np.argsort(f,kind='stable')
    lo={m:-np.log(np.clip(v[np.arange(len(r)),r],1e-6,1))[o] for m,v in D.items()}
    return {m:par(lo['prop']-lo[m]) for m in ('shin','power','aditivo')}, idx[o], lo
for nm,c in (('promedio cierre',['fd_AvgCH','fd_AvgCD','fd_AvgCA']),('Pinnacle cierre',['fd_PSCH','fd_PSCD','fd_PSCA']),('Bet365 cierre',['fd_B365CH','fd_B365CD','fd_B365CA'])):
    a,idx,lo=tresv(c); print(nm,a)
    if nm=='promedio cierre':
        lgx=F.league.values[idx]
        for L in pd.unique(lgx): print('   ',L,par((lo['prop']-lo['shin'])[lgx==L]))
# LMP ganador
import glob
B=pd.concat([pd.read_csv(f,encoding='utf-8-sig') for f in sorted(glob.glob(R+'/mercado/betexplorer/lmp_*_principal.csv'))])
B=B.dropna(subset=['ml_local','ml_visita','carreras_local','carreras_visita']); B=B[B.carreras_local!=B.carreras_visita].sort_values('fecha')
P=1/B[['ml_local','ml_visita']].values; D=dv(P); y=(B.carreras_local>B.carreras_visita).values.astype(float)
print('LMP',{m:par(ll(D['prop'][:,0],y)-ll(D[m][:,0],y)) for m in ('shin','power')},'beta',fitb(lgt(D['prop'][:,0]),y))
for lg in ('ncaamb','ncaafb','nhl','nba'):
    d=G[lg]; d=d[d.q_prop.notna()]; y=(d.gh>d.ga).values; p=d.q_prop.values.astype(float); s=d.q_shin.values.astype(float); fav=np.where(p>=.5,p,1-p); fs=np.where(p>=.5,s,1-s); w=np.where(p>=.5,y,~y)
    print(lg,[(a,int(((fav>=a)&(fav<b)).sum()),round(100*fav[(fav>=a)&(fav<b)].mean(),1),round(100*fs[(fav>=a)&(fav<b)].mean(),1),round(100*w[(fav>=a)&(fav<b)].mean(),1)) for a,b in ((.5,.6),(.6,.7),(.7,.8),(.8,.9),(.9,.95),(.95,1.01)) if ((fav>=a)&(fav<b)).sum()>20])

# %%
def ratings(lg):
    """predice con (a) momios pasados, (b) margenes pasados, (c) resultados; ridge en linea tipo ELO sobre logit de casa"""
    d=G[lg].copy(); d=d[d.gh!=d.ga]; d['q']=d.q_shin.astype(float); d['T']=d.f.str[:4].astype(int)+(d.f.str[5:7].astype(int)>=8) if lg!='mlb' else d.f.str[:4].astype(int)
    f=d.f.values; hs,as_=d.h.values,d.a.values; q=d.q.values; T=d['T'].values; mg=(d.gh-d.ga).values; sdm=mg.std(); sp=pd.to_numeric(d.sp,errors='coerce').values
    def run(k,kind,rho,ha0=.2,kh=.002):
        r={}; ha=ha0; out=np.full(len(d),np.nan); n={}; pend=[]; cur=None; sea=None
        for i in range(len(d)):
            if f[i]!=cur:
                for (h,a,e) in pend: r[h]=r.get(h,0)+k*e; r[a]=r.get(a,0)-k*e; ha+=kh*e
                pend=[]; cur=f[i]
            if T[i]!=sea: sea=T[i]; r={x:v*rho for x,v in r.items()}
            h,a=hs[i],as_[i]; e=r.get(h,0)-r.get(a,0)+ha; out[i]=e
            n[h]=n.get(h,0)+1; n[a]=n.get(a,0)+1
            if kind=='odds': t=lgt(q[i]) if np.isfinite(q[i]) else None; err=None if t is None else t-e
            elif kind=='res': err=(mg[i]>0)-1/(1+math.exp(-e))
            else: err=np.clip(mg[i]/sdm*1.6,-4,4)-e
            if err is not None: pend.append((h,a,err))
        return out
    y=(mg>0).astype(float); S=sorted(set(T)); tr=T<=S[len(S)//2-1]; te=~tr&np.isfinite(q); tr&=np.isfinite(q)
    best={}
    for kind,ks in (('odds',(.1,.2,.3,.45)),('res',(.03,.06,.1,.16,.25)),('margen',(.02,.04,.07,.1))):
        c=[]
        for k in ks:
            for rho in (.6,.85): 
                o=run(k,kind,rho); b=fitb2(o[tr],y[tr]); c.append((ll(sig(b[0]+b[1]*o[tr]),y[tr]).mean(),k,rho,o,b))
        m=min(c,key=lambda x:x[0]); best[kind]=(m[1],m[2],m[3],m[4])
    out={}
    P={k:sig(v[3][0]+v[3][1]*v[2]) for k,v in best.items()}
    X=np.c_[np.ones(len(y)),best['odds'][2],best['margen'][2]]; w=lr(X[tr],y[tr]); P['odds+margen']=sig(X@w)
    P['casa']=q
    X=np.c_[np.ones(len(y)),lgt(q),best['odds'][2],best['margen'][2]]; w2=lr(X[tr],y[tr]); P['casa+todo']=sig(X@w2)
    print(lg,'n prueba',te.sum(),{k:(v[0],v[1]) for k,v in best.items()},{k:(round(100*((p[te]>.5)==(y[te]>.5)).mean(),1),round(ll(p[te],y[te]).mean(),4)) for k,p in P.items()},
      'odds+margen vs margen',par(ll(P['margen'][te],y[te])-ll(P['odds+margen'][te],y[te])),'casa+todo vs casa',par(ll(q[te],y[te])-ll(P['casa+todo'][te],y[te])))
    return d,P,te
def lr(X,y,l=1e-3):
    w=np.zeros(X.shape[1])
    for _ in range(30):
        p=sig(X@w); H=(X*(p*(1-p))[:,None]).T@X+l*np.eye(len(w)); w=w+np.linalg.solve(H,X.T@(y-p)-l*w)
    return w
def fitb2(o,y): return lr(np.c_[np.ones(len(o)),o],y)
RT={}
for lg in G: RT[lg]=ratings(lg)

# %%
import subprocess,os,time
C='/root/claude-science-work/user-b98d692c/.cache/'
ps=[]
for d in ('hockey','nba','beisbol'):
    e=dict(os.environ,EDGELINE_BASE='/home/user/datos',VOLCAR_LINEA=C+'linea_%s.json'%d)
    ps.append((d,subprocess.Popen(['python','/home/user/edgeline/utilidades/validar_mercados.py','--deporte',d],cwd='/home/user/datos',env=e,stdout=open(C+d+'.log','w'),stderr=subprocess.STDOUT)))
t=time.time()
for d,p in ps: print(d,p.wait(),round(time.time()-t)); print(open(C+d+'.log').read()[-600:])

# %%
import json,importlib,re
from collections import defaultdict
C='/root/claude-science-work/user-b98d692c/.cache/'
sys.path.insert(0,R)
from utilidades import minar_bayes_lmp as BL
g,Lz=BL.cargar(Dt); X=BL.rasgos(g,Lz); D0=BL.Datos(g,X); T=g.temp_.values
hip={int(k):np.array(v) for k,v in json.load(open(C+'bayes.json'))['hiper'].items()}
TS=sorted(hip); corte={S:int(np.argmax(T==S)) for S in TS}
def armar(D,grupos):
    O,l=np.full((len(g),5),np.nan),np.full(len(g),np.nan)
    for S in TS:
        fin=corte.get(S+1,len(g)); o,v,_,_=D.correr(grupos,hip[S],fin); O[corte[S]:fin]=o[corte[S]:]; l[corte[S]:fin]=v[corte[S]:]
    return O,l
def Qs(O):
    Q=np.full((len(g),81),np.nan); p=np.full(len(g),np.nan)
    for j in np.where(T>=2016)[0]: p[j],Q[j]=BL.dist(O[j],math.exp(hip[T[j]][7]))
    return p,Q
O,l0=armar(D0,BL.TODOS); pw_,Q=Qs(O)
q0=BL.cuotas(g); tot=(g.rh+g.ra).values
k=[(a,b,c) for a,b,c in zip(g.fecha,g.h,g.a)]; dob=g.dh.values
# mapa url->gp
qq=pd.concat([pd.read_csv(f,encoding='utf-8-sig').assign(t=int(re.search(r'lmp_(\d{4})',f)[1])) for f in sorted(glob.glob(R+'/mercado/betexplorer/lmp_*_principal.csv'))])
GG=defaultdict(list)
for r in g.itertuples(): GG[(r.h,r.a,r.rh,r.ra)].append((r.fecha,r.Index))
u2j={};us=set()
for r in qq.itertuples():
    f=str(r.fecha); m=re.match(r'(\d\d)\.(\d\d)\.$',f)
    if m: f=f"{r.t+(int(m[2])<7)}-{m[2]}-{m[1]}"
    if not re.match(r'\d{4}-',f): continue
    c=[(abs((pd.Timestamp(f)-x[0]).days-1),x[1]) for x in GG.get((BL.ap(r.local),BL.ap(r.visita),r.carreras_local,r.carreras_visita),[]) if -1<=(pd.Timestamp(f)-x[0]).days<=2 and x[1] not in us]
    if c: jj=min(c)[1]; us.add(jj); u2j[r.url]=jj
LG=pd.concat([pd.read_csv(f,encoding='utf-8-sig',low_memory=False) for f in sorted(glob.glob(R+'/mercado/betexplorer/lmp_????-????.csv'))])
print('juegos con cuota',len(u2j),'filas',len(LG)); LG['j']=LG.url.map(u2j); OU=LG[(LG.mercado=='ou')&LG.j.notna()].copy()
for c in ('linea','cuota_1','cuota_2'): OU[c]=pd.to_numeric(OU[c],errors='coerce')
OU=OU.dropna(subset=['linea','cuota_1','cuota_2']); s=1/OU.cuota_1+1/OU.cuota_2; print('margen',s.describe().round(3).to_dict()); OU=OU[(s>1.0)&(s<1.16)]; OU['j']=OU.j.astype(int)
print(OU.groupby('j').casa.nunique().describe().round(1).to_dict(), OU.groupby(OU.j.map(dict(enumerate(T)))).casa.agg(lambda x: x.value_counts().head(4).to_dict()).to_dict())

# %%
cc=np.arange(81)
def pover(Q,j,ln):
    u,v=Q[j][cc>ln].sum(),Q[j][cc<ln].sum(); return u/(u+v)
def principal(Q):
    ln=q0.lin.values.astype(float); po=np.array([pover(Q,j,ln[j]) if (np.isfinite(ln[j]) and np.isfinite(Q[j][0])) else np.nan for j in range(len(g))])
    y=np.where(tot==ln,np.nan,(tot>ln)*1.); y[~np.isfinite(ln)]=np.nan
    Rr,pm,qm,mz=BL.contra_mercado(g,po,q0.co.values.astype(float),q0.cu.values.astype(float),y); return Rr,po,pm,mz,y
def est(F):
    F=np.array(F,float)
    if len(F)<5: return {'n':len(F)}
    n=len(F); a=F[:,2].mean(); u=np.where(F[:,2]==1,F[:,1]-1,-1); return dict(n=n,acierto=round(100*a,1),promete=round(100*F[:,0].mean(),1),momio=round(F[:,1].mean(),3),roi=round(100*u.mean(),1),z=round(u.mean()/u.std(ddof=1)*n**.5,2))
Rr,po,pm,mz,yo=principal(Q); W=Rr['pesos_mezcla']; co,cu,lin=q0.co.values.astype(float),q0.cu.values.astype(float),q0.lin.values.astype(float)
def regla(mz,PM=.6,CM=1.75,j_ok=None):
    o={}
    for nm,a,b in (('2017-22',2017,2022),('2023-26',2023,2026),('todo',2017,2026)):
        F=[]
        for j in np.where(np.isfinite(mz)&np.isfinite(yo)&~dob&(T>=a)&(T<=b))[0]:
            over=mz[j]>=.5; p=mz[j] if over else 1-mz[j]; c=co[j] if over else cu[j]
            if p>=PM and c>=CM: F.append((p,c,yo[j]==over))
        o[nm]=est(F)
    return o
print('A base',regla(mz))
OUg={j:d for j,d in OU[(OU.linea%1).isin([0,.5])].groupby('j')}
def shop(modo,PM=.6,CM=1.75,casas=None,tope=1.10):
    o={}
    for nm,a,b in (('2017-22',2017,2022),('2023-26',2023,2026),('todo',2017,2026)):
        F=[]
        for j in np.where(np.isfinite(mz)&~dob&(T>=a)&(T<=b))[0]:
            if j not in OUg: continue
            d=OUg[j]; w=W[T[j]]; best=None
            if casas: d=d[d.casa.isin(casas)]
            for ln,e in d.groupby('linea'):
                if modo=='mejor_precio' and ln!=lin[j]: continue
                pmk=np.median((1/e.cuota_1)/(1/e.cuota_1+1/e.cuota_2)); 
                if not .2<pmk<.8: continue
                p=float(BL.sg(w[0]+w[1]*BL.lg(pmk)+w[2]*BL.lg(pover(Q,j,ln))))
                for over in (1,0):
                    ps=p if over else 1-p; cs=np.sort((e.cuota_1 if over else e.cuota_2).values)[::-1]; med=np.median(cs); cs=cs[cs<=med*tope]
                    c=cs[0] if modo!='segundo' else (cs[1] if len(cs)>1 else cs[0])
                    if ps>=PM and c>=CM and (best is None or ps*c>best[0]): best=(ps*c,ps,c,over,ln)
            if best is None or tot[j]==best[4]: continue
            F.append((best[1],best[2],(tot[j]>best[4])==bool(best[3])))
        o[nm]=est(F)
    return o
print('B misma linea, mejor precio',shop('mejor_precio')); print('C cualquier linea, mejor precio',shop('todas')); print('C2 cualquier linea, segundo mejor precio',shop('segundo')); 
for cs in (['BetInAsia'],['1xBet'],['bet365','Betway'],['Cloudbet']): print('C solo',cs,shop('todas',casas=cs))
print('EV: C con p>=.55',shop('todas',PM=.55)['2023-26'],'A',regla(mz,.55)['2023-26'])

# %%
def onl(d,k,rho,kh=.002,ha0=.2,odds=True):
    f,hs,as_,T_=d.f.values,d.h.values,d.a.values,d['T'].values; q=lgt(d.q_shin.astype(float).values); r={}; ha=ha0; out=np.full(len(d),np.nan); n0=np.zeros(len(d)); n={}; pend=[]; cur=sea=None
    for i in range(len(d)):
        if f[i]!=cur:
            for h,a,e in pend: r[h]=r.get(h,0)+k*e; r[a]=r.get(a,0)-k*e; ha+=kh*e; n[h]=n.get(h,0)+1; n[a]=n.get(a,0)+1
            pend=[]; cur=f[i]
        if T_[i]!=sea: sea=T_[i]; r={x:v*rho for x,v in r.items()}
        h,a=hs[i],as_[i]; out[i]=r.get(h,0)-r.get(a,0)+ha; n0[i]=min(n.get(h,0),n.get(a,0))
        if np.isfinite(q[i]): pend.append((h,a,q[i]-out[i]))
    return out,n0
VOL={}
def prod(lg,fn):
    if not os.path.exists(C+fn): return
    rows=json.load(open(C+fn)); rows=[r for r in rows if r[0]==lg and r[4]=='Ganador']; print(lg,rows[0] if rows else None,len(rows))
    p={str(r[1]):r for r in rows}
    d=G[lg]; d=d[d.gh!=d.ga].copy(); d['T']=d.f.str[:4].astype(int)+((d.f.str[5:7].astype(int)>=8) if lg!='mlb' else 0)
    q=d.q_shin.astype(float).values; y=(d.gh>d.ga).values.astype(float); pm_=np.array([p[x][5] if x in p else np.nan for x in d.gp])
    ok=np.isfinite(pm_)&np.isfinite(q)
    # k, rho por temporada con lo anterior (perdida contra resultado)
    grid=[(k,r) for k in (.1,.2,.3) for r in (.5,.7,.9)]; OO={g_:onl(d,*g_) for g_ in grid}; TT=d['T'].values; po=np.full(len(d),np.nan); pb=po.copy(); pc=po.copy(); el={}
    for s in sorted(set(TT)):
        tr=(TT<s)&np.isfinite(q)&(OO[grid[0]][1]>=5); te=(TT==s)&ok&(OO[grid[0]][1]>=5)
        if tr.sum()<700 or te.sum()==0: continue
        best=min(grid,key=lambda g_: ll(sig(OO[g_][0][tr]),y[tr]).mean()); el[int(s)]=best; o=OO[best][0]; b=fitb2(o[tr],y[tr]); po[te]=sig(b[0]+b[1]*o[te])
        t2=tr&ok
        if t2.sum()>500:
            w=lr(np.c_[np.ones(t2.sum()),lgt(pm_[t2]),o[t2]],y[t2]); pb[te]=sig(np.c_[np.ones(te.sum()),lgt(pm_[te]),o[te]]@w)
            w=lr(np.c_[np.ones(t2.sum()),lgt(q[t2]),o[t2]],y[t2]); pc[te]=sig(np.c_[np.ones(te.sum()),lgt(q[te]),o[te]]@w)
    a=np.isfinite(po); b=np.isfinite(pb); ac=lambda p_,k_: round(100*((p_[k_]>.5)==(y[k_]>.5)).mean(),1)
    print(lg,'n',a.sum(),el,'acierto prod/odds/casa',ac(pm_,a),ac(po,a),ac(q,a),'odds vs prod',par(ll(pm_[a],y[a])-ll(po[a],y[a])))
    if b.sum(): print('   mezcla prod+odds n',b.sum(),'acierto prod/mezcla/odds/casa',ac(pm_,b),ac(pb,b),ac(po,b),ac(q,b),'mezcla vs prod',par(ll(pm_[b],y[b])-ll(pb[b],y[b])),'mezcla vs odds',par(ll(po[b],y[b])-ll(pb[b],y[b])),'casa+odds vs casa',par(ll(q[b],y[b])-ll(pc[b],y[b])))
    VOL[lg]=(d,y,pm_,po,pb,q)
prod('nhl','linea_hockey.json'); prod('nba','linea_nba.json'); prod('ncaamb','linea_nba.json'); prod('mlb','linea_beisbol.json')

# %%
import os,sys,numpy as np,math
os.environ['EDGELINE_BASE']='/home/user/datos'; sys.path.insert(0,'/home/user/edgeline')
from nucleo import handicap_tenis as H, io
filas=H.leer(io.ruta('datos','tenis.csv')); feat={id(r):x for r,x in H.recorrer(filas,'2008')}
W={};WS={};n={};nS={}
def elo(d,j): return d.get(j,1500.)
F={}
i=0
while i<len(filas):
    j=i
    while j<len(filas) and (filas[j]['fecha'],filas[j]['ronda'])==(filas[i]['fecha'],filas[i]['ronda']): j+=1
    for r in filas[i:j]: F[id(r)]=((elo(W,r['w'])-elo(W,r['l']))/400,(elo(WS,(r['w'],r['sup']))-elo(WS,(r['l'],r['sup'])))/400)
    for r in filas[i:j]:
        if not r['sets']: continue
        gw=sum(a for a,b in r['sets']); gl=sum(b for a,b in r['sets']); f=gw/(gw+gl)
        for D,N,a,b in ((W,n,r['w'],r['l']),(WS,nS,(r['w'],r['sup']),(r['l'],r['sup']))):
            ea,eb=elo(D,a),elo(D,b); e=1-1/(1+10**((eb-ea)/400)); D[a]=ea+250/(N.get(a,0)+5)**.4*e*f; D[b]=eb-250/(N.get(b,0)+5)**.4*e*f; N[a]=N.get(a,0)+1; N[b]=N.get(b,0)+1
    i=j
sig=lambda z:1/(1+np.exp(-z))
def fit(X,l=3.):
    w=np.zeros(X.shape[1])
    for _ in range(25):
        p=sig(X@w); w+=np.linalg.solve((X.T*(p*(1-p)))@X+l*np.eye(len(w)),X.T@(1-p)-l*w)
    return w
for tour in ('ATP','WTA'):
    R=[r for r in filas if id(r) in feat and r['tour']==tour]; yr=np.array([int(r['fecha'][:4]) for r in R]); A=np.array([feat[id(r)][0] for r in R]); B=np.array([F[id(r)] for r in R]); sd=A.std(0); A=np.clip(A/sd,-4,4); Bz=B/B.std(0)
    V={'elo solo':A[:,:1],'welo solo':Bz[:,:1],'elo+welo sup':np.c_[A[:,:1],Bz[:,1:]],'vigente 9':A,'9 + welo':np.c_[A,Bz[:,:1]],'9 + welo + welo sup':np.c_[A,Bz]}
    P={}
    for k,X in V.items():
        p=np.full(len(R),np.nan)
        for y in range(2014,2027):
            tr=(yr<y)&(yr>=y-10); te=yr==y; p[te]=sig(X[te]@fit(X[tr])) # desde el ganador: sin intercepto, simetrico
        P[k]=p
    ok=np.isfinite(P['vigente 9']); 
    def z(d): h=len(d)//2; return round(1000*d.mean(),2),round(d.mean()/d.std()*len(d)**.5,2),(round(1000*d[:h].mean(),2),round(1000*d[h:].mean(),2))
    print(tour,ok.sum(),{k:(round(100*(p[ok]>.5).mean(),2),round(-np.log(p[ok]).mean(),4)) for k,p in P.items()})
    L=lambda k:-np.log(P[k][ok])
    print('  welo vs elo',z(L('elo solo')-L('welo solo')),'9+welo vs 9',z(L('vigente 9')-L('9 + welo')),'9+welo+sup vs 9',z(L('vigente 9')-L('9 + welo + welo sup')))
    k=ok&(yr>=2022); print('  2022+ 9+welo+sup vs 9',z(-np.log(P['vigente 9'][k])+np.log(P['9 + welo + welo sup'][k])), round(100*(P['vigente 9'][k]>.5).mean(),1), round(100*(P['9 + welo + welo sup'][k]>.5).mean(),1),k.sum())

# %%
for f in ('linea_hockey.json','linea_nba.json'):
    r=json.load(open(C+f)); print(type(r),len(r), r[0] if isinstance(r,list) else (list(r)[:3], str(r)[:400])); 
    if isinstance(r,list): print(pd.Series([str(x[0])+'|'+str(x[4]) for x in r]).value_counts().head(12).to_dict())
print(os.listdir(C))

# %%
src=inspect.getsource(prod) if False else None
def cargarp(fn,lg):
    D=json.load(open(C+fn)); print(list(D)); return {str(r[1]):r for r in D.get(lg,[]) if r[4]=='Ganador'}
def prod2(lg,fn):
    p=cargarp(fn,lg)
    if not p: return
    d=G[lg]; d=d[d.gh!=d.ga].copy(); d['T']=d.f.str[:4].astype(int)+((d.f.str[5:7].astype(int)>=8) if lg!='mlb' else 0)
    q=d.q_shin.astype(float).values; y=(d.gh>d.ga).values.astype(float); pm_=np.array([p[x][5] if x in p else np.nan for x in d.gp]); ok=np.isfinite(pm_)&np.isfinite(q)
    grid=[(k,r) for k in (.1,.2,.3) for r in (.5,.7,.9)]; OO={g_:onl(d,*g_) for g_ in grid}; TT=d['T'].values; po=np.full(len(d),np.nan); pb=po.copy(); pc=po.copy(); el={}
    n0=OO[grid[0]][1]
    for s in sorted(set(TT)):
        tr=(TT<s)&np.isfinite(q)&(n0>=5); te=(TT==s)&ok&(n0>=5)
        if tr.sum()<700 or te.sum()==0: continue
        best=min(grid,key=lambda g_: ll(sig(OO[g_][0][tr]),y[tr]).mean()); el[int(s)]=best; o=OO[best][0]; b=fitb2(o[tr],y[tr]); po[te]=sig(b[0]+b[1]*o[te]); t2=tr&ok
        if t2.sum()>500:
            for arr,base in ((pb,pm_),(pc,q)):
                w=lr(np.c_[np.ones(t2.sum()),lgt(base[t2]),o[t2]],y[t2]); arr[te]=sig(np.c_[np.ones(te.sum()),lgt(base[te]),o[te]]@w)
    a=np.isfinite(po); b=np.isfinite(pb); ac=lambda p_,k_: round(float(100*((p_[k_]>.5)==(y[k_]>.5)).mean()),1); fl=lambda t: tuple(float(x) if not isinstance(x,tuple) else tuple(map(float,x)) for x in t)
    print(lg,'n',a.sum(),el,'acierto prod/odds/casa',ac(pm_,a),ac(po,a),ac(q,a),'odds vs prod',fl(par(ll(pm_[a],y[a])-ll(po[a],y[a]))))
    if b.sum(): print('   n',b.sum(),'prod/mezcla/odds/casa',ac(pm_,b),ac(pb,b),ac(po,b),ac(q,b),'mezcla vs prod',fl(par(ll(pm_[b],y[b])-ll(pb[b],y[b]))),'mezcla vs odds',fl(par(ll(po[b],y[b])-ll(pb[b],y[b]))),'casa+odds vs casa',fl(par(ll(q[b],y[b])-ll(pc[b],y[b]))))
    VOL[lg]=(d,y,pm_,po,pb,q)
prod2('nhl','linea_hockey.json'); prod2('nba','linea_nba.json'); prod2('ncaamb','linea_nba.json')
# comision por ano
for lg in ('ncaamb','ncaafb'):
    d=G[lg]; d=d[d.q_prop.notna()]; y=(d.gh>d.ga).values.astype(float); L=ll(d.q_prop.values.astype(float),y)-ll(d.q_shin.values.astype(float),y); s=d.f.str[:4].astype(int)+(d.f.str[5:7].astype(int)>=8)
    print(lg,{int(k):(int((s==k).sum()),round(1000*float(L[(s==k).values].mean()),2)) for k in sorted(set(s))})

# %%
E=pd.read_csv(Dt+'/equipos/espn_predictor.csv',encoding='utf-8-sig',low_memory=False); print(E.liga.value_counts().to_dict(), list(E.columns))
fl=lambda t: tuple(float(x) if not isinstance(x,tuple) else tuple(map(float,x)) for x in t)
def wf(d,y,q,cols,lg,minT=600,extra=None):
    """walk-forward por temporada con rating de momios; cols: dict nombre-> prob base"""
    grid=[(k,r) for k in (.1,.2,.3) for r in (.5,.7,.9)]; OO={g_:onl(d,*g_) for g_ in grid}; TT=d['T'].values; n0=OO[grid[0]][1]; res={k:np.full(len(d),np.nan) for k in ['odds']+['odds+'+c for c in cols]}
    for s in sorted(set(TT)):
        tr=(TT<s)&np.isfinite(q)&(n0>=5); te=(TT==s)&np.isfinite(q)&(n0>=5)
        for c in cols.values(): te&=np.isfinite(c)
        if tr.sum()<minT or te.sum()==0: continue
        best=min(grid,key=lambda g_: ll(sig(OO[g_][0][tr]),y[tr]).mean()); o=OO[best][0]; b=fitb2(o[tr],y[tr]); res['odds'][te]=sig(b[0]+b[1]*o[te])
        for c,v in cols.items():
            t2=tr&np.isfinite(v)
            if t2.sum()<400: continue
            w=lr(np.c_[np.ones(t2.sum()),lgt(v[t2]),o[t2]],y[t2]); res['odds+'+c][te]=sig(np.c_[np.ones(te.sum()),lgt(v[te]),o[te]]@w)
    a=np.isfinite(res['odds'])
    for c in cols: a&=np.isfinite(res['odds+'+c])
    P=dict(cols,**res,casa=q); print(lg,'n',a.sum(),{k:(round(float(100*((p[a]>.5)==(y[a]>.5)).mean()),1),round(float(ll(p[a],y[a]).mean()),4)) for k,p in P.items()})
    for c in cols: print('   odds vs',c,fl(par(ll(cols[c][a],y[a])-ll(res['odds'][a],y[a]))),'| odds+%s vs %s'%(c,c),fl(par(ll(cols[c][a],y[a])-ll(res['odds+'+c][a],y[a]))))
    return P,a
OUTP={}
for lg in ('nba','ncaamb','ncaafb','nfl'):
    x=E[E.liga==lg]; pv=1-pd.to_numeric(x.p_visita,errors='coerce')/100; mp=dict(zip(x.game_id.astype(str).str.split('.').str[0],pv)); m2={(str(f)[:10],LH._equipo(lg,h)):p for f,h,p in zip(x.game_date,x.local,pv)}
    d=G[lg]; d=d[d.gh!=d.ga].copy(); d['T']=d.f.str[:4].astype(int)+(d.f.str[5:7].astype(int)>=8)
    e=np.array([mp.get(gp.replace('espn_',''),m2.get((f,LH._equipo(lg,h)),np.nan)) for gp,f,h in zip(d.gp,d.f,d.h)],float); y=(d.gh>d.ga).values.astype(float); q=d.q_shin.astype(float).values
    if np.isfinite(e).sum()<500: print(lg,'sin ESPN',np.isfinite(e).sum()); continue
    OUTP[lg]=wf(d,y,q,{'espn':np.clip(e,.01,.99)},lg)
d=G['mlb']; d=d[d.gh!=d.ga].copy(); d['T']=d.f.str[:4].astype(int); print(d[d.q_shin.notna()].groupby('T').size().to_dict())
# LMP
b=pd.read_csv(C+'bayes.csv'); b['f']=b.fecha.str[:10]; P2=1/b[['ml_h','ml_a']].values; dl=pd.DataFrame({'f':b.f,'h':b.h,'a':b.a,'q_shin':P2[:,0]/P2.sum(1),'T':b.temp_}); k=(b.rh!=b.ra).values; dl=dl[k].reset_index(drop=True); y=(b.rh>b.ra)[k].values.astype(float)
wf(dl,y,dl.q_shin.values.astype(float),{'bayes':b.todo_p[k].values},'lmp')

# %%
import os,glob
print(os.listdir('/root/claude-science-work/user-b98d692c/.cache'))
print({k:(len(v),list(v.columns)[:40]) for k,v in G.items()} if 'G' in globals() else 'sin G')
import inspect
for f in ('onl','wf','fitb2','prod2'):
    if f in globals():
        try: print(inspect.getsource(globals()[f]))
        except Exception as e: print(f,e)

# %%
for f in ('par','ll','lgt','sig','lr','cargarp','shop','regla','fl'):
    if f in globals():
        try: print(inspect.getsource(globals()[f]))
        except Exception as e: print(f,e)
g=glob.glob(os.path.join(os.environ.get('CS_WORKDIR','.'),'**','log.md'),recursive=True); print(g)

# %%
import glob as _glob, os, pathlib
_plugins = os.environ.get("CS_PLUGINS") or (os.environ["CS_WORKDIR"].rpartition("/claude-science-work/")[0] if os.environ.get("CS_WORKDIR") else os.environ.get("HOME", "")) + "/.claude/plugins/synced/*"
_helper_files = [f for g in ("", "~g*") for f in _glob.glob(_plugins + "/claude-science" + g + "/skills/sci-core-lit-review/kernel.py") if os.path.isfile(f) and os.access(f, os.R_OK) and (_plugins == os.environ.get("CS_PLUGINS") or os.name == "posix" and all(not s.st_mode & (0o22 if s.st_gid else 2) and s.st_uid in (0, os.getuid()) for s in map(os.stat, [f, *list(pathlib.Path(f).parents)[:8]])))]
_helper = pathlib.Path(max(_helper_files, key=os.path.getctime) if len({f.rpartition("/claude-science")[0] for f in _helper_files}) == 1 else "/helpers-not-found")
LITREV_DIR = str(_helper.parent)
exec(_helper.read_text())
V=verify_dois(["10.1016/j.ijforecast.2014.02.008","10.1371/journal.pone.0198668","10.1371/journal.pone.0287601","10.2139/ssrn.4705918","10.1016/j.eswa.2024.124088","10.1016/j.ejor.2021.04.011","10.1016/j.ijforecast.2022.02.001","10.1177/155862351400900305","10.1287/mnsc.2022.00456","10.1177/15270025231204997","10.48550/arXiv.1710.02824","10.48550/arXiv.2604.17194","10.48550/arXiv.2612.08019","10.48550/arXiv.2306.01740","10.1111/jofi.13082"])
for k,v in V.items(): print(k,v.get('ok'),(v.get('title')or'')[:90],v.get('authors'),v.get('year'),v.get('retracted'),v.get('other_notices'),v.get('error'))
from math import sqrt
p=.60;q=1/1.845
print('equilibrio',q,'n para z 1.96 y 80%:',((1.96*sqrt(q*(1-q))+.84*sqrt(p*(1-p)))/(p-q))**2)

# %%
import os,re,json,unicodedata,urllib.request,time,numpy as np,pandas as pd
from zoneinfo import ZoneInfo
C='/root/claude-science-work/user-b98d692c/.cache/'
b=pd.read_csv(C+'bayes.csv'); J=json.load(open(C+'bayes.json')); print(len(b), str(J)[:300])
H=pd.read_csv('/home/user/edgeline/semillas/lmp_historial.csv',encoding='utf-8-sig',low_memory=False); H=H[(H.league=='LMP')&(H.is_home==1)].drop_duplicates('gamePk')
B2=pd.read_csv('/home/user/datos/datos/beisbol.csv',encoding='utf-8-sig',low_memory=False); B2=B2[(B2.league=='LMP')&(B2.is_home==1)].drop_duplicates('gamePk')
B2['gp']=B2.gamePk.astype(int)
def parque(s):
    s=unicodedata.normalize("NFKD",str(s)).encode("ascii","ignore").decode().lower()
    for k,v in (("tomateros","cul"),("angel flores","cul"),("sonora","hmo"),("valenzuela","hmo"),("yaquis","obr"),("oroz","obr"),("mariscal","maz"),("carranza","gsv"),("kuroda","gsv"),("almada","moc"),("echeverria","nav"),("nido","mxc"),("b-air","mxc"),("farmacias","mxc"),("panamericano","jal"),("charros","jal"),("monterrey","mty"),("bbva","mty"),("mobil","mty"),("chevron","moc"),("ley fong","cul"),("coloso","nay")):
        if k in s: return v
    return "otro"
B2['pk']=B2.estadio.map(parque); print(B2.pk.value_counts().to_dict(), B2[B2.pk=='otro'].estadio.value_counts().head().to_dict())
LOC={'cul':(24.80,-107.39,'America/Mazatlan'),'hmo':(29.07,-110.97,'America/Hermosillo'),'obr':(27.49,-109.94,'America/Hermosillo'),'maz':(23.23,-106.42,'America/Mazatlan'),'gsv':(25.57,-108.47,'America/Mazatlan'),'moc':(25.79,-108.99,'America/Mazatlan'),'nav':(27.08,-109.44,'America/Hermosillo'),'mxc':(32.62,-115.45,'America/Tijuana'),'jal':(20.70,-103.39,'America/Mexico_City'),'mty':(25.72,-100.31,'America/Monterrey'),'nay':(21.50,-104.89,'America/Mazatlan')}
CL={}
for k,(la,lo,tz) in LOC.items():
    fn=C+'clima_%s.json'%k
    if not os.path.exists(fn):
        u=f"https://archive-api.open-meteo.com/v1/archive?latitude={la}&longitude={lo}&start_date=2014-10-01&end_date=2026-12-22&hourly=temperature_2m,relative_humidity_2m,surface_pressure"
        for t in range(3):
            try: open(fn,'wb').write(urllib.request.urlopen(u,timeout=120).read()); break
            except Exception as e: print(k,type(e).__name__,getattr(e,'code','')); time.sleep(20)
    if os.path.exists(fn):
        h=json.load(open(fn))['hourly']; CL[k]=pd.DataFrame({'T':h['temperature_2m'],'RH':h['relative_humidity_2m'],'P':h['surface_pressure']},index=pd.to_datetime(h['time']))
print({k:len(v) for k,v in CL.items()})

# %%
def hr(s):
    m=re.match(r"(\d+):(\d+)\s*([AP])M",str(s)); return np.nan if not m else int(m[1])%12+(12 if m[3]=='P' else 0)+int(m[2])/60
print({k:len(v) for k,v in CL.items()})
m=b.merge(B2[['gp','pk','primer_pitcheo','estadio','clima']],on='gp',how='left'); m['hr']=m.primer_pitcheo.map(hr); m['hr']=m.hr.where(m.hr.between(10,23),19)
R=[]
for r in m.itertuples():
    x=[np.nan]*4
    if r.pk in CL:
        t=pd.Timestamp(r.fecha[:10])+pd.Timedelta(hours=float(r.hr)); u=t.tz_localize(ZoneInfo(LOC[r.pk][2]),ambiguous=True,nonexistent='shift_forward').tz_convert('UTC').tz_localize(None).round('h')
        d=CL[r.pk].loc[u:u+pd.Timedelta(hours=3)]
        if len(d):
            T_,rh,P=d['T'].mean(),d.RH.mean(),d.P.mean()*100; e=rh/100*611.2*np.exp(17.62*T_/(243.12+T_)); x=[T_,rh,P/100,(P-e)/(287.05*(T_+273.15))+e/(461.5*(T_+273.15))]
    R.append(x)
m[['Tc','RH','P','rho']]=R; m['tot']=m.rh+m.ra
f=m.clima.astype(str).str.extract(r'(\d+)')[0].astype(float); ok=f.notna()&m.Tc.notna(); print('cobertura',m.rho.notna().mean(),'corr T box vs archivo',np.corrcoef(f[ok],m.Tc[ok])[0,1],'n',ok.sum())
print(m.groupby('pk')[['Tc','RH','P','rho']].mean().round(3))
y=np.where(m.tot>m.lin,1.,np.where(m.tot<m.lin,0.,np.nan)); y[~np.isfinite(m.lin)]=np.nan
def sel(p,co=m.co,cu=m.cu,yr=(2017,2026)):
    p=np.asarray(p,float); o=p>=.5; ps=np.where(o,p,1-p); c=np.where(o,co,cu); k=np.isfinite(p)&np.isfinite(y)&(ps>=.6)&(c>=1.75)&(m.temp_>=yr[0])&(m.temp_<=yr[1]); w=(y==1)==o; return int(k.sum()),int(w[k].sum()),round(100*w[k].mean(),1),round(100*(np.where(w[k],c[k]-1,-1)).mean(),1)
for v in ('base','parque','elegido','todo'): print(v,sel(m[v+'_mo'] if v+'_mo' in m else m[v+'_mz']), sel(m[v+'_mz']))
print(m[['todo_mz','todo_mo','todo_po','todo_qo','todo_et','tot']].describe().round(3))

# %%

import sys,os,glob,re,json,numpy as np,pandas as pd,warnings; warnings.filterwarnings('ignore')
from collections import defaultdict,deque
sys.path.insert(0,'/home/user/eg2'); import utilidades.minar_bayes_lmp as BL
D='/home/user/datos/datos/'; C=os.environ['CS_WORKDIR']+'/.cache/'
g,L=BL.cargar(D); X=BL.rasgos(g,L)
B=pd.read_csv('/mnt/project-files/literatura-28dic/bayes_lmp_walkforward.csv'); print(B.shape,g.shape,(B.gp.values==g.gp.values).all() if len(B)==len(g) else 'dif'); print(B.columns.tolist())
b=pd.read_csv(D+'beisbol.csv',encoding='utf-8-sig',low_memory=False); b=b[b.league=='LMP'].copy(); b['gamePk']=b.gamePk.astype(int)
H=b[b.is_home==1].set_index('gamePk').reindex(g.gp); A=b[b.is_home==0].set_index('gamePk').reindex(g.gp)
print(b.notna().mean().loc[lambda s:s<.9].to_dict())
P=pd.concat([pd.read_csv(f,encoding='utf-8-sig').assign(t=int(re.search(r'lmp_(\d{4})',f)[1])) for f in sorted(glob.glob('/home/user/eg2/mercado/betexplorer/lmp_*_principal.csv'))]); print(P.columns.tolist())
O=pd.concat([pd.read_csv(f,encoding='utf-8-sig') for f in sorted(glob.glob('/home/user/eg2/mercado/betexplorer/lmp_????-????.csv'))])
Gd=defaultdict(list)
for r in g.itertuples(): Gd[(r.h,r.a,r.rh,r.ra)].append((r.fecha,r.gp))
mid={};us=set()
for r in P.itertuples():
    f=str(r.fecha); m=re.match(r'(\d\d)\.(\d\d)\.$',f)
    if m: f=f"{r.t+(int(m[2])<7)}-{m[2]}-{m[1]}"
    if not re.match(r'\d{4}-',f): continue
    c=[(abs((pd.Timestamp(f)-x[0]).days-1),x[1]) for x in Gd.get((BL.ap(r.local),BL.ap(r.visita),r.carreras_local,r.carreras_visita),[]) if -1<=(pd.Timestamp(f)-x[0]).days<=2 and x[1] not in us]
    if c: k=min(c)[1]; us.add(k); mid[r.match_id]=k
O['gp']=O.match_id.map(mid); O=O[O.gp.notna()].copy(); O['gp']=O.gp.astype(int)
print(len(mid),O.groupby('mercado').gp.nunique()); 
nn=O[(O.mercado=='ah')&O.linea.isna()]; print(len(nn),O[(O.mercado=='ah')].linea.value_counts().head(12))
x=O[O.mercado=='ah'].merge(g[['gp','rh','ra','temp_']],on='gp'); 
for ln in (-1.5,1.5,-2.5,2.5):
    y=x[x.linea==ln]; print(ln,len(y),'q1',round((1/y.cuota_1/(1/y.cuota_1+1/y.cuota_2)).mean(),3),'local cubre rh-ra+ln>0',round(((y.rh-y.ra+ln)>0).mean(),3))
print(g.temp_.value_counts().sort_index().to_dict())

# %%

lg=lambda p:np.log(np.clip(p,1e-4,1-1e-4)/(1-np.clip(p,1e-4,1-1e-4))); sg=lambda x:1/(1+np.exp(-x))
q0=B[['ml_h','ml_a','lin','co','cu']].astype(float)
# --- mercado: escalera de todas las casas
O['q1']=(1/O.cuota_1)/(1/O.cuota_1+1/O.cuota_2); O['mg']=1/O.cuota_1+1/O.cuota_2-1
ouh=O[(O.mercado=='ou')&((O.linea*2)%1==0)&O.q1.between(.03,.97)]; ahh=O[(O.mercado=='ah')&O.linea.notna()&O.q1.between(.03,.97)]; hah=O[O.mercado=='ha']
cons=lambda d: d.groupby(['gp','linea']).agg(q=('q1','median'),c1=('cuota_1','median'),c2=('cuota_2','median'),n=('q1','size'),sd=('q1','std'),m1=('cuota_1','max'),m2=('cuota_2','max')).reset_index()
OUc,AHc=cons(ouh),cons(ahh); M=pd.DataFrame(index=g.gp)
def esc(d):
    x,y=d.linea.values,lg(d.q.values)
    if len(x)<2: return pd.Series([np.nan]*2,index=['med','pend'])
    s,i=np.polyfit(x,y,1); return pd.Series([-i/s if s<-.02 else np.nan,s],index=['med','pend'])
e=OUc.groupby('gp').apply(esc); M['ou_med'],M['ou_pend']=e.med,e.pend; M['ou_nl']=OUc.groupby('gp').size(); M['ou_nc']=ouh.groupby('gp').casa.nunique(); M['ou_sd']=OUc.groupby('gp').sd.mean(); M['ou_mg']=ouh.groupby('gp').mg.median()
M['ml_sd']=hah.groupby('gp').q1.std(); M['ml_nc']=hah.groupby('gp').casa.nunique()
for ln in (-1.5,1.5):
    a=AHc[AHc.linea==ln].set_index('gp'); M['ah%+.1f'%ln]=a.q; M['ahc1%+.1f'%ln]=a.c1; M['ahc2%+.1f'%ln]=a.c2
M=M.reindex(g.gp).reset_index(drop=True)
# --- box as-of por equipo (EWMA encogida a la media de liga)
raw=lambda T,k: pd.to_numeric(T[k],errors='coerce').values
per={}
pa_h,pa_a=raw(H,'bat_plateAppearances'),raw(A,'bat_plateAppearances')
def rate(k,den='pa'):
    for s,T_,pa in (('h',H,pa_h),('a',A,pa_a)): per.setdefault(k,{})[s]=raw(T_,k)/(pa if den=='pa' else 1)
bk=['bat_'+k for k in 'airOuts groundOuts flyOuts popOuts lineOuts strikeOuts baseOnBalls homeRuns doubles triples hits totalBases stolenBases caughtStealing leftOnBase groundIntoDoublePlay sacBunts sacFlies hitByPitch'.split()]+['pit_'+k for k in 'airOuts groundOuts strikeOuts baseOnBalls homeRuns hits doubles wildPitches inheritedRunners inheritedRunnersScored pitchesThrown strikes stolenBases'.split()]
for k in bk: rate(k)
for k in ('fld_errors','fld_passedBall','runs','runs_opp'): rate(k,'1')
nm=list(per); n=len(g); V={s:np.c_[tuple(per[k][s] for k in nm)] for s in 'ha'}
tot=(g.rh+g.ra).values.astype(float); dif=(g.rh-g.ra).values.astype(float)
mkm=np.where(np.isfinite(M.ou_med),M.ou_med,q0.lin); pml=(1/q0.ml_h)/(1/q0.ml_h+1/q0.ml_a)
def asof(V,extra,hl=20,k0=8,rho=.4):
    K=V['h'].shape[1]; st={}; lgm=np.nanmean(np.r_[V['h'][:300],V['a'][:300]],0); out={s:np.full((n,K),np.nan) for s in 'ha'}; pend=[]; cur=sea=None; dl=.5**(1/hl)
    for j in range(n):
        if g.fecha[j]!=cur:
            for i in pend:
                for s,e in (('h',g.h[i]),('a',g.a[i])):
                    v=V[s][i]; ok=np.isfinite(v); w,m=st.get(e,(np.zeros(K),np.zeros(K))); w=w*np.where(ok,dl,1); m=m*np.where(ok,dl,1); w=w+ok; m=m+np.where(ok,v,0)-0; st[e]=(w,m); lgm=np.where(ok,lgm+(np.where(ok,v,0)-lgm)/400,lgm)
            pend=[]; cur=g.fecha[j]
        if g.temp_[j]!=sea: sea=g.temp_[j]; st={e:(w*rho,m*rho) for e,(w,m) in st.items()}
        for s,e in (('h',g.h[j]),('a',g.a[j])):
            w,m=st.get(e,(np.zeros(K),np.zeros(K))); out[s][j]=(m+k0*lgm)/(w+k0)-lgm
        if np.isfinite(tot[j]): pend.append(j)
    return out
S=asof(V,None)
F=pd.DataFrame({('S_'+k):S['h'][:,i]+S['a'][:,i] for i,k in enumerate(nm)}); FD=pd.DataFrame({('D_'+k):S['h'][:,i]-S['a'][:,i] for i,k in enumerate(nm)})
# residuos contra el mercado por equipo
rt=tot-mkm; rm=(dif>0)-pml.values
R=asof({'h':np.c_[rt,rm],'a':np.c_[rt,-rm]},None,hl=15,k0=10,rho=.3); F['S_res_total']=R['h'][:,0]+R['a'][:,0]; FD['D_res_ml']=R['h'][:,1]-R['a'][:,1]
# liga: residuo reciente, umpire, abridor
ump=H.umpire_home.astype(str).values; U={}; ul=np.zeros(n); un=np.zeros(n); lr_=np.zeros(n); dq=deque(maxlen=60); pend=[]; cur=None
pit={}; ab=np.full((n,2,8),np.nan); lr0=np.array([.2,.09,.025,.33,.27]); 
def pstats(p): return np.array([p.k,p.bb,p.hr,p.pit_groundOuts,p.pit_airOuts],float)
L2=pd.read_csv(D+'abridores/lmp_lanzadores.csv',encoding='utf-8-sig',low_memory=False,usecols=['game_id','is_home','player_id','abridor','bb','bf','k','hr','pit_groundOuts','pit_airOuts','pitches','outs','season']); L2=L2[L2.game_id.isin(g.gp)]; LG={k:list(d.itertuples()) for k,d in L2.groupby('game_id')}
for j in range(n):
    if g.fecha[j]!=cur:
        for i in pend:
            if np.isfinite(rt[i]): dq.append(rt[i]); u=U.setdefault(ump[i],[0,0]); u[0]+=1; u[1]+=rt[i]
            for p in LG.get(g.gp[i],[]):
                if not p.bf>0: continue
                q=pit.setdefault(p.player_id,[0.,np.zeros(5),0.,0.,0.,None,g.temp_[i]])
                if q[6]!=g.temp_[i]: w=.5**(g.temp_[i]-q[6]); q[0]*=w;q[1]*=w;q[2]*=w;q[3]*=w;q[4]*=w;q[6]=g.temp_[i]
                q[0]+=p.bf; q[1]+=np.nan_to_num(pstats(p))
                if p.abridor==1: q[2]+=1; q[3]+=p.outs; q[4]+=np.nan_to_num(p.pitches,nan=85)
                q[5]=g.fecha[i]
        pend=[]; cur=g.fecha[j]
    lr_[j]=sum(dq)/(len(dq)+30); u=U.get(ump[j],[0,0]); ul[j]=u[1]/(u[0]+25); un[j]=u[0]
    for p in LG.get(g.gp[j],[]):
        if p.abridor!=1: continue
        q=pit.get(p.player_id,[0.,np.zeros(5),0.,0.,0.,None,0]); r=(q[1]+120*lr0)/(q[0]+120)
        ab[j,p.is_home]=[r[0]-r[1],r[2],r[3]-r[4],np.log1p(q[0]),(q[3]+15*4)/(q[2]+4),(q[4]+82*4)/(q[2]+4),min((g.fecha[j]-q[5]).days,20) if q[5] is not None else 20,q[0]==0]
    pend.append(j)
F['liga_res'],F['ump_res'],F['ump_n']=lr_,ul,np.log1p(un)
for i,k in enumerate(['kbb','hr','gb','bf','outs','pitches','desc','nuevo']): F['S_ab_'+k]=ab[:,0,i]+ab[:,1,i]; FD['D_ab_'+k]=ab[:,1,i]-ab[:,0,i]
for i,k in enumerate(BL.RASGOS): F['S_x_'+k]=X[:,0,i]+X[:,1,i]; FD['D_x_'+k]=X[:,0,i]-X[:,1,i]
F['mes']=((g.fecha.dt.month-10)%12)+g.fecha.dt.day/31; F['finde']=(g.fecha.dt.dayofweek>=4)*1.; F['hum']=0.
for p in sorted(set(g.park)): F['pk_'+p]=(g.park==p)*1.
F=F.loc[:,F.nunique()>1]; FD=FD.loc[:,FD.nunique()>1]
print(F.shape,FD.shape,M.describe().loc[['count','mean']].T)
import pickle; pickle.dump((g,q0,M,F,FD,OUc,AHc,B),open(C+'sl_lmp.pkl','wb'))

# %%

import time
from scipy.optimize import nnls,minimize
from sklearn.linear_model import LogisticRegression,Ridge
from sklearn.ensemble import RandomForestClassifier,ExtraTreesClassifier
from sklearn.neighbors import KNeighborsClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.svm import SVC
from sklearn.preprocessing import StandardScaler,SplineTransformer
from sklearn.pipeline import make_pipeline
import lightgbm as lgb
T=g.temp_.values; dob=g.duplicated(['fecha','h','a'],keep=False).values
ll=lambda p,y:-(y*np.log(np.clip(p,1e-6,1-1e-6))+(1-y)*np.log(1-np.clip(p,1e-6,1-1e-6)))
def par(d): d=np.asarray(d,float); h=len(d)//2; return dict(n=len(d),mil=round(1000*d.mean(),2),z=round(d.mean()/d.std(ddof=1)*len(d)**.5,2),mit=[round(1000*d[:h].mean(),2),round(1000*d[h:].mean(),2)])
# bibliotecas: Xb = pocas columnas (mercado + bayes), Xf = todas
def biblioteca(nb):
    pre=lambda *a: make_pipeline(StandardScaler(),*a)
    P={}
    P['mercado']=('q',None); 
    P['logit_base']=('b',lambda: pre(LogisticRegression(C=.05,max_iter=500)))
    P['ridge_todo']=('f',lambda: pre(LogisticRegression(C=.0005,max_iter=500)))
    P['lasso_todo']=('f',lambda: pre(LogisticRegression(C=.02,penalty='l1',solver='liblinear')))
    P['spline_base']=('b',lambda: pre(SplineTransformer(n_knots=4,degree=2),LogisticRegression(C=.02,max_iter=500)))
    P['bosque']=('f',lambda: RandomForestClassifier(400,min_samples_leaf=25,max_features=.2,n_jobs=4,random_state=1))
    P['extra']=('f',lambda: ExtraTreesClassifier(400,min_samples_leaf=20,max_features=.3,n_jobs=4,random_state=1))
    P['vecinos']=('b',lambda: pre(KNeighborsClassifier(150)))
    P['svm']=('b',lambda: pre(SVC(C=.1,gamma=.03,probability=True,random_state=1)))
    P['red']=('b',lambda: pre(MLPClassifier((8,),alpha=30,max_iter=400,random_state=1)))
    P['boost']=('fo',None); P['boost_base']=('bo',None)
    return P
def ajusta(spec,fn,Xb,Xf,q,y,tr,te):
    if spec=='q': return q[te]
    X_=Xb if spec[0]=='b' else Xf
    if spec.endswith('o') and len(spec)==2:
        m=lgb.train(dict(objective='binary',learning_rate=.02,num_leaves=6,min_data_in_leaf=60,feature_fraction=.3,bagging_fraction=.7,bagging_freq=1,lambda_l2=20,verbose=-1,num_threads=4,seed=1),lgb.Dataset(X_[tr],y[tr],init_score=lg(q[tr])),80)
        return sg(lg(q[te])+m.predict(X_[te],raw_score=True))
    med=np.nanmedian(X_[tr],0); med=np.where(np.isfinite(med),med,0); Z=np.where(np.isfinite(X_),X_,med)
    return fn().fit(Z[tr],y[tr]).predict_proba(Z[te])[:,1]
def convexo(Pm,y):
    k=Pm.shape[1]; f=lambda w:(ll(Pm@w,y).mean(), (Pm.T@(-(y/np.clip(Pm@w,1e-6,1))+(1-y)/np.clip(1-Pm@w,1e-6,1)))/len(y))
    r=minimize(f,np.ones(k)/k,jac=True,bounds=[(0,1)]*k,constraints={'type':'eq','fun':lambda w:w.sum()-1,'jac':lambda w:np.ones(k)},method='SLSQP'); return r.x
def SL(Xb,Xf,q,y,ok,T,S0,S1,K=6,vent=None,lib=None):
    P=lib or biblioteca(0); nm=list(P); n=len(y); out=np.full((n,len(nm)+1),np.nan); W={}
    for s in range(S0,S1+1):
        tr=np.where(ok&(T<s)&((T>=s-vent) if vent else True))[0]; te=np.where(ok&(T==s))[0]
        if len(te)==0 or len(tr)<250: continue
        cv=np.zeros((len(tr),len(nm))); fold=np.minimum(np.arange(len(tr))*K//len(tr),K-1)
        for f in range(K):
            a,b_=tr[fold!=f],tr[fold==f]
            for i,k in enumerate(nm): cv[fold==f,i]=ajusta(*P[k],Xb,Xf,q,y,a,b_)
        w=convexo(cv,y[tr]); W[s]={nm[i]:round(w[i],2) for i in range(len(nm)) if w[i]>.02}
        for i,k in enumerate(nm): out[te,i]=ajusta(*P[k],Xb,Xf,q,y,tr,te)
        out[te,-1]=out[te][:,:-1]@w
    return nm+['SUPER'],out,W
def regla(p,c1,c2,y,mask,PM=.6,CM=1.75,per=((2017,2022),(2023,2026),(2017,2026))):
    r=[]
    for a,b_ in per:
        k=mask&(T>=a)&(T<=b_)&np.isfinite(p)&np.isfinite(y); s1=p>=.5; ps=np.where(s1,p,1-p); c=np.where(s1,c1,c2); m=k&(ps>=PM)&(c>=CM); w=(s1==(y==1))[m]; u=np.where(w,c[m]-1,-1)
        r.append(f"{w.sum()}/{m.sum()}={100*w.mean() if m.sum() else 0:.1f}% roi{100*u.mean() if m.sum() else 0:+.1f}")
    return ' | '.join(r)
co,cu,lin=(q0[c].values for c in ('co','cu','lin')); y=np.where(tot==lin,np.nan,(tot>lin)*1.); q=(1/co)/(1/co+1/cu)
mo=B.todo_mo.values; po=B.todo_po.values
ok=np.isfinite(y)&np.isfinite(q)&np.isfinite(po)&~dob
Mx=M[['ou_med','ou_pend','ou_nc','ou_sd','ou_mg','ml_sd','ml_nc']].copy(); Mx['med_lin']=M.ou_med-lin; Mx['fav']=np.abs(pml-.5); Mx['lin']=lin; Mx['lq']=lg(q)
for c in ('p','q','po','qo','et'): Mx['by_'+c]=B['todo_'+c].values
Mx['by_lpo']=lg(po); Mx['et_lin']=B.todo_et.values-lin
Xb=Mx[['lq','lin','med_lin','by_lpo','et_lin','ou_nc']].assign(res=F.S_res_total,liga=F.liga_res).values.astype(float)
Xf=pd.concat([Mx,F],axis=1).values.astype(float)
t0=time.time(); nmT,PT,WT=SL(Xb,Xf,q,np.nan_to_num(y),ok,T,2018,2026); print('seg',time.time()-t0); k0=np.isfinite(PT[:,-1])
print('n',k0.sum(),'mezcla actual',par(ll(q,y)[k0]-ll(mo,y)[k0]))
for i,k in enumerate(nmT): print(f"{k:12s}",par(ll(q,y)[k0]-ll(PT[:,i],y)[k0]),regla(PT[:,i],co,cu,y,k0,per=((2018,2022),(2023,2026))))
print('actual     ',regla(mo,co,cu,y,k0,per=((2018,2022),(2023,2026)))); print(WT)

# %%

_bib=biblioteca
def biblioteca(nb):
    P=_bib(nb); pre=lambda *a: make_pipeline(StandardScaler(),*a)
    P['lasso_todo']=('f',lambda: pre(LogisticRegression(C=.02,l1_ratio=1,solver='liblinear')))
    from sklearn.calibration import CalibratedClassifierCV
    from sklearn.kernel_approximation import Nystroem
    P['svm']=('b',lambda: pre(Nystroem(gamma=.03,n_components=60,random_state=1),LogisticRegression(C=.05,max_iter=500)))
    return P
# prueba corta
t0=time.time(); a=np.where(ok&(T<2018))[0]; b_=np.where(ok&(T==2018))[0]
for k,s in biblioteca(0).items(): t=time.time(); p=ajusta(*s,Xb,Xf,q,np.nan_to_num(y),a,b_); print(k,round(time.time()-t,2),round(p.std(),3),round(1000*(ll(q,y)[b_]-ll(p,y[b_])).mean(),2))

# %%

def informe(nm,Pm,W,q,c1,c2,y,ref=None,per=((2018,2022),(2023,2026)),verw=True):
    k0=np.isfinite(Pm[:,-1])&np.isfinite(y); print('n',k0.sum())
    if ref is not None: print(f"{'actual':12s}",par(ll(q,y)[k0]-ll(ref,y)[k0]),regla(ref,c1,c2,y,k0,per=per))
    for i,k in enumerate(nm): print(f"{k:12s}",par(ll(q,y)[k0]-ll(Pm[:,i],y)[k0]),regla(Pm[:,i],c1,c2,y,k0,per=per))
    if verw: print(W)
t0=time.time(); nmT,PT,WT=SL(Xb,Xf,q,np.nan_to_num(y),ok,T,2018,2026); print('seg',round(time.time()-t0))
informe(nmT,PT,WT,q,co,cu,y,mo)

# %%

from numba import njit
bt=pd.read_csv('/home/user/eg2/semillas/lmp_bateadores.csv',encoding='utf-8-sig',low_memory=False); bt=bt[bt.game_id.isin(g.gp)]
pt=pd.read_csv(D+'abridores/lmp_lanzadores.csv',encoding='utf-8-sig',low_memory=False,usecols=['game_id','is_home','player_id','abridor','bb','bf','k','hr','h','hbp','pit_doubles','pit_triples','outs','season']); pt=pt[pt.game_id.isin(g.gp)]
bt['s1']=bt.h-bt.d2-bt.d3-bt.hr; bt['x2']=bt.d2+bt.d3; bt['w']=bt.bb+bt.hbp.fillna(0)
pt['x2']=pt.pit_doubles.fillna(0)+pt.pit_triples.fillna(0); pt['s1']=pt.h-pt.x2-pt.hr; pt['w']=pt.bb+pt.hbp.fillna(0)
Kc=['k','w','s1','x2','hr']   # resto = out en juego
BG={k:d for k,d in bt.groupby('game_id')}; PG={k:d for k,d in pt.groupby('game_id')}
KB=np.array([80,120,400,400,250.]); KP=np.array([100,150,700,700,500.])  # encogimiento por estadistica (PA)
def simrates(half=.6):
    lgr=np.array([.19,.10,.165,.05,.02]); bs={}; ps={}; bp_={}; lin_=np.full((n,2,9,5),np.nan); spv=np.full((n,2,5),np.nan); bpv=spv.copy(); so=np.full((n,2),np.nan); lgo=np.zeros((n,5)); pend=[]; cur=None; reg=[]
    def get(dct,k,s): 
        q_=dct.get(k)
        if q_ is None: return np.zeros(7)
        return q_[1]*half**(s-q_[0])
    def put(dct,k,s,v): dct[k]=(s,get(dct,k,s)+v)
    for j in range(n):
        if g.fecha[j]!=cur:
            for i in pend:
                d=BG.get(g.gp[i]); s=g.temp_[i]
                if d is not None:
                    v=d[['pa']+Kc].fillna(0).values.astype(float)
                    for pid,x in zip(d.player_id.values,v): put(bs,pid,s,np.r_[x,0])
                    t=v.sum(0); 
                    if t[0]>0: lgr=lgr+(t[1:]/t[0]-lgr)*min(t[0]/15000,1)
                d=PG.get(g.gp[i])
                if d is not None:
                    v=d[['bf']+Kc+['outs']].fillna(0).values.astype(float)
                    for pid,x,ab_,ih in zip(d.player_id.values,v,d.abridor.values,d.is_home.values):
                        put(ps,pid,s,x)
                        if ab_==1: put(ps,('s',pid),s,np.r_[1,x[6],0,0,0,0,0])
                        else: put(bp_,g.h[i] if ih else g.a[i],s,x)
            pend=[]; cur=g.fecha[j]
        s=g.temp_[j]; lgo[j]=lgr
        d=BG.get(g.gp[j])
        if d is not None:
            for lado,loc in ((0,1),(1,0)):     # lado 0 = batea local
                e=d[(d.es_local==loc)&(d.titular==1)].sort_values('orden')
                if len(e)<9: continue
                for o,(pid,x) in enumerate(zip(e.player_id.values[:9],e[['pa']+Kc].fillna(0).values[:9].astype(float))):
                    z=get(bs,pid,s); r=(z[1:6]+KB*lgr)/(z[0]+KB); lin_[j,lado,o]=r
                    if s>=2016: reg.append((j,pid,*r,*x,z[0]))
        d=PG.get(g.gp[j])
        if d is not None:
            for pid,ih in zip(d.player_id.values[d.abridor.values==1],d.is_home.values[d.abridor.values==1]):
                z=get(ps,pid,s); lado=0 if ih==0 else 1   # abridor visitante enfrenta al local
                spv[j,lado]=(z[1:6]+KP*lgr)/(z[0]+KP); z=get(ps,('s',pid),s); so[j,lado]=(z[1]+5*14.)/(z[0]+5)
        for lado,e in ((0,g.a[j]),(1,g.h[j])):
            z=get(bp_,e,s); bpv[j,lado]=(z[1:6]+2*KP*lgr)/(z[0]+2*KP)
        pend.append(j)
    return lin_,spv,bpv,so,lgo,pd.DataFrame(reg,columns=['j','pid']+['r_'+k for k in Kc]+['pa']+Kc+['n0'])
LIN,SP,BP,SO,LGO,REG=simrates()
def mezcla(b_,p,l): # razon de momios (log5) por estadistica
    o=lambda x:x/(1-x); r=o(b_)*o(p)/o(l); return r/(1+r)
@njit(cache=False)
def partido(PS,PR,so,N,inn,seed):
    # PS/PR[lado,9,5]: probs contra abridor y relevo; devuelve carreras
    np.random.seed(seed); out=np.zeros((N,2))
    for t in range(N):
        run=[0,0]; ord_=[0,0]; outs_t=[0,0]; ks=[max(3,so[0]+np.random.normal(0,4)),max(3,so[1]+np.random.normal(0,4))]
        i=0
        while True:
            for vis in (1,0):
                if vis==0 and i>=inn-1 and run[0]>run[1]: break
                b1=b2=b3=0; o=0
                if i>=inn and False: b2=1
                while o<3:
                    P=PS if outs_t[vis]<ks[vis] else PR; pr=P[vis,ord_[vis]%9]; ord_[vis]+=1; u=np.random.random(); c=pr[0]
                    if u<c: o+=1; outs_t[vis]+=1; continue
                    c+=pr[1]
                    if u<c:
                        if b1 and b2 and b3: run[vis]+=1
                        elif b1 and b2: b3=1
                        elif b1: b2=1
                        b1=1
                    elif u<c+pr[2]:
                        run[vis]+=b3; b3=0
                        if b2:
                            if np.random.random()<.6: run[vis]+=1
                            else: b3=1
                            b2=0
                        if b1:
                            if b3==0 and np.random.random()<.28: b3=1
                            else: b2=1
                        b1=1
                    elif u<c+pr[2]+pr[3]:
                        run[vis]+=b3+b2; b3=0; b2=0
                        if b1:
                            if np.random.random()<.42: run[vis]+=1
                            else: b3=1
                            b1=0
                        b2=1
                    elif u<c+pr[2]+pr[3]+pr[4]:
                        run[vis]+=1+b1+b2+b3; b1=b2=b3=0
                    else:
                        o+=1; outs_t[vis]+=1; v=np.random.random()
                        if o<3:
                            if b1 and v<.22:
                                o+=1; outs_t[vis]+=1; b1=0
                                if o<3:
                                    if b3: run[vis]+=1; b3=0
                                    if b2: b3=1; b2=0
                            elif b3 and v<.62: run[vis]+=1; b3=0
                            elif b2 and b3==0 and v>.72: b3=1; b2=0
                    if vis==0 and i>=inn-1 and run[0]>run[1]: break
            i+=1
            if i>=inn and run[0]!=run[1]: break
            if i>25: break
        out[t,0]=run[0]; out[t,1]=run[1]
    return out
sim=np.full((n,6),np.nan); DS={}; t0=time.time()
for j in range(n):
    if T[j]<2016 or not(np.isfinite(LIN[j]).all() and np.isfinite(SP[j]).all()): continue
    PS=np.stack([mezcla(LIN[j,l],SP[j,l],LGO[j]) for l in (0,1)]); PR=np.stack([mezcla(LIN[j,l],BP[j,l],LGO[j]) for l in (0,1)])
    r=partido(PS,PR,SO[j],3000,9,j); t=r.sum(1); d=r[:,0]-r[:,1]
    pv=(t>lin[j]).mean()/max((t!=lin[j]).mean(),.01) if np.isfinite(lin[j]) else np.nan
    sim[j]=[r[:,0].mean(),r[:,1].mean(),pv,(d>0).mean(),(d>1.5).mean(),(d>-1.5).mean()]
print('sim seg',round(time.time()-t0),'n',np.isfinite(sim[:,0]).sum())
kk=np.isfinite(sim[:,0])&~dob&np.isfinite(tot); st=sim[:,0]+sim[:,1]; print('media sim',st[kk].mean(),'real',tot[kk].mean(),'corr total sim',np.corrcoef(st[kk],tot[kk])[0,1],'bayes',np.corrcoef(B.todo_et.values[kk],tot[kk])[0,1])
kk&=np.isfinite(lin); print('linea',np.corrcoef(lin[kk],tot[kk])[0,1],'sim en esos',np.corrcoef(st[kk],tot[kk])[0,1]); 
# que tan bien sale la estadistica individual
z=REG[REG.pa>=3]; print({k:round(np.corrcoef(z['r_'+k],z[k]/z.pa)[0,1],3) for k in Kc}, {k:(round(z['r_'+k].mean(),3),round((z[k].sum()/z.pa.sum()),3)) for k in Kc})
yw=(dif>0)*1.; kw=np.isfinite(sim[:,3])&np.isfinite(pml.values)&~dob&(dif!=0)
print('ganador ll: casa',ll(pml.values,yw)[kw].mean(),'sim',ll(sim[:,3],yw)[kw].mean(),'bayes',ll(B.todo_p.values,yw)[kw].mean(), 'acierto',[round(100*((p[kw]>.5)==yw[kw]).mean(),1) for p in (pml.values,sim[:,3],B.todo_p.values)])

# %%

os.environ['EDGELINE_BASE']='/home/user/datos'
import importlib, nucleo.io as nio; importlib.reload(nio); import nucleo.lineas_hist as LH; importlib.reload(LH)
print(nio.BASE)
ARCH={'nfl':'americano','ncaafb':'americano','nba':'nba','ncaamb':'nba','nhl':'hockey','mlb':'beisbol'}
def frame(lga):
    d=pd.read_csv(D+ARCH[lga]+'.csv',encoding='utf-8-sig',low_memory=False); d=d[d.league.str.lower()==lga].copy(); d['gamePk']=d.gamePk.astype(str).str.replace(r'\.0$','',regex=True)
    pt_=[c for c in ('points','goals','runs') if c in d][0]; h=d[d.is_home==1].drop_duplicates('gamePk').set_index('gamePk'); a=d[d.is_home==0].drop_duplicates('gamePk').set_index('gamePk'); ix=h.index.intersection(a.index); h=h.loc[ix].sort_values('game_date',kind='stable'); a=a.loc[h.index]
    h=h[pd.to_numeric(h[pt_],errors='coerce').notna()]; a=a.loc[h.index]
    if lga=='mlb': k=~((h.runs==0)&(a.runs==0)); h,a=h[k],a[k]
    Lx=LH.cargar(lga); R=[Lx.get(i,str(f)[:10],t,o) or {} for i,f,t,o in zip(h.index,h.game_date,h.team,h.opp)]
    G_=pd.DataFrame({'gp':h.index,'f':pd.to_datetime(h.game_date.str[:10]).values,'h':h.team.values,'a':a.team.values,'gh':pd.to_numeric(h[pt_]).values,'ga':pd.to_numeric(a[pt_]).values})
    for k in ('q_home','spread_home','q_cubre_home','total','q_over'): G_[k]=[r.get(k,np.nan) for r in R]
    G_=G_.astype({k:float for k in ('q_home','spread_home','q_cubre_home','total','q_over')})
    m=G_.f.dt.month; G_['T']=G_.f.dt.year if lga=='mlb' else G_.f.dt.year+(m>=8)*1
    cols=[c for c in d.columns if not c.endswith('_opp') and c not in ('gamePk','league','season','game_date','week','team','opp','is_home','tipo',pt_,'clima','viento','asistencia','primer_pitcheo','duracion','estadio','umpire_home','ended_in','starter_goalie','goals_reg','xg','pp_pct')]
    hv,av=h[cols].apply(pd.to_numeric,errors='coerce'),a[cols].apply(pd.to_numeric,errors='coerce'); cols=[c for c in cols if hv[c].notna().mean()>.6 and hv[c].nunique()>2]
    return G_.reset_index(drop=True),hv[cols].values.astype(float),av[cols].values.astype(float),cols
def asof2(f,TT,hh,aa,Vh,Va,valid,hl,k0=4,rho=.4):
    n=len(f); K=Vh.shape[1]; lgm=np.nanmean(np.r_[Vh[:500],Va[:500]],0); lgm=np.where(np.isfinite(lgm),lgm,0.); st={}; oh=np.full((n,K),np.nan); oa=oh.copy(); nj=np.zeros(n); dl=.5**(1/hl); pend=[]; cur=sea=None; z0=(np.zeros(K),np.zeros(K),0); c=np.zeros(K)
    for j in range(n):
        if f[j]!=cur:
            for i in pend:
                for v,e in ((Vh[i],hh[i]),(Va[i],aa[i])):
                    o=np.isfinite(v); v=np.where(o,v,0); w,m,k=st.get(e,z0); st[e]=(np.where(o,w*dl+1,w),np.where(o,m*dl+v,m),k+1); lgm=np.where(o,lgm+(v-lgm)/800,lgm)
            pend=[]; cur=f[j]
        if TT[j]!=sea: sea=TT[j]; st={e:(w*rho,m*rho,0) for e,(w,m,k) in st.items()}
        for out,e in ((oh,hh[j]),(oa,aa[j])): w,m,k=st.get(e,z0); out[j]=(m+k0*lgm)/(w+k0)
        nj[j]=min(st.get(hh[j],z0)[2],st.get(aa[j],z0)[2])
        if valid[j]: pend.append(j)
    return oh,oa,nj
def equipo_fx(lga,hl):
    G_,vh,va,cols=frame(lga); dl=(G_.gh-G_.ga).values; t=(G_.gh+G_.ga).values
    rs=dl+G_.spread_home.values if lga not in('nhl','mlb') else (dl>0)-G_.q_home.values; rt=t-G_.total.values
    ex_h=np.c_[G_.gh,G_.ga,rs,rt,-G_.spread_home if lga not in('nhl','mlb') else lg(G_.q_home),G_.total]; ex_a=np.c_[G_.ga,G_.gh,-rs,rt,G_.spread_home if lga not in('nhl','mlb') else -lg(G_.q_home),G_.total]
    A_=np.c_[vh,va,ex_h]; B_=np.c_[va,vh,ex_a]; nm=cols+['c_'+c for c in cols]+['pf','pc','resid_lado','resid_total','fuerza_linea','linea_total']
    oh,oa,nj=asof2(G_.f.values,G_['T'].values,G_.h.values,G_.a.values,A_,B_,np.isfinite(G_.gh.values),hl)
    Fd=pd.DataFrame(oh-oa,columns=['D_'+c for c in nm]); Fs=pd.DataFrame(oh+oa,columns=['S_'+c for c in nm])
    ul={}; dh=[];da=[]
    for f,h,a in zip(G_.f,G_.h,G_.a): dh.append(min((f-ul.get(h,f-pd.Timedelta(days=9))).days,9)); da.append(min((f-ul.get(a,f-pd.Timedelta(days=9))).days,9)); ul[h]=ul[a]=f
    Fd['desc']=np.array(dh)-np.array(da); Fs['desc']=np.array(dh)+np.array(da); Fd['nj']=Fs['nj']=nj; Fd['dia']=Fs['dia']=(G_.f.dt.dayofyear-240)%365
    return G_,Fd,Fs
LGF={}
for lga,hl in (('nfl',8),('nba',15),('nhl',20),('mlb',25),('ncaafb',6),('ncaamb',10)):
    t0=time.time(); LGF[lga]=equipo_fx(lga,hl); G_=LGF[lga][0]; print(lga,len(G_),LGF[lga][1].shape[1],'con linea',G_[['q_home','spread_home','total']].notna().sum().to_dict(),dict(G_[G_.q_home.notna()].groupby('T').size()),round(time.time()-t0))
pickle.dump(LGF,open(C+'sl_ligas.pkl','wb'))

# %%

np.savez(C+'sl_lmp_total.npz',PT=PT,sim=sim)
S5=((2018,2022),(2023,2026))
simL=pd.DataFrame({'s_t':st,'s_lin':st-lin,'s_po':lg(sim[:,2])})
# 1) totales: + jugador por jugador y + modelo actual como miembro
libA=biblioteca(0); libA['actual']=('m',None); libA['sim']=('s',None)
_aj=ajusta
def ajusta(spec,fn,Xb,Xf,q,y,tr,te):
    if spec=='m': return ACT[te]
    if spec=='s':  # simulacion recalibrada junto con la casa
        Z=np.nan_to_num(np.c_[np.ones(len(q)),lg(q),SIMC]); b_=BL.logit_fit(Z[tr],y[tr],[0,1]+[0]*SIMC.shape[1],[25,10]+[20]*SIMC.shape[1]); return sg(Z[te]@b_)
    return _aj(spec,fn,Xb,Xf,q,y,tr,te)
ACT=mo; SIMC=simL.s_po.values[:,None]
okT=ok&np.isfinite(simL.s_po.values)&np.isfinite(mo)
Xb2=np.c_[Xb,simL.s_po,simL.s_lin]; Xf2=np.c_[Xf,simL.values]
t0=time.time(); nmT2,PT2,WT2=SL(Xb2,Xf2,q,np.nan_to_num(y),okT,T,2018,2026,K=5,lib=libA); print('TOTALES con jugadores',round(time.time()-t0)); informe(nmT2,PT2,WT2,q,co,cu,y,mo)
np.savez(C+'sl_lmp_total2.npz',PT2=PT2)

# %%

yw=np.where(dif==0,np.nan,(dif>0)*1.); r5=(dif>1.5)*1.; r6=(dif>-1.5)*1.; qml=pml.values.astype(float)
def base_lado(qx,extra):
    Mw=Mx[['ou_med','ou_pend','ou_nc','ml_sd','ml_nc','lin']].copy(); Mw['lq']=lg(qx); Mw['lml']=lg(qml); Mw['a1']=lg(M['ah-1.5']); Mw['a2']=lg(M['ah+1.5']); Mw['by']=lg(B.todo_p.values); Mw['bymz']=lg(B.todo_mz.values); Mw['sw']=lg(sim[:,3]); Mw['s15']=lg(sim[:,4]); Mw['s16']=lg(sim[:,5]); Mw['sd']=sim[:,0]-sim[:,1]
    b_=Mw[['lq','lml','by','sd',extra,'lin']].assign(r=FD.D_res_ml).values.astype(float); return b_,np.c_[Mw.values.astype(float),FD.values.astype(float)]
for nmk,yy,qx,c1,c2,ex in (('GANADOR',yw,qml,q0.ml_h.values,q0.ml_a.values,'sw'),('HANDICAP local -1.5',r5,M['ah-1.5'].values,M['ahc1-1.5'].values,M['ahc2-1.5'].values,'s15'),('HANDICAP local +1.5',r6,M['ah+1.5'].values,M['ahc1+1.5'].values,M['ahc2+1.5'].values,'s16')):
    qx=qx.astype(float); xb,xf=base_lado(qx,ex); okk=np.isfinite(yy)&np.isfinite(qx)&np.isfinite(sim[:,3])&np.isfinite(B.todo_p.values)&~dob
    ACT=np.nan_to_num(B.todo_p.values,nan=.5) if ex=='sw' else None; SIMC=lg({'sw':sim[:,3],'s15':sim[:,4],'s16':sim[:,5]}[ex])[:,None]
    li=biblioteca(0); li['sim']=('s',None)
    if ex=='sw': li['bayes']=('m',None)
    a_,b_,w_=SL(xb,xf,qx,np.nan_to_num(yy),okk,T,2018,2026,K=5,lib=li); print('\n==',nmk,'real',np.nanmean(yy[okk]).round(3),'casa',np.nanmean(qx[okk]).round(3)); informe(a_,b_,w_,qx,c1.astype(float),c2.astype(float),yy,verw=False)
    np.savez(C+'sl_lmp_%s.npz'%ex,P=b_)

# %%

J='/root/jug/'
def tasas(df,cols,vol,hl,kv,rho=.7):
    """df ordenado por fecha: gid,f,T,pid,team + cols. Devuelve volumen esperado y tasa por unidad de volumen, solo con lo anterior."""
    f=df.f.values; TT=df['T'].values; pid=df.pid.values; V_=df[vol].fillna(0).values.astype(float); X_=df[cols].fillna(0).values.astype(float); n=len(df); K=len(cols); dl=.5**(1/hl)
    lgv=V_[:5000].sum(); lgx=X_[:5000].sum(0); st={}; ev=np.zeros(n); er=np.zeros((n,K)); pend=[]; cur=None
    for j in range(n):
        if f[j]!=cur:
            for i in pend:
                s=st.get(pid[i]); 
                if s is None: s=[0.,0.,0.,np.zeros(K),TT[i]]
                if s[4]!=TT[i]: s=[s[0]*rho*.5,s[1]*rho*.5,s[2]*rho,s[3]*rho,TT[i]]
                s=[s[0]*dl+1,s[1]*dl+V_[i],s[2]*.985+V_[i],s[3]*.985+X_[i],TT[i]]; st[pid[i]]=s
                w=V_[i]/2e5; lgv=lgv*(1-w)+V_[i]; lgx=lgx*(1-w)+X_[i]
            pend=[]; cur=f[j]
        s=st.get(pid[j]); l=lgx/lgv
        if s is None: ev[j]=np.nan; er[j]=l
        else: ev[j]=s[1]/s[0]; er[j]=(s[3]+kv*l)/(s[2]+kv)
        pend.append(j)
    return ev,er
def juntar(df,cols,ev,er,tot_v,novato):
    df=df.copy(); df['ev']=np.where(np.isfinite(ev),ev,novato); s=df.groupby(['gid','team']).ev.transform('sum'); 
    if tot_v: df['ev']=df.ev*tot_v/s
    for i,c in enumerate(cols): df['e_'+c]=df.ev*er[:,i]
    o=df.groupby(['gid','team'])[['e_'+c for c in cols]].sum(); o['n_act']=df.groupby(['gid','team']).size(); o['top']=df.groupby(['gid','team']).ev.max(); return o.reset_index()
JUG={}
# ---- NBA / NCAAMB
ren=dict(athlete_id='pid',team_display_name='team',field_goals_attempted='fga',free_throws_attempted='fta',three_point_field_goals_attempted='f3a',offensive_rebounds='orb',defensive_rebounds='drb',turnovers='tov',field_goals_made='fgm',steals='stl',blocks='blk',assists='ast',fouls='pf')
for lga,fs in (('nba',sorted(glob.glob(J+'nba_*.csv'))),('ncaamb',sorted(glob.glob(J+'mbb_*.parquet')))):
    try:
        d=pd.concat([pd.read_csv(f,low_memory=False) if f.endswith('csv') else pd.read_parquet(f) for f in fs]).rename(columns=ren); d['f']=pd.to_datetime(d.game_date.astype(str).str[:10]); d['T']=d.season.astype(int); d['gid']=d.game_id.astype(str)
        mi=pd.to_numeric(d.minutes,errors='coerce'); d['min']=mi; cd=d.get('reason',pd.Series('',index=d.index)).astype(str).str.contains('COACH',case=False)
        d=d[(d['min']>0)|cd].sort_values(['f','gid'],kind='stable'); d['min']=d['min'].fillna(0)
        if 'plus_minus' in d: d['pm']=pd.to_numeric(d.plus_minus.astype(str).str.replace('+','',regex=False),errors='coerce')
        cols=['points','fga','fta','f3a','fgm','orb','drb','ast','stl','blk','tov','pf']+(['pm'] if lga=='nba' else [])
        for c in cols: d[c]=pd.to_numeric(d[c],errors='coerce')
        ev,er=tasas(d,cols,'min',10,300); JUG[lga]=juntar(d,cols,ev,er,240 if lga=='nba' else 200,3.); JUG[lga]=JUG[lga].merge(d.groupby('gid').agg(f=('f','first')).reset_index(),on='gid')
        k=np.isfinite(ev)&(d['min'].values>0); print(lga,len(d),'corr puntos por jugador',np.corrcoef((ev*er[:,0])[k],d.points.values[k])[0,1],'minutos',np.corrcoef(ev[k],d['min'].values[k])[0,1])
    except Exception as e: print(lga,'ERR',repr(e)[:300])
# ---- NHL
d=pd.concat([pd.read_csv(f,low_memory=False) for f in sorted(glob.glob(J+'nhl_*.csv'))]); d['f']=pd.to_datetime(d.game_date.astype(str).str[:10]); d['T']=d.season.astype(str).str[:4].astype(int)+1; d['gid']=d.game_id.astype(str); d['pid']=d.player_id; d['team']=d.home_away
tm=d.toi.astype(str).str.split(':',expand=True); d['min']=pd.to_numeric(tm[0],errors='coerce')+pd.to_numeric(tm[1],errors='coerce')/60; d=d.sort_values(['f','gid'],kind='stable')
sk=d[(d.position!='G')&(d['min']>0)]; cols=['goals','assists','shots_on_goal','plus_minus','hits','blocked_shots','pim','power_play_goals','giveaways','takeaways']; ev,er=tasas(sk,cols,'min',10,400); JUG['nhl']=juntar(sk,cols,ev,er,300,10.)
k=np.isfinite(ev); print('nhl tiros por jugador corr',np.corrcoef((ev*er[:,2])[k],sk.shots_on_goal.values[k])[0,1],'goles',np.corrcoef((ev*er[:,0])[k],sk.goals.values[k])[0,1])
gk=d[(d.position=='G')&(d.starter.astype(str).str.lower().isin(['true','1','1.0']))].copy(); gk['sa']=pd.to_numeric(gk.shots_against,errors='coerce'); gk['gac']=pd.to_numeric(gk.goals_against,errors='coerce'); ev,er=tasas(gk,['gac'],'sa',10,900); gk['p_svgk']=1-er[:,0]; JUG['nhl']=JUG['nhl'].merge(gk.groupby(['gid','team']).p_svgk.first().reset_index(),on=['gid','team'],how='left'); print('porteros',len(gk))
# ---- NFL
d=pd.concat([pd.read_csv(f,low_memory=False) for f in sorted(glob.glob(J+'nfl_*.csv'))]); lf=LGF['nfl'][0]; ff=dict(zip(lf.gp,lf.f)); d['gid']=d.game_id.astype(str); d['f']=d.gid.map(ff); print('nfl con fecha',d.f.notna().mean()); d=d[d.f.notna()].sort_values(['f','gid'],kind='stable'); d['T']=d.season.astype(int)+1; d['pid']=d.player_id
d['u']=1.; ps=['passing_epa','rushing_epa','receiving_epa','passing_yards','rushing_yards','receiving_yards','attempts','carries','targets','passing_tds','rushing_tds','receiving_tds','def_sacks','def_interceptions','def_qb_hits','def_tackles_for_loss','def_pass_defended']; ps=[c for c in ps if c in d]
ev,er=tasas(d,ps,'u',8,3); JUG['nfl']=juntar(d,ps,np.where(np.isfinite(ev),1.,1.),er,None,1.)
k=(d.position=='QB').values&(d.attempts.values>15); print('nfl yardas QB corr',np.corrcoef(er[k,ps.index('passing_yards')],d.passing_yards.values[k])[0,1],'yardas receptor',np.corrcoef(er[(d.position=='WR').values,ps.index('receiving_yards')],d.receiving_yards.values[(d.position=='WR').values])[0,1])
for k,v in JUG.items(): print(k,v.shape,v.iloc[-1].astype(str).tolist()[:6])
for l in ('nba','ncaamb','nhl','nfl'): print(l,LGF[l][0].iloc[-1].tolist())
pickle.dump(JUG,open(C+'sl_jug.pkl','wb'))

# %%

import inspect
src=inspect.getsource(frame).replace('hv[c].notna().mean()>.6','hv[c].notna().mean()>.2'); exec(src)
for lga,hl in (('nfl',8),('nhl',20)): LGF[lga]=equipo_fx(lga,hl); print(lga,LGF[lga][1].shape)
# futbol: todas las ligas juntas
def futbol():
    d=pd.read_csv(D+'futbol.csv',encoding='utf-8-sig',low_memory=False); h=d[d.is_home==1].drop_duplicates('gamePk').set_index('gamePk').sort_values('game_date',kind='stable'); a=d[d.is_home==0].drop_duplicates('gamePk').set_index('gamePk'); ix=[i for i in h.index if i in a.index]; h,a=h.loc[ix],a.loc[ix]; k=h.goals.notna()&a.goals.notna(); h,a=h[k],a[k]
    o=pd.read_csv(D+'mercado/futbol_cuotas.csv',encoding='utf-8-sig',low_memory=False).drop_duplicates('gamePk').set_index('gamePk').reindex(h.index)
    G_=pd.DataFrame({'gp':h.index,'lg':h.league.values,'f':pd.to_datetime(h.game_date.str[:10]).values,'h':(h.league+h.team).values,'a':(h.league+h.opp).values,'gh':h.goals.values.astype(float),'ga':a.goals.values.astype(float)})
    for k,c in dict(cH='fd_AvgCH',cD='fd_AvgCD',cA='fd_AvgCA',cO='fd_AvgC_mas2.5',cU='fd_AvgC_menos2.5',ah='fd_AHCh',c1='fd_AvgCAHH',c2='fd_AvgCAHA').items(): G_[k]=pd.to_numeric(o[c],errors='coerce').values
    G_['q_home']=1/G_.cH/(1/G_.cH+1/G_.cD+1/G_.cA); G_['q_over']=1/G_.cO/(1/G_.cO+1/G_.cU); G_['q_cubre_home']=1/G_.c1/(1/G_.c1+1/G_.c2); G_['spread_home']=G_.ah; G_['total']=2.5; G_['T']=G_.f.dt.year+(G_.f.dt.month>=8)*1
    cols=[c for c in d.columns if not c.endswith('_opp') and c not in('gamePk','league','season','game_date','team','opp','is_home','goals')]; hv,av=h[cols].apply(pd.to_numeric,errors='coerce').values,a[cols].apply(pd.to_numeric,errors='coerce').values
    e=np.c_[G_.gh,G_.ga]; oh,oa,nj=asof2(G_.f.values,G_['T'].values,G_.h.values,G_.a.values,np.c_[hv,av,e],np.c_[av,hv,e[:,::-1]],np.ones(len(G_),bool),12); nm=cols+['c_'+c for c in cols]+['pf','pc']
    Fd=pd.DataFrame(oh-oa,columns=['D_'+c for c in nm]); Fs=pd.DataFrame(oh+oa,columns=['S_'+c for c in nm]); Fd['nj']=Fs['nj']=nj; return G_,Fd,Fs
LGF['futbol']=futbol(); print('futbol',LGF['futbol'][0][['q_home','q_over','q_cubre_home']].notna().sum().to_dict())
def con_jug(lga):
    G_,Fd,Fs=LGF[lga]
    if lga not in JUG: return G_,Fd,Fs,0
    J_=JUG[lga].copy(); num_=[c for c in J_ if c not in('gid','team','f')]
    if lga=='nba': # ESPN id -> fecha + nombre
        x=J_.set_index([J_.f.dt.strftime('%Y-%m-%d'),J_.team.map(lambda t: LH._equipo('nba',t))])[num_]; x=x[~x.index.duplicated()]; ky=lambda c:[(str(f)[:10],LH._equipo('nba',t)) for f,t in zip(G_.f,G_[c])]
    elif lga=='nhl': x=J_.set_index(['gid','team'])[num_]; ky=lambda c:[(i,{'h':'home','a':'away'}[c]) for i in G_.gp]
    elif lga=='nfl': x=J_.set_index(['gid','team'])[num_]; ky=lambda c:list(zip(G_.gp,G_[c]))
    else: x=J_.set_index(['gid','team'])[num_]; ky=lambda c:list(zip(G_.gp.str.replace('espn_',''),G_[c]))
    a=x.reindex(ky('h')).values; b_=x.reindex(ky('a')).values; m=np.isfinite(a[:,0]).mean()
    return G_,pd.concat([Fd,pd.DataFrame(a-b_,columns=['jD_'+c for c in num_])],axis=1),pd.concat([Fs,pd.DataFrame(a+b_,columns=['jS_'+c for c in num_])],axis=1),m
FX={}
for l in LGF: 
    r=con_jug(l); FX[l]=r; print(l,r[1].shape,'con jugadores',round(float(r[3]),3), '' if r[3] else ''); 
g_=FX['nfl'][0]; print(g_.h.unique()[:5],JUG['nfl'].team.unique()[:5],FX['ncaamb'][0].h.iloc[-3:].tolist(),JUG['ncaamb'].team.iloc[-3:].tolist())
pickle.dump(FX,open(C+'sl_fx.pkl','wb'))

# %%

def libliga():
    P=biblioteca(0); keep=['mercado','logit_base','ridge_todo','lasso_todo','spline_base','extra','svm','boost','boost_base']; P={k:P[k] for k in keep}
    pre=lambda *a: make_pipeline(StandardScaler(),*a)
    P['ridge_todo']=('f',lambda: pre(LogisticRegression(C=.0003,max_iter=300))); P['lasso_todo']=('f',lambda: pre(LogisticRegression(C=.006,l1_ratio=1,solver='liblinear')))
    P['extra']=('f',lambda: ExtraTreesClassifier(200,min_samples_leaf=40,max_features=.2,max_depth=9,n_jobs=4,random_state=1)); return P
def selec(p,c1,c2,y,PM,CM=1.75):
    s1=p>=.5; ps=np.where(s1,p,1-p); c=np.where(s1,c1,c2); k=np.isfinite(p)&np.isfinite(y)&(ps>=PM)&(c>=CM); w=(s1==(y==1))[k]; 
    return (int(w.sum()),int(k.sum()),round(100*w.mean(),1),round(100*np.where(w,c[k]-1,-1).mean(),1)) if k.sum() else (0,0,0,0)
def bloques(G_):
    o=np.zeros(len(G_),int); b=0
    for s in sorted(G_['T'].unique()):
        i=np.where(G_['T'].values==s)[0]; m=np.array_split(i,2)
        for x in m: o[x]=b; b+=1
    return o
RL={}
def corre(l,merc):
    G_,Fd,Fs,_=FX[l]; dl=(G_.gh-G_.ga).values; t=(G_.gh+G_.ga).values; V=1.045
    if merc=='ganador': y_=np.where(dl==0,0. if l=='futbol' else np.nan,(dl>0)*1.); q_=G_.q_home.values; Fz=Fd
    elif merc=='total': y_=np.where(t==G_.total.values,np.nan,(t>G_.total.values)*1.); q_=G_.q_over.values; Fz=Fs
    else:
        s=G_.spread_home.values; y_=np.where(dl+s==0,np.nan,(dl+s>0)*1.); q_=G_.q_cubre_home.values; Fz=Fd
        if l=='futbol': y_=np.where((s*2)%1!=0,np.nan,y_)
    if l=='futbol':
        c1,c2={'ganador':(G_.cH,1/(1/G_.cD+1/G_.cA)),'total':(G_.cO,G_.cU),'spread':(G_.c1,G_.c2)}[merc]; c1,c2=c1.values,c2.values
    else: c1,c2=1/(q_*V),1/((1-q_)*V)
    y_=np.where(np.isfinite(G_.gh.values)&np.isfinite(G_.total.values if merc=='total' else q_),y_,np.nan); bl=bloques(G_); okk=np.isfinite(y_)&np.isfinite(q_)&(Fz.nj.values>=(3 if l in('nfl','ncaafb') else 5))
    ctx=np.c_[lg(q_),lg(G_.q_home),G_.spread_home,G_.total]; ctx=np.where(np.isfinite(ctx),ctx,np.nan); ctx=ctx[:,np.isfinite(ctx).any(0)]
    cu_=[c for c in Fz if any(c.endswith(x) for x in ('_pf','_pc','resid_lado','resid_total','e_points','e_pm','e_goals','e_shots_on_goal','svgk','passing_epa','rushing_epa','receiving_epa','_goals'))]
    xb=np.c_[ctx,Fz[cu_].values.astype(float)]; xf=np.c_[ctx,Fz.values.astype(float)]; xb=np.where(np.isfinite(xb),xb,np.nan)
    t0=time.time(); b0=bl[okk].min(); a_,P_,w_=SL(xb,xf,q_,np.nan_to_num(y_),okk,bl,b0+1,bl.max(),K=4,lib=libliga()); k=np.isfinite(P_[:,-1]); RL[l,merc]=(P_,y_,q_,c1,c2,G_.f.values)
    print(f"\n== {l} {merc} n={k.sum()} cols={xf.shape[1]} {time.time()-t0:.0f}s"); 
    for i,nm_ in enumerate(a_): d=par(ll(q_,y_)[k]-ll(P_[:,i],y_)[k]); print(f"  {nm_:11s} z={float(d['z']):+.2f} mil={float(d['mil']):+.1f} acierto={100*((P_[k,i]>=.5)==(y_[k]==1)).mean():.1f} | p60 m1.75 {selec(P_[:,i],c1,c2,y_,.60)} | p57 {selec(P_[:,i],c1,c2,y_,.57)}",flush=True)
for l,ms in (('nfl',('ganador','spread','total')),('nba',('ganador','spread','total')),('nhl',('ganador','total'))):
    for m_ in ms: corre(l,m_)

# %%

for l,ms in (('futbol',('ganador','total','spread')),('ncaafb',('ganador','spread','total')),('mlb',('ganador','total')),('ncaamb',('ganador','spread','total'))):
    for m_ in ms: corre(l,m_)
pickle.dump(RL,open(C+'sl_rl.pkl','wb'))

# %%

import glob as _glob, os, pathlib
_plugins = os.environ.get("CS_PLUGINS") or (os.environ["CS_WORKDIR"].rpartition("/claude-science-work/")[0] if os.environ.get("CS_WORKDIR") else os.environ.get("HOME", "")) + "/.claude/plugins/synced/*"
_helper_files = [f for g in ("", "~g*") for f in _glob.glob(_plugins + "/claude-science" + g + "/skills/sci-core-lit-review/kernel.py") if os.path.isfile(f) and os.access(f, os.R_OK) and (_plugins == os.environ.get("CS_PLUGINS") or os.name == "posix" and all(not s.st_mode & (0o22 if s.st_gid else 2) and s.st_uid in (0, os.getuid()) for s in map(os.stat, [f, *list(pathlib.Path(f).parents)[:8]])))]
_helper = pathlib.Path(max(_helper_files, key=os.path.getctime) if len({f.rpartition("/claude-science")[0] for f in _helper_files}) == 1 else "/helpers-not-found")
LITREV_DIR = str(_helper.parent)
exec(_helper.read_text())
print(crossref_lookup("Bukiet Harold Palacios A Markov Chain Approach to Baseball Operations Research 1997"))
print(crossref_lookup("stacked ensemble NBA game outcome prediction Scientific Reports 2025"))
for k,v in verify_dois(['10.2202/1544-6115.1309','10.1016/j.mlwa.2024.100539','10.1287/opre.45.1.14']).items(): print(k,{a:v.get(a) for a in ('ok','title','authors','year','retracted','other_notices','error')})

# %%

SUP=PT[:,-1]; LAS=PT[:,nmT.index('lasso_todo')]
def lado(p): return p>=.5
def cnt(mask,s1,c1=co,c2=cu):
    o=[]
    for a,b_ in ((2018,2022),(2023,2026)):
        k=mask&(T>=a)&(T<=b_)&np.isfinite(y)&(np.where(s1,c1,c2)>=1.75); w=(s1==(y==1))[k]; c=np.where(s1,c1,c2)[k]; o.append(f"{w.sum()}/{k.sum()}={100*w.mean() if k.sum() else 0:.1f}% roi{100*np.where(w,c-1,-1).mean() if k.sum() else 0:+.1f}")
    return ' | '.join(o)
kk=np.isfinite(SUP)&np.isfinite(mo); s1=lado(mo); pa=np.where(s1,mo,1-mo); ps=np.where(s1,SUP,1-SUP); pl=np.where(s1,LAS,1-LAS); pm_=(pa+ps)/2
print('actual>=.60',cnt(kk&(pa>=.6),s1)); print(' + SL>=.55',cnt(kk&(pa>=.6)&(ps>=.55),s1)); print(' y SL<.55',cnt(kk&(pa>=.6)&(ps<.55),s1)); print(' + SL>=.60',cnt(kk&(pa>=.6)&(ps>=.6),s1)); print(' + lasso>=.55',cnt(kk&(pa>=.6)&(pl>=.55),s1)); print(' lasso<.55',cnt(kk&(pa>=.6)&(pl<.55),s1))
print('promedio>=.60',cnt(kk&(pm_>=.6),s1)); print('promedio>=.58',cnt(kk&(pm_>=.58),s1)); print('actual .55-.60 y SL>=.60',cnt(kk&(pa>=.55)&(pa<.6)&(ps>=.6),s1)); print('actual>=.65',cnt(kk&(pa>=.65),s1)); print('actual>=.62',cnt(kk&(pa>=.62),s1)); print('actual>=.58',cnt(kk&(pa>=.58),s1))
z=np.where(kk,ll(mo,y)-ll(np.where(kk,(mo+SUP)/2,.5),y),np.nan); print('promedio vs actual',par(z[kk&np.isfinite(y)]))
# TMLE por variable: efecto sobre P(over) - casa, descubrir <=2021, confirmar >=2022
from sklearn.linear_model import RidgeCV
def tmle(a,Wm,y_):
    n_=len(y_); fold=np.arange(n_)*5//n_; g1=np.zeros(n_); Q1=np.zeros(n_); Q0=np.zeros(n_)
    for f in range(5):
        tr,te=fold!=f,fold==f; m=make_pipeline(StandardScaler(),LogisticRegression(C=.005,max_iter=300)).fit(Wm[tr],a[tr]); g1[te]=np.clip(m.predict_proba(Wm[te])[:,1],.05,.95)
        sc=StandardScaler().fit(Wm[tr]); Zt,Ze=sc.transform(Wm[tr]),sc.transform(Wm[te]); m=LogisticRegression(C=.003,max_iter=300).fit(np.c_[Zt,3*a[tr]],y_[tr]); Q1[te]=m.predict_proba(np.c_[Ze,np.full(te.sum(),3)])[:,1]; Q0[te]=m.predict_proba(np.c_[Ze,np.zeros(te.sum())])[:,1]
    QA=np.where(a==1,Q1,Q0); Hh=a/g1-(1-a)/(1-g1); e=0.
    for _ in range(20): p=sg(lg(QA)+e*Hh); e+=(Hh*(y_-p)).sum()/((Hh**2)*p*(1-p)).sum()
    q1,q0_=sg(lg(Q1)+e/g1),sg(lg(Q0)-e/(1-g1)); psi=(q1-q0_).mean(); ic=Hh*(y_-np.where(a==1,q1,q0_))+q1-q0_-psi; return psi,psi/(ic.std()/n_**.5)
allF=pd.concat([Mx[['ou_med','ou_nc','ou_sd','med_lin','fav','by_lpo']],F],axis=1); allF=allF.loc[:,allF[ok].nunique()>20]; Zf=allF.fillna(allF.median()).values
res=[]
for c in range(Zf.shape[1]):
    r=[]
    for mm in (ok&(T<=2021),ok&(T>=2022)):
        i=np.where(mm)[0]; a=(Zf[i,c]>np.median(Zf[ok&(T<=2021),c])).astype(float); W_=np.c_[np.delete(Zf[i],c,1)]; r+=list(tmle(a,W_,y[i]))
    res.append((allF.columns[c],*r))
R_=pd.DataFrame(res,columns=['var','ef1','z1','ef2','z2']); R_['ok']=(np.sign(R_.z1)==np.sign(R_.z2))&(R_.z1.abs()>=2)&(R_.z2.abs()>=1.64); print(len(R_),'pasan',R_[R_.ok].round(3).to_string()); print(R_.reindex(R_.z1.abs().sort_values(ascending=False).index).head(12).round(3).to_string())

# %%

c=M['ahc1+1.5'].values.astype(float); k=(c>=1.75)&~dob&np.isfinite(dif)&(T>=2014); print('todos',k.sum(),'cubre',(dif[k]>-1.5).mean()); 
print('ML local sin comision en esos',np.round(np.nanquantile(qml[k],[.05,.25,.5,.75,.95]),3),'gana local',(dif[k]>0).mean(),'gana por 2+',(dif[k]>1.5).mean())
fr=pd.DataFrame(dict(gp=g.gp,T=T,q=qml,mlh=q0.ml_h,mla=q0.ml_a,c=c,c2=M['ahc2+1.5'],am=M['ahc1-1.5'],am2=M['ahc2-1.5'],d=dif))[k]; print(fr.groupby('T').agg(n=('d','size'),cub=('d',lambda x:(x>-1.5).mean()),ml=('q','mean'),c=('c','mean')).round(3))
print(fr.sample(12,random_state=1).round(2).to_string())
gg=fr.gp.values; x=ahh[(ahh.linea==1.5)&ahh.gp.isin(gg)]; print(x.casa.value_counts().to_dict()); 
# +1.5 justo implicito por el ML: para todos los juegos con ambos
z=pd.DataFrame(dict(q=qml,a=M['ah+1.5'],b=M['ah-1.5'],d=dif,c=c))[(~dob)&np.isfinite(qml)&np.isfinite(M['ah+1.5'])]; z['bin']=pd.cut(z.q,[0,.35,.4,.45,.5,.55,.6,.7,1]); print(z.groupby('bin').agg(n=('q','size'),q=('q','mean'),casa_mas15=('a','mean'),real=('d',lambda x:(x>-1.5).mean()),c=('c','mean')).round(3))
z['raro']=(z.a<z.q+.03); print('+1.5 casi igual o menor que ML (imposible):',z.raro.sum(),'real en raros',(z[z.raro].d>-1.5).mean(),'casa',z[z.raro].a.mean(), 'c',z[z.raro].c.mean())
v=z[(z.c>=1.75)&~z.raro]; print('sin raros c>=1.75:',len(v),'cubre',(v.d>-1.5).mean(),'roi',np.where(v.d>-1.5,v.c-1,-1).mean())
print(ahh[ahh.gp==fr[fr.q>.5].gp.iloc[0]][['casa','linea','cuota_1','cuota_2']].to_string() if (fr.q>.5).any() else 'ninguno favorito')

# %%

G_,Fd,Fs,_=FX['nhl']; P_,y_,q_,c1,c2,f_=RL['nhl','ganador']; p=P_[:,-1]; k=np.isfinite(p)&(np.maximum(p,1-p)>=.6)&(np.where(p>=.5,c1,c2)>=1.75)
print('por temporada',pd.DataFrame(dict(T=G_['T'][k],w=((p>=.5)==(y_==1))[k])).groupby('T').w.agg(['size','mean']).T.to_string())
J_=JUG['nhl']; print(J_.groupby('n_act').size().to_dict()); 
cc=np.array(Fd.columns); dl=(G_.gh-G_.ga).values
ok_=np.isfinite(y_)&np.isfinite(q_); r=[(c,np.corrcoef(np.nan_to_num(Fd[c].values[ok_].astype(float)),(y_-q_)[ok_])[0,1]) for c in cc if Fd[c].notna().any()]; print(sorted(r,key=lambda t:-abs(t[1]))[:10])
P2,y2,q2,*_r=RL['nhl','total']; ok2=np.isfinite(y2)&np.isfinite(q2); r=[(c,np.corrcoef(np.nan_to_num(Fs[c].values[ok2].astype(float)),(y2-q2)[ok2])[0,1]) for c in Fs if Fs[c].notna().any()]; print(sorted(r,key=lambda t:-abs(t[1]))[:10])
for nm_ in ('jD_n_act','jD_top','jD_ev'):
    if nm_ in Fd: x=Fd[nm_].values; print(nm_,pd.DataFrame(dict(x=np.round(x),y=y_-q_))[ok_].groupby('x').y.agg(['size','mean']).to_string())
e=np.where(k)[0][:3]
for i in e: print(G_.iloc[i].to_dict(), J_[J_.gid==G_.gp[i]].round(2).to_string())

# %%

# --- LMP +1.5: precio, periodo, lado
def res(k,gana,c): 
    w=gana[k]; cc_=c[k]; u=np.where(w,cc_-1,-1); return f"n={k.sum()} acierto={100*w.mean():.1f} equilibrio={100*np.mean(1/cc_):.1f} roi={100*u.mean():+.1f} z={u.mean()/u.std(ddof=1)*len(u)**.5:+.2f}" if k.sum()>4 else f"n={k.sum()}"
base=~dob&np.isfinite(dif)
Hm,Hv=M['ahc1+1.5'].values.astype(float),M['ahc2-1.5'].values.astype(float)   # local +1.5, visita +1.5 (contra local -1.5)
for nm_,c_,w_ in (('LOCAL +1.5',Hm,dif>-1.5),('VISITA +1.5',Hv,dif<1.5),('LOCAL ML',q0.ml_h.values,dif>0),('VISITA -1.5',M['ahc2+1.5'].values.astype(float),dif<-1.5)):
    print(nm_)
    for lo,hi in ((1.2,1.4),(1.4,1.6),(1.6,1.75),(1.75,2.1),(1.75,3)): 
        k=base&(c_>=lo)&(c_<hi); print('  ',lo,hi,'| todo',res(k,w_,c_),'| <=2020',res(k&(T<=2020),w_,c_),'| 2021+',res(k&(T>=2021),w_,c_),'| 2024+',res(k&(T>=2024),w_,c_))
print(sorted(os.listdir('/home/user/eg2/mercado/betexplorer'))[:60])

# %%

# --- NHL corregido: los porteros vienen con posicion vacia; fuera de los patinadores y del conteo
d=pd.concat([pd.read_csv(f,low_memory=False) for f in sorted(glob.glob(J+'nhl_*.csv'))]); d['f']=pd.to_datetime(d.game_date.astype(str).str[:10]); d['T']=d.season.astype(str).str[:4].astype(int)+1; d['gid']=d.game_id.astype(str); d['pid']=d.player_id; d['team']=d.home_away
tm=d.toi.astype(str).str.split(':',expand=True); d['min']=pd.to_numeric(tm[0],errors='coerce')+pd.to_numeric(tm[1],errors='coerce')/60; d=d.sort_values(['f','gid'],kind='stable')
sk=d[d.position.notna()&(d['min']>0)]; cols=['goals','assists','shots_on_goal','plus_minus','hits','blocked_shots','pim','power_play_goals','giveaways','takeaways']; ev,er=tasas(sk,cols,'min',10,400); jn=juntar(sk,cols,ev,er,300,10.).drop(columns=['n_act','top'])
k=np.isfinite(ev); print('tiros por jugador corr',np.corrcoef((ev*er[:,2])[k],sk.shots_on_goal.values[k])[0,1],'goles',np.corrcoef((ev*er[:,0])[k],sk.goals.values[k])[0,1])
gk=d[d.position.isna()&d.starter.astype(str).str.lower().eq('true')].copy(); gk['sa']=pd.to_numeric(gk.shots_against,errors='coerce'); gk['gac']=pd.to_numeric(gk.goals_against,errors='coerce'); ev,er=tasas(gk,['gac'],'sa',10,900); gk['p_svgk']=1-er[:,0]; print('porteros',len(gk),gk.p_svgk.describe()[['mean','std']].tolist()); JUG['nhl']=jn.merge(gk.groupby(['gid','team']).p_svgk.first().reset_index(),on=['gid','team'],how='left')
# n_act tambien fuera en las demas (cuantos jugaron depende de como va el juego)
for l in ('nba','nfl'): JUG[l]=JUG[l].drop(columns=[c for c in ('n_act','top') if c in JUG[l]])
d=pd.concat([pd.read_csv(f,low_memory=False) for f in sorted(glob.glob(J+'mbb_*.csv'))]).rename(columns=ren); d['f']=pd.to_datetime(d.game_date.astype(str).str[:10]); d['T']=d.season.astype(int); d['gid']=d.game_id.astype(str); d['min']=pd.to_numeric(d.minutes,errors='coerce'); d=d[d['min']>0].sort_values(['f','gid'],kind='stable')
cols=['points','fga','fta','f3a','fgm','orb','drb','ast','stl','blk','tov','pf']; ev,er=tasas(d,cols,'min',10,300); JUG['ncaamb']=juntar(d,cols,ev,er,200,3.).drop(columns=['n_act','top'])
for l in ('nhl','ncaamb','nba','nfl'): FX[l]=con_jug(l); print(l,FX[l][1].shape,FX[l][3])
for l,ms in (('nhl',('ganador','total')),('nba',('ganador','spread','total')),('nfl',('ganador','spread','total')),('ncaamb',('ganador','spread','total'))):
    for m_ in ms: corre(l,m_)
pickle.dump(RL,open(C+'sl_rl.pkl','wb'))

# %%
import inspect
for f in (SL,selec,informe):
    try: print(inspect.getsource(f)[:2500]); print('-----')
    except Exception as e: print(f,e)
for n_ in ('g','q0','M','F','FD','B','Mx','PT','PT2'):
    o=globals().get(n_); print(n_,type(o).__name__,getattr(o,'shape',None), list(getattr(o,'columns',[]))[:45])

# %%

import statsmodels.api as sm
from scipy.stats import beta as Be
yy=np.nan_to_num(y); base_ok=ok&np.isfinite(mo)
def add(vs,C=.02,pen=8.):
    out=np.full(len(y),np.nan); X=F[vs].values.astype(float)
    for s in range(2018,2028):
        tr=np.where(base_ok&(T<s)&(T>=2014))[0]; te=np.where(base_ok&(T==s))[0]
        if len(te)==0 or len(tr)<250: continue
        mu=np.nanmean(X[tr],0); sd=np.nanstd(X[tr],0); Zt=np.nan_to_num((X[tr]-mu)/sd); Ze=np.nan_to_num((X[te]-mu)/sd); o=lg(mo[tr])
        f=lambda b:(ll(sg(o+Zt@b),yy[tr]).sum()+pen*(b@b), Zt.T@(sg(o+Zt@b)-yy[tr])+2*pen*b)
        b=minimize(f,np.zeros(len(vs)),jac=True).x; out[te]=sg(lg(mo[te])+Ze@b)
    return out,b.round(3)
per=((2018,2022),(2023,2027))
print('T max',T.max(), 'n por temp', {int(t):int((base_ok&(T==t)).sum()) for t in range(2016,2028)})
k1=base_ok&(T>=2018); print('hoy        ',regla(mo,co,cu,y,k1,per=per))
for vs in (['S_bat_airOuts'],['S_pit_pitchesThrown'],['S_bat_airOuts','S_pit_pitchesThrown']):
    p_,b_=add(vs); k=k1&np.isfinite(p_); print(vs,b_,par(ll(mo,y)[k]-ll(p_,y)[k]),regla(p_,co,cu,y,k,per=per))
print('bandas del modelo de hoy, 1.75+, 2018-22 / 2023+ / por temporada')
s1=mo>=.5; ps=np.where(s1,mo,1-mo); c_=np.where(s1,co,cu); w=s1==(y==1)
for lo,hi in ((.5,.55),(.55,.6),(.6,.65),(.65,1)):
    for a,b_ in per:
        k=base_ok&(T>=a)&(T<=b_)&(ps>=lo)&(ps<hi)&(c_>=1.75); n_,x=k.sum(),w[k].sum(); print(lo,hi,a,b_,f"{x}/{n_}={100*x/n_:.1f}% IC {100*Be.ppf(.025,x+.5,n_-x+.5):.0f}-{100*Be.ppf(.975,x+.5,n_-x+.5):.0f} p media {ps[k].mean():.3f} momio {c_[k].mean():.2f} roi {100*np.where(w[k],c_[k]-1,-1).mean():+.1f}")
k=base_ok&(ps>=.65)&(c_>=1.75)&(T>=2018); print({int(t):f"{w[k&(T==t)].sum()}/{(k&(T==t)).sum()}" for t in range(2018,2028)})
r15=base&(Hm>=1.75)&(T>=2014); x=(dif>-1.5)[r15].sum(); n_=r15.sum(); print('+1.5',x,n_,100*Be.ppf([.025,.975],x+.5,n_-x+.5))
