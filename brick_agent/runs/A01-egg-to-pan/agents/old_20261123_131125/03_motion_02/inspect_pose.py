import sys,json,numpy as np
sys.path.insert(0,r'C:\Projects\motion-gen\brick_agent')
from agentenv.bodycheck import default
from brickenv import quat as Q
bc=default()
for n in ['task2_rest','task2_handle_side+task2_side_grip','task2_pull50_final','task2_pull50_seed']:
 d=np.load('poses/'+n+'.npz');p,q=d['pos'],d['quat'];wp,wq=bc.skel.fk(p,q)
 hf=Q.rotate(wq[0],bc.hips_F)
 ci=bc.skel.index('Chest');cf=Q.rotate(wq[ci],Q.rotate_inv(bc.nwq[ci],bc.F))
 print(n,'hips',np.round(wp[0],3),'yaw',np.degrees(np.arctan2(hf[0],hf[2])),'chest',np.degrees(np.arctan2(cf[0],cf[2])), 'rshoulder',np.round(wp[bc.skel.index('RightArm')],3),'relbow',np.round(wp[bc.skel.index('RightForeArm')],3))
