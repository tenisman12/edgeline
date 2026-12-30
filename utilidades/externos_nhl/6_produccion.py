# produccion reproducida como-de en datos/hockey.csv
import os,sys,json; os.environ['EDGELINE_BASE']='/home/user/edgeline/trabajo/datos'
sys.path.insert(0,'/home/user/edgeline'); sys.path.insert(0,'/home/user/edgeline/utilidades')
import motor_goles as U; from nucleo import motor_goles as MG
G=MG.juegos('NHL'); P=U.produccion('NHL',G); json.dump({g['gp']:dict(P[g['gp']],res_capa=None,f=g['f'],y=int(g['gh']>g['ga']),tot=g['gh']+g['ga']) for g in G if g['gp'] in P},open('/tmp/n/prod.json','w')); print(len(P))
