import json,csv,gzip,urllib.request as u,time,sys,os
from concurrent.futures import ThreadPoolExecutor
O=(sys.argv[1] if len(sys.argv)>1 else 'lmp')+'/'; os.makedirs(O,exist_ok=True)
def g(x):
    for k in range(4):
        try: return json.load(u.urlopen('https://statsapi.mlb.com/api/v1/'+x,timeout=60))
        except Exception: time.sleep(2+3*k)
    return {}
G=[]
for y in range(2014,2027):
    for d in g(f'schedule?sportId=17&leagueId=132&startDate={y}-10-01&endDate={y+1}-02-15').get('dates',[]):
        for x in d['games']:
            if x['status']['abstractGameState']=='Final': G.append((x['gamePk'],x['officialDate'],y))
G=list({x[0]:x for x in G}.values()); print(len(G),flush=True)
def f(x):
    pk,fe,y=x; R=[]
    for p in g(f'game/{pk}/playByPlay').get('allPlays',[]):
        m=p.get('matchup',{}); a=p['about']; q=''.join((e['details'].get('code') or '?')[0] for e in p['playEvents'] if e.get('isPitch'))
        h=next((e['hitData'] for e in reversed(p['playEvents']) if e.get('hitData')),{}); c=h.get('coordinates') or {}
        R.append([pk,fe,y,a['inning'],int(a['isTopInning']),a['atBatIndex'],(m.get('pitcher')or{}).get('id'),(m.get('batter')or{}).get('id'),(m.get('pitchHand')or{}).get('code'),(m.get('batSide')or{}).get('code'),p['result'].get('eventType'),p['result'].get('rbi'),q,h.get('trajectory'),h.get('hardness'),h.get('location'),c.get('coordX'),c.get('coordY'),(p.get('count')or{}).get('outs')])
    return R
t=time.time(); n=0
with gzip.open(O+'lmp_turnos.csv.gz','wt',newline='',encoding='utf-8') as fh, ThreadPoolExecutor(8) as ex:
    w=csv.writer(fh); w.writerow('game_id fecha season inning alta turno pitcher_id batter_id mano_p lado_b evento rbi lanzamientos trayectoria fuerza zona x y outs'.split())
    v=0
    for r in ex.map(f,G): w.writerows(r); n+=len(r); v+=not r
print(n,'turnos; juegos vacios',v,round(time.time()-t),'s')
