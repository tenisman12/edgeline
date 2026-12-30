# RAPM semanal as-of. uso: p3.py hl_dias lam
import os; os.environ['OPENBLAS_NUM_THREADS']='1'
import numpy as np,pandas as pd,sys,scipy.sparse as sp,scipy.linalg as sl,time
hl,lam=float(sys.argv[1]),float(sys.argv[2]); lamd=float(sys.argv[3]) if len(sys.argv)>3 else lam
GM=pd.read_pickle('/tmp/n/GM.pkl').set_index('gameId').fecha
ST=np.vstack([np.load(f'/tmp/n/st_{y}.npy') for y in range(2011,2028)]); g=ST[:,0].astype(int); u=np.unique(g); f=GM.reindex(u).astype('datetime64[ns]')
m=f.isna(); m11=u<2011000000; f.loc[m11]=pd.Timestamp('2010-10-07')+pd.to_timedelta(np.linspace(0,250,m11.sum()).astype(int),'D'); f=f.ffill(); wk=((f-pd.Timestamp('2010-10-04')).dt.days//7).astype(int); W=wk.reindex(g).values
ids=np.unique(ST[:,1:11].astype(int)); P=len(ids); ix=np.searchsorted(ids,ST[:,1:11].astype(int)); n=len(ST); dur=ST[:,11]; dg=np.clip(ST[:,14],-2,2).astype(int)
nc=7; D=2*P+nc     # ofensiva, defensa, [const, local, marcador -2,-1,1,2 , nada]
def filas(k):
    r=len(k); I=np.arange(r); H,A=ix[k,:5],ix[k,5:]; mapa={-2:2,-1:3,1:4,2:5,0:6}; sh=np.vectorize(mapa.get)(dg[k]); sa=np.vectorize(mapa.get)(-dg[k])
    c1=np.c_[H,P+A,np.full(r,2*P),np.full(r,2*P+1),2*P+sh]; c2=np.c_[A,P+H,np.full(r,2*P),np.full(r,2*P+6),2*P+sa]; C=np.vstack([c1,c2]); X=sp.csr_matrix((np.ones(C.size),(np.repeat(np.arange(2*r),C.shape[1]),C.ravel())),(2*r,D)); w=np.r_[dur[k],dur[k]]; y=np.r_[ST[k,12],ST[k,13]]*3600
    return (X.T@X.multiply(w[:,None]).tocsr()).tocoo(),X.T@y     # w*(xg/dur*3600)=xg*3600
A=np.zeros((D,D),np.float32); b=np.zeros(D); out=[]; vis=np.zeros(P); dd=.5**(7/hl); ls=0; orden=np.argsort(W,kind='stable'); wu,st=np.unique(W[orden],return_index=True); st=np.r_[st,n]; t0=time.time(); ant=None
for i,w in enumerate(wu):
    # rating as-of: solo semanas anteriores
    if i>=8:
        act=np.flatnonzero(vis>60*60); J=np.r_[act,P+act,2*P+np.arange(nc)]; M=A[np.ix_(J,J)].astype(np.float64); M[np.diag_indices_from(M)]+=np.r_[np.full(len(act),lam),np.full(len(act),lamd),np.full(nc,10.)]
        s=sl.cho_solve(sl.cho_factor(M,overwrite_a=True,check_finite=False),b[J],check_finite=False); out.append(pd.DataFrame(dict(w=w,p=ids[act],o=s[:len(act)],d=s[len(act):2*len(act)],vis=vis[act])))
    gap=(w-(wu[i-1] if i else w-1)); A*=dd**gap; b*=dd**gap; vis*=dd**gap
    k=orden[st[i]:st[i+1]]; a,bb=filas(k); A[a.row,a.col]+=a.data.astype(np.float32); b+=bb; np.add.at(vis,ix[k].ravel(),np.repeat(dur[k],10))
R=pd.concat(out); R.to_pickle(f'/tmp/n/rapm_{int(hl)}_{int(lam)}.pkl'); wk.to_pickle('/tmp/n/wk.pkl'); print(hl,lam,len(R),time.time()-t0,R.o.std(),R.d.std(),s[-nc:].round(2))
