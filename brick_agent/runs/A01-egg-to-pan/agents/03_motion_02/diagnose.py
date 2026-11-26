import sys, numpy as np
sys.path.insert(0, r'C:\Projects\motion-gen')
sys.path.insert(0, r'C:\Projects\motion-gen\brick_agent')
from brick_agent.agentenv.bodycheck import default
from brickenv import quat as Q
b=default(); I=b.skel.index
for n in ['handle_pregrasp+handle_grip','door_at_30','door_at_50_balanced','door50_turn','door50_roomside','door50_lean_clear']:
 a=np.load('poses/'+n+'.npz'); p,q=a['pos'],a['quat']; w,r=b.skel.fk(p,q)
 f=Q.rotate(r[0],b.hips_F); cf=Q.rotate(r[I('Chest')],Q.rotate_inv(b.nwq[I('Chest')],b.F))
 print(n,'hips',p[0].round(3),'yaw',round(np.degrees(np.arctan2(f[0],f[2])),1),'chest',round(np.degrees(np.arctan2(cf[0],cf[2])),1))
 for j in ['RightArm','RightForeArm','RightHand','LeftFoot','RightFoot']: print(j,w[I(j)].round(3))


