import sys,json,numpy as np
sys.path.insert(0,r'C:\Projects\motion-gen\brick_agent')
from agentenv.bodycheck import default
bc=default()
p=np.load('poses/task2_rest.npz')
wp,wq=bc.skel.fk(p['pos'],p['quat'])
print(json.dumps({s:wp[bc.skel.index(s+'Foot')].tolist() for s in ['Left','Right']}))
