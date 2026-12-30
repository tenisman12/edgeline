# tramos 5v5 + tiempo por jugador
import pandas as pd,numpy as np,warnings,sys; warnings.filterwarnings('ignore')
from concurrent.futures import ProcessPoolExecutor as PE
B='/tmp/hf/NHL_%s_%d%d.parquet'
def f(y):
    T=pd.read_pickle('/tmp/n/tiros.pkl'); T=T[T.season==y+1]
    e=pd.read_parquet(B%('PBPS_GC',y,y+1),columns=['gameId','eventOwnerTeamId','isHome']).dropna().drop_duplicates(); hm=e[e.isHome.astype(bool)].groupby('gameId').eventOwnerTeamId.agg(lambda s:s.mode()[0]); aw=e[~e.isHome.astype(bool)].groupby('gameId').eventOwnerTeamId.agg(lambda s:s.mode()[0])
    R=pd.read_parquet(B%('ROSTERS',y,y+1),columns=['gameId','teamId','playerId','positionCode']); pos=R.drop_duplicates(['gameId','playerId']).set_index(['gameId','playerId']).positionCode
    s=pd.read_parquet(B%('SCS',y,y+1),columns=['gameId','teamId','playerId','startSecondsElapsedInGame','endSecondsElapsedInGame']); s.columns=['g','t','p','a','b']; s=s[(s.g//10000%100).isin([2,3])&(s.b>s.a)&(s.b<=9000)]
    s['pos']=pos.reindex(pd.MultiIndex.from_frame(s[['g','p']])).values
    out=[]; tt={k:v for k,v in T.groupby('gameId')}; nb=0; tj=[]
    for g,d in s.groupby('g'):
        if g not in tt or g not in hm.index or g not in aw.index: nb+=1; continue
        d=d[d.pos.notna()]
        if d.empty or d.p.nunique()<30: nb+=1; continue
        d=d.astype({'a':int,'b':int}); pl=d.drop_duplicates('p'); ids=pl.p.values; ix={p:i for i,p in enumerate(ids)}; N=int(d.b.max()); D=np.zeros((len(ids),N+2),np.int16)
        i=d.p.map(ix).values; np.add.at(D,(i,d.a.values),1); np.add.at(D,(i,d.b.values),-1); O=(D.cumsum(1)[:,:N]>0)
        h=pl.t.values==hm[g]; G=pl.pos.values=='G'; O1=O[h&~G]; O2=O[~h&~G]; i1=ids[h&~G]; i2=ids[~h&~G]
        n1,n2=O1.sum(0),O2.sum(0); g1,g2=O[h&G].sum(0),O[~h&G].sum(0); ok=(n1==5)&(n2==5)&(g1>=1)&(g2>=1)
        t=tt[g]; t=t[t.xg.notna()]; sec=np.clip(t.secondsElapsedInGame.values-1,0,N-1); x1=np.bincount(sec,t.xg.values*t.h.values,N); x2=np.bincount(sec,t.xg.values*~t.h.values,N); dg=np.zeros(N+1); 
        q=tt[g]; q=q[q.g==1]; np.add.at(dg,np.clip(q.secondsElapsedInGame.values,0,N),np.where(q.h,1,-1)); dg=dg.cumsum()[:N]
        ev=O[:,ok].sum(1); tot=O.sum(1); pp=np.where(h,(O&(n1>n2)&(n1<=6)&(g1>=1)).sum(1),(O&(n2>n1)&(g2>=1)).sum(1)); sh=np.where(h,(O&(n1<n2)&(g2>=1)).sum(1),(O&(n2<n1)&(g1>=1)).sum(1))
        tj.append(pd.DataFrame(dict(g=g,p=ids,h=h,G=G,ev=ev,tot=tot,pp=pp,sh=sh)))
        A=np.r_[O1,O2]; ch=np.r_[True,(A[:,1:]!=A[:,:-1]).any(0)|(ok[1:]!=ok[:-1])]; st=np.flatnonzero(ch); en=np.r_[st[1:],N]; k=ok[st]; st,en=st[k],en[k]
        if not len(st): continue
        c1,c2=np.r_[0,x1.cumsum()],np.r_[0,x2.cumsum()]; P1=np.array([i1[O1[:,a]] for a in st]); P2=np.array([i2[O2[:,a]] for a in st])
        out.append(np.c_[np.full(len(st),g),P1,P2,en-st,c1[en]-c1[st],c2[en]-c2[st],dg[st]])
    np.save(f'/tmp/n/st_{y+1}.npy',np.vstack(out)); pd.concat(tj).to_pickle(f'/tmp/n/tj_{y+1}.pkl'); gg=pd.DataFrame({'ht':hm,'at':aw}); gg.to_pickle(f'/tmp/n/gg_{y+1}.pkl'); return y+1,len(out),nb,len(np.vstack(out))
if __name__=='__main__':
    ys=[int(a) for a in sys.argv[1:]] or range(2010,2027)
    with PE(4) as ex:
        for r in ex.map(f,ys): print(r,flush=True)
