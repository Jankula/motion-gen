import sys,json,numpy as np
sys.path.insert(0,r'C:\Projects\motion-gen\brick_agent')
from agentenv.bodycheck import default
from agentenv.world import standing_pose
bc=default()
for name in ['rest','stand']:
 if name=='rest':
  d=np.load('poses/task2_rest.npz');p,q=d['pos'],d['quat']
 else:p,q=standing_pose()
 wp,wq=bc.skel.fk(p,q)
 out={}
 for s in ['Left','Right']:
  v=wp[bc.skel.index(s+'ToeBase')]-wp[bc.skel.index(s+'Foot')]
  out[s]=float(np.degrees(np.arctan2(v[0],v[2])))
 print(name,json.dumps(out))
