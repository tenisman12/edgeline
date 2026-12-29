import sys
import json,csv,urllib.request as u,time
from concurrent.futures import ThreadPoolExecutor
O=(sys.argv[1] if len(sys.argv)>1 else 'lmp')+'/'; import os; os.makedirs(O,exist_ok=True)
def g(x):
    for k in range(4):
        try: return json.load(u.urlopen('https://statsapi.mlb.com/api/v1/'+x,timeout=90))
        except Exception as e: time.sleep(2+3*k)
    return {}
def f(a):
    gr,sp,y=a; R=[]; off=0
    while 1:
        s=(g(f'stats?stats=season&group={gr}&sportId={sp}&season={y}&playerPool=ALL&limit=2000&offset={off}&gameType=R').get('stats') or [{}])[0]; q=s.get('splits',[])
        for z in q: R.append({'grupo':gr,'sportId':sp,'season':y,'player_id':z['player']['id'],'jugador':z['player'].get('fullName'),'liga':(z.get('league')or{}).get('name'),**{k:v for k,v in z['stat'].items() if not isinstance(v,(dict,list))}})
        off+=len(q)
        if not q or off>=s.get('totalSplits',0): return R
T=[(gr,sp,y) for gr in('pitching','hitting') for sp in(1,11,12,13,14,16,23,31,32) for y in range(2013,2027)]
t=time.time()
with ThreadPoolExecutor(6) as ex: A=list(ex.map(f,T))
for gr in('pitching','hitting'):
    R=[r for a,q in zip(T,A) if a[0]==gr for r in q]; K=list(dict.fromkeys(k for r in R for k in r))
    w=csv.DictWriter(open(O+f'verano_{gr}.csv','w',newline='',encoding='utf-8'),K); w.writeheader(); w.writerows(R); print(gr,len(R))
print({a[1:]:len(q) for a,q in zip(T,A) if a[0]=='pitching' and a[1] in(1,11,23,31)}, round(time.time()-t))
