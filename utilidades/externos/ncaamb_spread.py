# -*- coding: utf-8 -*-
# Medicion de los datos externos contra la linea de la casa (29-dic-2026). No la usa produccion. Ver LEEME.md
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from evaluador import *
import sys; sys.argv=['x','ncaamb','sp']
src=open(AQUI+'basquet.py').read().replace("evaluar(l+' spread',X,FS,grupos=gr(FS))","R=evaluar(l+' spread',X.assign(sp=D.sp,mg=mg,dif=D.d_l_lim,ort=D.d_l_ort-D.d_l_r_ort,src=M_),FS)")
src=src.replace("v=(D.i>=6); D=D[v]","M_=D.game_id.isin(M[M.sp.notna()].game_id); v=(D.i>=6); D=D[v]").replace("src=M_)","src=M_[D.index],game_id=D.game_id)")
exec(src); R.to_pickle(TMP+'nc_sp.pkl')
v=v if False else None
