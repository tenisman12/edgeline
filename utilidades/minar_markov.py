"""Cadenas de Markov y modelos iterativos (29-dic-2026). Solo medicion, celdas en orden. Lee los datos guardados por minar_super_learner.py.
Resultados: trabajo/minar/2026-12-29_markov.md"""

# %%
import pickle,os,numpy as np,pandas as pd
C='/root/claude-science-work/user-b98d692c/.cache/'
def des(o,d=0):
    if isinstance(o,dict): 
        for k,v in list(o.items())[:12]: print(' '*d,k,end=': '); des(v,d+2)
    elif isinstance(o,(tuple,list)): 
        print(type(o).__name__,len(o)); 
        for v in o[:8]: des(v,d+2)
    elif hasattr(o,'columns'): print('DF',o.shape,list(o.columns)[:60])
    else: print(' '*d,type(o).__name__,getattr(o,'shape',str(o)[:80]))
for f in ('sl_lmp.pkl','sl_ligas.pkl'):
    o=pickle.load(open(C+f,'rb')); print('=====',f); des(o)
B0=pd.read_csv(C+'bayes.csv'); print(B0.shape,B0.temp_.value_counts().sort_index().to_dict()); print(B0.tail(2).T.to_string())
try:
    import sklearn,lightgbm,numba,scipy; print('paquetes ok')
except Exception as e: print(e)

# %%

import time
from numba import njit
from scipy.optimize import minimize
from scipy.stats import norm
lg=lambda p:np.log(np.clip(p,1e-4,1-1e-4)/(1-np.clip(p,1e-4,1-1e-4))); sg=lambda x:1/(1+np.exp(-x))
ll=lambda p,y:-(y*np.log(np.clip(p,1e-6,1-1e-6))+(1-y)*np.log(1-np.clip(p,1e-6,1-1e-6)))
FXL=pickle.load(open(C+'sl_ligas.pkl','rb')); FXL=FXL if isinstance(FXL,dict) else next(o for o in FXL if isinstance(o,dict) and 'mlb' in o); print(list(FXL))
b=B0.copy(); b['q_home']=(1/b.ml_h)/(1/b.ml_h+1/b.ml_a); b['q_over']=(1/b.co)/(1/b.co+1/b.cu); b['f']=pd.to_datetime(b.fecha); b['gh']=b.rh; b['ga']=b.ra; b['total']=b.lin; b['T']=b.temp_; b['spread_home']=np.nan
b.loc[b.duplicated(['fecha','h','a'],keep=False),['q_home','q_over']]=np.nan
# ---------- 1 y 4: cadena de Markov de equipos (LRMC) y ajuste iterativo ataque/defensa
def ratings(G,hl):
    G=G.reset_index(drop=True); es={e:i for i,e in enumerate(sorted(set(G.h)|set(G.a)))}; n=len(es); hi=G.h.map(es).values; ai=G.a.map(es).values; gh,ga=G.gh.values.astype(float),G.ga.values.astype(float)
    sd=np.nanstd((gh-ga)[:max(200,len(G)//6)]); hfa=np.nanmean((gh-ga)[:max(200,len(G)//6)]); mu=np.nanmean((gh+ga)[:200])/2
    W=np.zeros((n,n)); P_=np.zeros((n,n)); N_=np.zeros((n,n)); pi=np.ones(n)/n; O=np.zeros(n); Df=np.zeros(n); out=np.full((len(G),3),np.nan)
    f=pd.to_datetime(G.f).values.astype('datetime64[D]'); ini=np.r_[0,np.where(f[1:]!=f[:-1])[0]+1,len(G)]; prev=None
    for k in range(len(ini)-1):
        i,j=ini[k],ini[k+1]
        if prev is not None:
            dd=(f[i]-prev).astype(int); dc=.5**(min(dd,60)/hl); W*=dc; P_*=dc; N_*=dc
            R=W+.6/n*np.maximum(1,0); R=R/np.maximum(R.sum(1,keepdims=True),1e-9)
            for _ in range(12): pi=.9*(pi@R)+.1/n
            for _ in range(4):
                O=((P_-(mu+0*N_)*N_+N_*Df[None,:]).sum(1))/(N_.sum(1)+4); Df=-((P_.T-mu*N_.T-N_.T*O[None,:]).sum(1))/(N_.sum(1)+4)
        out[i:j,0]=np.log(pi[hi[i:j]]*n)-np.log(pi[ai[i:j]]*n); out[i:j,1]=O[hi[i:j]]-Df[ai[i:j]]-O[ai[i:j]]+Df[hi[i:j]]; out[i:j,2]=O[hi[i:j]]-Df[ai[i:j]]+O[ai[i:j]]-Df[hi[i:j]]
        for t in range(i,j):
            if not np.isfinite(gh[t]+ga[t]): continue
            r=norm.cdf((gh[t]-ga[t]-hfa)/sd); h,a=hi[t],ai[t]; W[a,h]+=r; W[a,a]+=1-r; W[h,a]+=1-r; W[h,h]+=r
            P_[h,a]+=gh[t]-hfa/2; P_[a,h]+=ga[t]+hfa/2; N_[h,a]+=1; N_[a,h]+=1; mu+=.002*((gh[t]+ga[t])/2-mu)
        prev=f[i]
    return out
# ---------- 2: cadena oculta (HMM gaussiana) sobre lo que cada equipo se aparta de la casa
@njit
def fb(x,ini,fin,A,mu,s,p0):
    K=len(mu); pred=np.zeros((len(x),K)); xi=np.zeros((K,K)); gs=np.zeros(K); gx=np.zeros(K); gxx=np.zeros(K); L=0.
    for q in range(len(ini)):
        a,b_=ini[q],fin[q]; m=b_-a; al=np.zeros((m,K)); E=np.zeros((m,K)); c=np.zeros(m); st=p0.copy()
        for t in range(m):
            pred[a+t]=st
            for k in range(K): E[t,k]=np.exp(-.5*((x[a+t]-mu[k])/s[k])**2)/s[k]+1e-12 if not np.isnan(x[a+t]) else 1.
            al[t]=st*E[t]; c[t]=al[t].sum(); al[t]/=c[t]; st=al[t]@A; L+=np.log(c[t])
        be=np.ones(K)
        for t in range(m-1,-1,-1):
            g=al[t]*be; g/=g.sum()
            if not np.isnan(x[a+t]): gs+=g; gx+=g*x[a+t]; gxx+=g*x[a+t]**2
            if t>0:
                v=E[t]*be; 
                for i in range(K):
                    for k in range(K): xi[i,k]+=al[t-1,i]*A[i,k]*v[k]/c[t]
                be=A@v/c[t]
    return pred,xi,gs,gx,gxx,L
def hmm(G,res,K,signo):
    """res por juego (lado local). signo=-1: el visitante lleva el negativo; +1: igual (totales). Devuelve E[res] del siguiente juego local y visita."""
    n=len(G); L=pd.DataFrame({'i':np.r_[np.arange(n),np.arange(n)],'l':np.r_[np.zeros(n),np.ones(n)].astype(int),'e':np.r_[G.h.values,G.a.values],'T':np.r_[G['T'].values,G['T'].values],'x':np.r_[res,signo*res]}).sort_values(['e','T','i'],kind='stable').reset_index(drop=True)
    sd=np.nanstd(L.x); x=L.x.values/sd; key=(L.e.astype(str)+'|'+L['T'].astype(str)).values; ini=np.r_[0,np.where(key[1:]!=key[:-1])[0]+1]; fin=np.r_[ini[1:],len(L)]; Ts=L['T'].values[ini]; out=np.full((n,2),np.nan); par_=None
    A=np.full((K,K),.1/(K-1)); np.fill_diagonal(A,.9); mu=np.linspace(-.3,.3,K); s=np.ones(K); p0=np.ones(K)/K; info=[]
    for te in sorted(set(Ts))[2:]:
        tr=Ts<te
        for it in range(60 if par_ is None else 15):
            _,xi,gs,gx,gxx,LL=fb(x,ini[tr],fin[tr],A,mu,s,p0); A=(xi+np.eye(K)*8+1)/(xi+np.eye(K)*8+1).sum(1,keepdims=True); mu=gx/(gs+50); s=np.sqrt(np.maximum((gxx-2*mu*gx+mu**2*gs)/np.maximum(gs,1),.05)); 
            for _ in range(50): p0=p0@A
        par_=1; u=Ts==te; pr,*_=fb(x,ini[u],fin[u],A,mu,s,p0)
        for a,b_ in zip(ini[u],fin[u]): out[L.i.values[a:b_],L.l.values[a:b_]]=pr[a:b_]@mu
        info=(np.round(np.diag(A),2),np.round(mu,2))
    return out*sd,info
# ---------- 3: cadena observada (over/under y cubre/no cubre) con transiciones por equipo encogidas
def cadena(G,z,signo,k0=25):
    pend=[]; cur=None; N=np.ones((9,2))*50.; tm={}; last={}; out=np.full((len(G),2),np.nan); f=G.f.values; h,a,TT=G.h.values,G.a.values,G['T'].values
    for j in range(len(G)):
        if f[j]!=cur:
            for i in pend:
                for e,v in ((h[i],z[i]),(a[i],signo*z[i])):
                    s=last.get(e,(0,0,TT[i])); s=(0,0) if s[2]!=TT[i] else s[:2]; c=(s[0]+1)*3+s[1]+1; w=int(v>0); N[c,w]+=1; tm.setdefault((e,c),np.zeros(2))[w]+=1; last[e]=(int(np.sign(v)),s[0],TT[i])
            pend=[]; cur=f[j]
        for l,e in enumerate((h[j],a[j])):
            s=last.get(e,(0,0,TT[j])); s=(0,0) if s[2]!=TT[j] else s[:2]; c=(s[0]+1)*3+s[1]+1; p=N[c,1]/N[c].sum(); t=tm.get((e,c),np.zeros(2)); out[j,l]=(t[1]+k0*p)/(t.sum()+k0)-.5
        if np.isfinite(z[j]) and z[j]!=0: pend.append(j)
    return out
def par(d): d=np.asarray(d,float); h=len(d)//2; return f"n={len(d)} mil={1000*d.mean():+.2f} z={d.mean()/d.std(ddof=1)*len(d)**.5:+.2f} mitades {1000*d[:h].mean():+.1f}/{1000*d[h:].mean():+.1f}"
def selec(p,c1,c2,y,PM,CM=1.75):
    s1=p>=.5; ps=np.where(s1,p,1-p); c=np.where(s1,c1,c2); k=np.isfinite(p)&np.isfinite(y)&(ps>=PM)&(c>=CM); w=(s1==(y==1))[k]; return f"{int(w.sum())}/{int(k.sum())}" 
def wf(X,base,y,T,pen=25.,desde=3):
    X=np.asarray(X,float).reshape(len(y),-1); out=np.full(len(y),np.nan); ok=np.isfinite(base)&np.isfinite(y)&np.isfinite(X).all(1); b=None
    for te in sorted(set(T))[desde:]:
        tr,u=ok&(T<te),ok&(T==te)
        if tr.sum()<250 or u.sum()==0: continue
        m,s=X[tr].mean(0),X[tr].std(0)+1e-9; Z=(X[tr]-m)/s; o=lg(base[tr])
        fn=lambda b:(ll(sg(o+Z@b),y[tr]).sum()+pen*(b@b)/2, Z.T@(sg(o+Z@b)-y[tr])+pen*b); b=minimize(fn,np.zeros(X.shape[1]),jac=True).x; out[u]=sg(lg(base[u])+(X[u]-m)/s@b)
    return out,b
RES={}
def prueba(l,G,mercs):
    G=G.sort_values('f',kind='stable').reset_index(drop=True); T_=G['T'].values.astype(int) if l=='lmp' else None
    if T_ is None:
        d=pd.to_datetime(G.f); T_=(d.dt.year*2+(d.dt.month>=7)).values.astype(int) if G['T'].nunique()<5 else G['T'].astype(int).values
    dif=(G.gh-G.ga).values.astype(float); tot=(G.gh+G.ga).values.astype(float); w=np.where(np.isfinite(dif),(dif>0)*1.,np.nan); t0=time.time()
    hl={'lmp':45,'mlb':90,'nba':60,'nhl':75,'futbol':200,'nfl':120,'ncaafb':120,'ncaamb':45}[l]
    R=ratings(G,hl); rs=w-G.q_home.values; rt=tot-G.total.values
    G2=G.assign(**{'T':G['T'].astype(int)}); hs2,i1=hmm(G2,rs,2,-1); hs3,_=hmm(G2,rs,3,-1); ht2,i2=hmm(G2,rt,2,1); ht3,_=hmm(G2,rt,3,1); cs=cadena(G2,rs,-1); ct=cadena(G2,rt,1)
    D_=lambda x:x[:,0]-x[:,1]; S_=lambda x:x[:,0]+x[:,1]
    lado={'cadena de equipos':R[:,0],'iterativo ataque/defensa':R[:,1],'oculta 2 estados':D_(hs2),'oculta 3 estados':D_(hs3),'racha observada':D_(cs)}
    total={'iterativo ataque/defensa':R[:,2],'oculta 2 estados':S_(ht2),'oculta 3 estados':S_(ht3),'racha observada':S_(ct)}
    print(f"\n######## {l} n={len(G)} {time.time()-t0:.0f}s | HMM lado {i1} total {i2}")
    for m,base,y,c1,c2 in mercs(G,dif,tot):
        fe=lado if m!='total' and 'total' not in m else total; k=np.isfinite(base)&np.isfinite(y)
        # el rating crudo sin casa, para ver si predice algo
        for nm_,x in list(fe.items())+[('TODAS',np.c_[tuple(fe.values())])]:
            p,bb=wf(x,base,y,T_); q=np.isfinite(p); RES[l,m,nm_]=(p,base,y,c1,c2,T_)
            extra='' 
            if l=='lmp': extra=' | base p60 '+' '.join(selec(np.where((T_>=a)&(T_<=b_)&q,base,np.nan),c1,c2,y,.6) for a,b_ in((2018,2022),(2023,2026)))+' -> '+' '.join(selec(np.where((T_>=a)&(T_<=b_),p,np.nan),c1,c2,y,.6) for a,b_ in((2018,2022),(2023,2026)))
            else: extra=' | p60 '+selec(p,c1,c2,y,.6)+' p57 '+selec(p,c1,c2,y,.57)
            print(f"  {m:16s} {nm_:26s} {par(ll(base[q],y[q])-ll(p[q],y[q]))} beta {np.round(bb,3)}{extra}",flush=True)
def m_lmp(G,dif,tot):
    yt=np.where(tot==G.total,np.nan,(tot>G.total)*1.); yt=np.where(G.q_over.notna(),yt,np.nan); yw=np.where(G.q_home.notna(),(dif>0)*1.,np.nan)
    return [('total/hoy',G.todo_mo.values,yt,G.co.values,G.cu.values),('ganador/casa',G.q_home.values,yw,G.ml_h.values,G.ml_a.values)]
prueba('lmp',b,m_lmp)

# %%

def m_liga(l):
    def f(G,dif,tot):
        V=1.045; y1=np.where(dif==0,np.nan,(dif>0)*1.); s=G.spread_home.values.astype(float); y2=np.where(np.isfinite(s),np.where(dif+s==0,np.nan,(dif+s>0)*1.),np.nan); y3=np.where(tot==G.total,np.nan,(tot>G.total)*1.); y3=np.where(G.total.notna(),y3,np.nan)
        o=[]
        for m,q,y in (('ganador',G.q_home,y1),('spread',G.q_cubre_home,y2),('total',G.q_over,y3)):
            q=q.values.astype(float)
            if m=='spread' and l in('mlb','nhl') : continue
            o.append((m,q,y,1/(q*V),1/((1-q)*V)))
        return o
    return f
for l in ('nfl','ncaafb','nhl','nba','mlb','ncaamb'): prueba(l,FXL[l][0].copy(),m_liga(l))

# %%

# ---- autocorreccion juego a juego en totales LMP (y ganador): se actualiza solo con dias anteriores
g5=b.sort_values('f',kind='stable').reset_index(drop=True); T5=g5['T'].values; fd=g5.f.values; tt=(g5.gh+g5.ga).values; yt=np.where(tt==g5.total,np.nan,(tt>g5.total)*1.); yt=np.where(g5.q_over.notna(),yt,np.nan); mo=g5.todo_mo.values; po=g5.todo_po.values; q=g5.q_over.values
def online(E,y,modo,eta,olv):
    """E: probabilidades de los expertos (col 0 = la base). modo 'pesos' (Hedge con olvido) o 'platt' (Newton en linea sobre a+b*logit)."""
    n,K=E.shape; out=np.full(n,np.nan); Ls=np.zeros(K); th=np.r_[0.,1.,np.zeros(K-1)]; X=np.c_[np.ones(n),lg(E)]; P0=np.eye(K+1)*eta; P=P0.copy(); pend=[]; cur=None
    for j in range(n):
        if fd[j]!=cur:
            for i in pend:
                if modo=='pesos': Ls=Ls*olv+ll(E[i],y[i])
                else:
                    p=sg(X[i]@th); w=max(p*(1-p),1e-3); P=P/olv; P=np.minimum(P,1.) if False else P; v=P@X[i]; P=P-np.outer(v,v)*w/(1+w*(X[i]@v)); th=th+P@X[i]*(y[i]-p)
            pend=[]; cur=fd[j]
        if not np.isfinite(E[j]).all(): continue
        if modo=='pesos': w=np.exp(-eta*(Ls-Ls.min())); w/=w.sum(); out[j]=sg(w@lg(E[j]))
        else: out[j]=sg(X[j]@th)
        if np.isfinite(y[j]): pend.append(j)
    return out
def rep(nm_,p,bs,y,c1,c2):
    k=np.isfinite(p)&np.isfinite(bs)&np.isfinite(y)&(T5>=2018); s=lambda z:' '.join(selec(np.where(k&(T5>=a)&(T5<=b_),z,np.nan),c1,c2,y,m) for m in(.6,.65) for a,b_ in((2018,2022),(2023,2026))); print(f"{nm_:44s} {par(ll(bs,y)[k]-ll(p,y)[k])} | {s(p)}",flush=True)
co,cu=g5.co.values,g5.cu.values; rep('hoy',mo,mo+1e-9,yt,co,cu)
for et,o_ in ((1,1.),(1,.995),(3,.99)): rep(f'pesos hoy/casa/bayes eta{et} olvido{o_}',online(np.c_[mo,q,po],yt,'pesos',et,o_),mo,yt,co,cu)
for et,o_ in ((.003,1.),(.01,1.),(.01,.999),(.03,.998)): 
    rep(f'recalibrar hoy eta{et} olvido{o_}',online(np.c_[mo],yt,'platt',et,o_),mo,yt,co,cu); rep(f'recalibrar hoy+casa eta{et} olvido{o_}',online(np.c_[mo,q],yt,'platt',et,o_),mo,yt,co,cu)
# promedio de las variantes del bayesiano (incertidumbre de estructura)
V=np.c_[tuple(g5[c+'_mo'].values for c in ('base','parque','elegido','todo'))]; rep('promedio de 4 versiones del bayesiano',sg(lg(V).mean(1)),mo,yt,co,cu)
for (l,m,nn),(p,bs,y,c1,c2,T_) in RES.items():
    if l=='lmp' : continue
    k=np.isfinite(p); d=ll(bs[k],y[k])-ll(p[k],y[k]); print(l,m,nn,k.sum(),f"mil {1000*d.mean():+.2f} z {d.mean()/d.std(ddof=1)*len(d)**.5:+.2f} p60 {selec(p,c1,c2,y,.6)} p57 {selec(p,c1,c2,y,.57)}")

# %%

def det(p,k,y=yt):
    s1=p>=.5; ps=np.where(s1,p,1-p); c=np.where(s1,co,cu); w=s1==(y==1); m=k&np.isfinite(p)&np.isfinite(y)&(ps>=.6)&(c>=1.75); return m,w,c
W1=online(np.c_[mo,q,po],yt,'pesos',1,1.); W1b=online(np.c_[mo,q,po],yt,'pesos',.5,1.); W2=online(np.c_[mo,q,po],yt,'pesos',2,1.); mix=sg((lg(mo)+lg(po))/2)
f_=lambda m,w,c: f"{w[m].sum()}/{m.sum()}={100*w[m].mean():.1f}% roi {100*np.where(w[m],c[m]-1,-1).mean():+.1f}" if m.sum() else '0'
for n_,p in (('hoy',mo),('bayes solo',po),('mitad hoy mitad bayes',mix),('pesos eta.5',W1b),('pesos eta1',W1),('pesos eta2',W2)):
    print(n_)
    for a,b_ in ((2018,2022),(2023,2026)):
        k=(T5>=a)&(T5<=b_); m0,w0,c0=det(mo,k); m,w,c=det(p,k); ex=m&~m0; fu=m0&~m; print('  ',a,b_,'todos',f_(m,w,c),'| nuevos',f_(ex,w,c),'| los que quita',f_(fu,w0,c0))
m,w,c=det(W1,T5>=2018); print({int(t):f"{w[m&(T5==t)].sum()}/{(m&(T5==t)).sum()}" for t in range(2018,2027)})
