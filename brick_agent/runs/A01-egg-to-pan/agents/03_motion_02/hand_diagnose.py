import sys,numpy as np
sys.path[:0]=[r'C:\Projects\motion-gen',r'C:\Projects\motion-gen\brick_agent']
from brick_agent.agentenv.bodycheck import default
from brickenv import quat as Q
b=default(); I=b.skel.index
for n in ['handle_pregrasp+handle_grip','door50_follow']:
 a=np.load('poses/'+n+'.npz'); w,r=b.skel.fk(a['pos'],a['quat']); h=I('RightHand')
 for name,v in [('palm',b.palm['Right'][0]),('fingers',b._bone('RightHand','RightHandMiddle1'))]: print(n,name,Q.rotate(r[h],Q.rotate_inv(b.nwq[h],v)).round(3))
 f=Q.rotate(r[I('Chest')],Q.rotate_inv(b.nwq[I('Chest')],b.F)); print('chest heading',np.degrees(np.arctan2(f[0],f[2])))
