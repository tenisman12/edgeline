"""Modelo bayesiano jerarquico con angulos (29-dic-2026). Solo medicion, celdas en orden.
Resultados: trabajo/minar/2026-12-29_bayes_angulos.md"""

# %%

import pickle,numpy as np,pandas as pd,json,warnings; warnings.filterwarnings('ignore')
from scipy.stats import beta as Be
C='/root/claude-science-work/user-b98d692c/.cache/'
lg=lambda p:np.log(np.clip(p,1e-6,1-1e-6)/(1-np.clip(p,1e-6,1-1e-6))); sg=lambda z:1/(1+np.exp(-z)); ll=lambda p,y:-(y*np.log(np.clip(p,1e-9,1))+(1-y)*np.log(np.clip(1-p,1e-9,1)))
L=pickle.load(open(C+'sl_ligas.pkl','rb')); g,q0,M,F,FD,OUc,AHc,B=pickle.load(open(C+'sl_lmp.pkl','rb'))
print(g[['clima','wind','pp','asistencia','park','dh']].dropna().tail(3).to_string(), F.columns.tolist()[:80])
G={l:L[l][0].copy() for l in L}
z=q0.astype(float); lm=pd.DataFrame({'gp':g.gp,'f':pd.to_datetime(g.fecha),'h':g.h,'a':g.a,'gh':g.rh.astype(float),'ga':g.ra.astype(float),'q_home':(1/z.ml_h)/(1/z.ml_h+1/z.ml_a),'spread_home':np.nan,'q_cubre_home':np.nan,'total':z.lin,'q_over':(1/z.co)/(1/z.co+1/z.cu),'T':g.temp_}); G['lmp']=lm
nl=pd.read_csv('/tmp/dt/datos/mercado/nfl_lineas.csv',encoding='utf-8-sig',low_memory=False); print(list(nl.columns)); print(G['nfl'].tail(2).to_string())
SERIE={'mlb','lmp'}
def angulos(G_,l):
    n=len(G_); f=G_.f.values.astype('datetime64[D]').astype(int); h,a=G_.h.values,G_.a.values; gh,ga=G_.gh.values,G_.ga.values; qh,sp,tt,TT=G_.q_home.values,G_.spread_home.values,G_.total.values,G_['T'].values
    d=np.abs(gh-ga); big=np.nanquantile(d,.88); cl={'nfl':3,'ncaafb':3,'nba':4,'ncaamb':4}.get(l,1); un=1 if l in('nba','ncaamb','nhl','mlb','lmp') else 7
    st={}; h2={}; S=[];O=[]; lineas=[]; qs=tt[np.isfinite(tt)]
    lo,hi=pd.Series(tt).rolling(1500,min_periods=100).quantile(.2).shift(1).values,pd.Series(tt).rolling(1500,min_periods=100).quantile(.8).shift(1).values
    for j in range(n):
        R=[]
        for e,o,loc in ((h[j],a[j],1),(a[j],h[j],0)):
            s=st.get(e); r=dict()
            if s is None or s['T']!=TT[j]: s=st[e]=dict(T=TT[j],f=[],m=[],loc=[],ou=[],cub=[],fav=[],tot=[],op=[])
            k=len(s['f']); ds=f[j]-s['f'][-1] if k else 99
            r['segunda_noche']=un==1 and ds==1 and l in('nba','nhl','ncaamb'); r['3_en_4']=un==1 and k>=2 and f[j]-s['f'][-2]<=3 and l in('nba','nhl'); r['descansado']=k>0 and ds>=(4 if un==1 else 10) and ds<30
            m=s['m']; r['gano3']=k>=3 and all(x>0 for x in m[-3:]); r['perdio3']=k>=3 and all(x<0 for x in m[-3:]); r['perdio5']=k>=5 and all(x<0 for x in m[-5:]); r['gano5']=k>=5 and all(x>0 for x in m[-5:])
            r['tras_paliza_a_favor']=k>0 and m[-1]>=big; r['tras_paliza_en_contra']=k>0 and m[-1]<=-big; r['perdio_cerrado']=k>0 and -cl<=m[-1]<0; r['gano_cerrado']=k>0 and 0<m[-1]<=cl
            hh=h2.get((e,o)); r['revancha']=hh is not None and f[j]-hh[0]<400 and hh[1]<0 and not(l in SERIE and f[j]-hh[0]<=2)
            r['sorpresa_previa']=k>0 and s['fav'][-1]>.6 and m[-1]<0; r['perro_que_gano']=k>0 and s['fav'][-1]<.4 and m[-1]>0
            r['cubrio3']=k>=3 and all(x>0 for x in s['cub'][-3:]); r['no_cubrio3']=k>=3 and all(x<0 for x in s['cub'][-3:])
            w=0
            for x in s['loc'][::-1]:
                if x==0: w+=1
                else: break
            r['gira_larga']=(not loc) and w>=(5 if l in('mlb','lmp') else 3 if un==1 else 1); r['regresa_a_casa']=bool(loc) and w>=(5 if l in('mlb','lmp') else 3 if un==1 else 2)
            c=0
            for x in range(1,k+1):
                if s['op'][-x]==o and (f[j]-f[j] if False else 1): c+=1
                else: break
            r['va_0_2_serie']=l in SERIE and c>=2 and m[-1]<0 and m[-2]<0; r['perdio_ayer_serie']=l in SERIE and c==1 and m[-1]<0
            r['_c']=c; r['_ov3']=k>=3 and all(x>0 for x in s['ou'][-3:]); r['_un3']=k>=3 and all(x<0 for x in s['ou'][-3:]); r['_k']=k; r['_ds']=ds; r['_pal']=k>0 and s['tot'][-1]>0 and np.isfinite(tt[j]) and s['tot'][-1]>=1.45*tt[j]; r['_sec']=k>0 and np.isfinite(tt[j]) and s['tot'][-1]<=.55*tt[j]
            R.append(r)
        H,A=R; x={k_:float(H[k_])-float(A[k_]) for k_ in H if k_[0]!='_'}; q=qh[j]
        x['local_perro']=float(q<.5) ; x['local_perro_corto']=float(.42<=q<.5); x['visita_favorita_amplia']=float(q<.35); x['local_favorito_amplio']=float(q>.7); x['inicio_temporada']=float(min(H['_k'],A['_k'])<5); x['base']=1.; S.append(x)
        t=dict(ambos_seg_noche=H['segunda_noche']and A['segunda_noche'],una_seg_noche=H['segunda_noche']!=A['segunda_noche'],ambos_descansados=H['descansado']and A['descansado'],over3_ambos=H['_ov3']and A['_ov3'],over3_uno=H['_ov3']!=A['_ov3'],under3_ambos=H['_un3']and A['_un3'],under3_uno=H['_un3']!=A['_un3'],previo_muchos_puntos=H['_pal']or A['_pal'],previo_pocos_puntos=H['_sec']or A['_sec'],linea_alta=tt[j]>=hi[j],linea_baja=tt[j]<=lo[j],parejo=abs(q-.5)<.04,favorito_amplio=abs(q-.5)>.2,ambos_en_racha_mala=H['perdio3']and A['perdio3'],ambos_en_racha_buena=H['gano3']and A['gano3'],segundo_de_serie=l in SERIE and H['_c']==1,tercero_de_serie=l in SERIE and H['_c']>=2,inicio_temporada=min(H['_k'],A['_k'])<5,revancha=H['revancha']or A['revancha'],lunes=(f[j]+3)%7==0,domingo=(f[j]+3)%7==6,regresa_a_casa=H['regresa_a_casa'],gira_larga=A['gira_larga'],tras_paliza=H['tras_paliza_a_favor']or H['tras_paliza_en_contra']or A['tras_paliza_a_favor']or A['tras_paliza_en_contra'],base=1)
        O.append({k_:float(v) for k_,v in t.items()})
        if np.isfinite(gh[j]) and np.isfinite(ga[j]):
            mg=gh[j]-ga[j]; to=gh[j]+ga[j]
            for e,o,loc,s_ in ((h[j],a[j],1,1),(a[j],h[j],0,-1)):
                s=st[e]; s['f'].append(f[j]); s['m'].append(s_*mg); s['loc'].append(loc); s['op'].append(o); s['tot'].append(to); s['ou'].append(np.sign(to-tt[j]) if np.isfinite(tt[j]) else 0); s['cub'].append(np.sign(s_*(mg+sp[j])) if np.isfinite(sp[j]) else 0); s['fav'].append((q if s_>0 else 1-q) if np.isfinite(q) else .5); h2[(e,o)]=(f[j],s_*mg)
    return pd.DataFrame(S),pd.DataFrame(O)
A={l:angulos(G[l],l) for l in G}
for l in A: print(l,len(A[l][0]),A[l][0].abs().mean().round(3).to_dict())
pickle.dump((G,A),open(C+'angulos_hist.pkl','wb'))

# %%

O=A['lmp'][1]; tp=pd.to_numeric(g.clima.astype(str).str.extract(r'(\d+)')[0],errors='coerce'); O['frio']=(tp<62)*1.; O['calor']=(tp>=85)*1.; O['de_dia']=(F.S_x_dia.fillna(0)>0)*1.; w=pd.to_numeric(g.wind.astype(str).str.extract(r'(\d+)')[0],errors='coerce'); O['viento_afuera']=((w>=8)&g.wind.astype(str).str.contains('Out'))*1.; O['viento_adentro']=((w>=8)&g.wind.astype(str).str.contains('In'))*1.
j=G['nfl'][['gp']].merge(nl.drop_duplicates('game_id'),left_on='gp',right_on='game_id',how='left'); assert len(j)==len(G['nfl']); print('nfl cruzados',j.wind.notna().mean(),j.game_id.notna().mean())
O=A['nfl'][1]; O['viento_10_20']=((j.wind>=10)&(j.wind<20)&j.roof.isin(['outdoors','open'])).values*1.; O['noche']=(j.gametime.astype(str).str[:2]>='20').values*1.; O['parejo_3']=(j.spread_line.abs()<=3).values*1.; O['frio']=((j.temp<35)&j.roof.isin(['outdoors','open'])).values*1.
mo=B.todo_mo.values; dob=g.dh.astype(bool).values
def datos(l,m):
    G_=G[l]; d=(G_.gh-G_.ga).values; t=(G_.gh+G_.ga).values; X=A[l][0 if m!='total' else 1]
    if m=='ganador': q=G_.q_home.values; y=np.where(d==0,np.nan,(d>0)*1.)
    elif m=='total': q=mo if l=='lmp' else G_.q_over.values; y=np.where(t==G_.total.values,np.nan,(t>G_.total.values)*1.); q=np.where(np.isfinite(G_.total.values)&np.isfinite(G_.q_over.values),q,np.nan)
    else: q=G_.q_cubre_home.values; s=d+G_.spread_home.values; y=np.where(s==0,np.nan,(s>0)*1.)
    y=np.where(np.isfinite(d),y,np.nan); k=np.isfinite(q)&np.isfinite(y)
    if l=='lmp' and m=='total': k&=~dob
    return X,q,y,k
def eb(X,q,y,grupos,heavy=False):
    """logistica bayesiana jerarquica: grupos = lista de indices de columnas con varianza comun; tau por evidencia (Laplace). heavy: colas de herradura."""
    from scipy.linalg import cho_factor,cho_solve
    r=y-q; w=q*(1-q); gr=X.T@r; H=X.T@(X*w[:,None]); taus=[.005,.01,.02,.04,.07,.11,.18]; sel_=[.02]*len(grupos); lam=np.ones(X.shape[1])
    def ev(s):
        v=np.zeros(X.shape[1]); 
        for i,g_ in enumerate(grupos): v[g_]=(s[i]*lam[g_])**2
        c=cho_factor(H+np.diag(1/v)); b=cho_solve(c,gr); return .5*gr@b-np.log(np.diag(c[0])).sum()-.5*np.log(v).sum()-.5*sum((np.log(s_/.03))**2/4 for s_ in s),b,c
    for vuelta in range(4 if heavy else 2):
        for i in range(len(grupos)): sel_[i]=max(taus,key=lambda t:ev(sel_[:i]+[t]+sel_[i+1:])[0])
        if heavy:
            _,b,c=ev(sel_); vb=np.diag(cho_solve(c,np.eye(len(b)))); s=np.concatenate([np.full(len(g_),sel_[i]) for i,g_ in enumerate(grupos)]); o=np.concatenate(grupos); ss=np.empty(len(b)); ss[o]=s; lam=np.clip(np.sqrt((1*1+(b*b+vb)/ss**2)/(2)),.3,6)   # t con 1 gl
    _,b,c=ev(sel_); se=np.sqrt(np.diag(cho_solve(c,np.eye(len(b))))); return b,se,sel_
LG=['lmp','nfl','ncaafb','nba','ncaamb','nhl','mlb']; OUT={}
def corre(m,ligas,desde='2020-01-01'):
    D={l:datos(l,m) for l in ligas}; cols=[]
    for l in ligas: cols+=[c for c in D[l][0].columns if c not in cols]
    cols=[c for c in cols if c!='base']; K=len(cols); XX=[];q=[];y=[];f=[];lid=[];idx=[]
    for n_,l in enumerate(ligas):
        X,q_,y_,k=D[l]; x=X.reindex(columns=cols).fillna(0).values[k]; XX.append(x); q.append(q_[k]); y.append(y_[k]); f.append(G[l].f.values[k]); lid.append(np.full(k.sum(),n_)); idx.append(np.where(k)[0])
    XX=np.vstack(XX); q=np.concatenate(q); y=np.concatenate(y); f=np.concatenate(f); lid=np.concatenate(lid); idx=np.concatenate(idx); nl_=len(ligas)
    Z=np.zeros((len(q),K+nl_*K+nl_),np.float32); Z[:,:K]=XX
    for n_ in range(nl_): z_=lid==n_; Z[z_,K+n_*K:K+(n_+1)*K]=XX[z_]; Z[z_,K+nl_*K+n_]=1
    act=np.abs(Z).sum(0)>=60; Z=Z[:,act].astype(float); nm=np.array([('*',c) for c in cols]+[(l,c) for l in ligas for c in cols]+[(l,'base') for l in ligas])[act]; pos=np.where(act)[0]
    gr=[np.where(pos<K)[0],np.where((pos>=K)&(pos<K+nl_*K))[0],np.where(pos>=K+nl_*K)[0]]
    P={'jer':np.full(len(q),np.nan),'herr':np.full(len(q),np.nan)}; cor=pd.date_range(desde,'2027-01-15',freq='3MS').values
    for a_,b_ in zip(cor,np.r_[cor[1:],np.datetime64('2027-06-01')]):
        tr=f<a_; te=(f>=a_)&(f<b_)
        if te.sum()==0 or tr.sum()<800: continue
        for nn,hv in(('jer',False),('herr',True)): b,se,s=eb(Z[tr],q[tr],y[tr],gr,hv); P[nn][te]=sg(lg(q[te])+Z[te]@b)
    b,se,s=eb(Z,q,y,gr,False); print('\n#####',m,'taus',s,'n',len(q))
    for nn in P:
        for n_,l in enumerate(ligas+['TODAS']):
            k=np.isfinite(P[nn])&((lid==n_) if n_<nl_ else True); 
            if not k.sum(): continue
            o=np.argsort(f[k],kind='stable'); d=(ll(q[k],y[k])-ll(P[nn][k],y[k]))[o]; h=len(d)//2; ac=lambda p:100*((p[k]>=.5)==(y[k]==1)).mean()
            print(f"{nn:5s}{l:7s} n={k.sum()} mil={1000*d.mean():+.2f} z={d.mean()/d.std(ddof=1)*len(d)**.5:+.2f} mitades {1000*d[:h].mean():+.1f}/{1000*d[h:].mean():+.1f} acierto {ac(q):.1f}->{ac(P[nn]):.1f}")
    i=np.argsort(-np.abs(b/se))[:14]; print([(*nm[x],round(float(b[x]*25),1),round(float(b[x]/se[x]),1),int(np.abs(Z[:,x]).sum())) for x in i])
    OUT[m]=dict(P=P,q=q,y=y,f=f,lid=lid,idx=idx,lig=ligas,b=b,se=se,nm=nm)
corre('total',LG); corre('ganador',LG); corre('spread',['nfl','ncaafb','nba','ncaamb'])

# %%

def ic(w): x,n=int(w.sum()),len(w); return f"{x}/{n}={100*x/max(n,1):.1f}%" + (f"[{100*Be.ppf(.025,x+.5,n-x+.5):.0f}-{100*Be.ppf(.975,x+.5,n-x+.5):.0f}]" if n else '')
def cuo(l,m,idx,q):
    if l=='lmp': z_=q0.astype(float).iloc[idx]; return (z_.co.values,z_.cu.values) if m=='total' else (z_.ml_h.values,z_.ml_a.values)
    return 1/(q*1.045),1/((1-q)*1.045)
def cuenta(p,q,y,c1,c2,k,PM=.5): s=p>=.5; ps=np.where(s,p,1-p); c=np.where(s,c1,c2); kk=k&np.isfinite(p)&(ps>=PM)&(c>=1.8); w=(s==(y==1))[kk]; return ic(w)+(f" roi{100*np.where(w,c[kk]-1,-1).mean():+.0f}" if kk.sum() else '')
print('LMP solo'); FX_={}
for m,nm_ in (('total','modelo ★'),('ganador','casa')):
    X,q,y,k=datos('lmp',m); X=X.loc[:,X[k].abs().sum()>=40]; Z=X.values[k]; q_,y_=q[k],y[k]; T_=g.temp_.values[k]; c1,c2=cuo('lmp',m,np.where(k)[0],q_)
    b0=[i for i,c in enumerate(X.columns) if c=='base']; gr=[np.array([i for i in range(Z.shape[1]) if i not in b0]),np.array(b0)]
    res={}
    for nn,hv in(('jerarquico',False),('herradura',True)):
        p=np.full(len(q_),np.nan)
        for t in range(2018,2027):
            tr,te=T_<t,T_==t
            if tr.sum()>=300: b,se,s=eb(Z[tr],q_[tr],y_[tr],gr,hv); p[te]=sg(lg(q_[te])+Z[te]@b)
        res[nn]=p; kk=np.isfinite(p); d=(ll(q_,y_)-ll(p,y_))[kk]; h=len(d)//2; print(m,nn,'n',kk.sum(),f"mil {1000*d.mean():+.2f} z {d.mean()/d.std(ddof=1)*len(d)**.5:+.2f} mitades {1000*d[:h].mean():+.1f}/{1000*d[h:].mean():+.1f}")
    for nn,p in [('base',q_)]+list(res.items()):
        for a_,b_ in((2018,2022),(2023,2026)): k_=(T_>=a_)&(T_<=b_)&np.isfinite(res['jerarquico']); print('  ',m,nn,a_,'todos',ic(((p>=.5)==(y_==1))[k_]),'| 1.80+',cuenta(p,q_,y_,c1,c2,k_),'| p55',cuenta(p,q_,y_,c1,c2,k_,.55),'| p60',cuenta(p,q_,y_,c1,c2,k_,.6),'| p65',cuenta(p,q_,y_,c1,c2,k_,.65))
    b,se,s=eb(Z,q_,y_,gr,False); i=np.argsort(-np.abs(b/se))[:10]; print(m,'taus',s,[(X.columns[x],round(25*b[x],1),round(b[x]/se[x],1),int(np.abs(Z[:,x]).sum())) for x in i])
    # ventana: acuerdo entre estrella y angulos
    if m=='total':
        p=res['jerarquico']; s=q_>=.5; pa=np.where(s,q_,1-q_); dd=np.where(s,p-q_,q_-p); c=np.where(s,c1,c2); w=s==(y_==1)
        for a_,b_ in((2018,2022),(2023,2026)): k_=(T_>=a_)&(T_<=b_)&(pa>=.6)&(c>=1.8)&np.isfinite(p); print('   ★ con angulos a favor',a_,ic(w[k_&(dd>0)]),'en contra',ic(w[k_&(dd<=0)]))
print('OTRAS a 1.80+ desde 2023, casa -> con angulos')
for m,o in OUT.items():
    for n_,l in enumerate(o['lig']):
        k_=(o['lid']==n_)&(o['f']>=np.datetime64('2023-01-01')); c1=np.full(len(o['q']),np.nan); c2=c1.copy(); kk=o['lid']==n_; a1,a2=cuo(l,m,o['idx'][kk],o['q'][kk]); c1[kk],c2[kk]=a1,a2
        print(m,l,cuenta(o['q'],o['q'],o['y'],c1,c2,k_),'->',cuenta(o['P']['jer'],o['q'],o['y'],c1,c2,k_),'| p55',cuenta(o['P']['jer'],o['q'],o['y'],c1,c2,k_,.55),'| p60',cuenta(o['P']['jer'],o['q'],o['y'],c1,c2,k_,.6))
