import sys; sys.argv=['x','400_200000']; src=open('/tmp/n/p10.py').read(); exec(open('/tmp/n/p8.py').read().split("if __name__=='__main__'")[0])
import io as _io,contextlib
with contextlib.redirect_stdout(_io.StringIO()): exec(src)
U_=U[['fecha','ht','at','a','b']].copy(); U_['fecha']=U_.fecha.astype(GM.fecha.dtype); GM=GM.drop(columns=[c for c in('a','b') if c in GM]).merge(U_,on=['fecha','ht','at'],how='left'); s=GM.season==2027; GM.loc[s,'mh']=GM.a[s]; GM.loc[s,'ma']=GM.b[s]; q=((1/GM.mh)/(1/GM.mh+1/GM.ma)).where((1/GM.mh+1/GM.ma).between(.99,1.12)).values; y=GM.win.values
for v in('proy','real'):
    h,a=F[v]; p,_=wf((h-a).astype(float)); P,_=apila([p]); print('==',v,len(p),len(GM)); cmp('modelo vs prod',p,GM['prod'].values); cmp('casa+modelo vs casa',P,q); k=np.isfinite(P)&np.isfinite(y)
    for pm,ev in((.55,0),(.6,0),(.55,.02)):
        pp=np.r_[P[k],1-P[k]]; o=np.r_[GM.mh[k],GM.ma[k]]; w=np.r_[y[k],1-y[k]]; se=np.r_[GM.season[k],GM.season[k]]; e=(o>=1.8)&(pp>=pm)&(pp*o-1>=ev); r=np.where(w==1,o-1,-1)[e]; print(pm,ev,int(w[e].sum()),e.sum(),round(w[e].mean(),3),'prom p',pp[e].mean().round(3),'momio',o[e].mean().round(3),'ROI',r.mean().round(3),'z',z(r).round(2),{int(t):f'{int(w[e&(se==t)].sum())}/{(e&(se==t)).sum()}' for t in np.unique(se[e])})
    for t in(2025,2026,2027): cmp(f'  {t} vs casa',P,q,(GM.season==t).values); cmp(f'  {t} vs prod',p,GM['prod'].values,(GM.season==t).values)
