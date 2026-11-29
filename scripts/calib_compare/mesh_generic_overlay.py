import numpy as np, cv2, trimesh
from scipy.spatial import ConvexHull
from scipy.optimize import least_squares
D2R=np.pi/180; CX,CY=640,360
# mesh: generic SUV, CC0 Quaternius
mesh = trimesh.load(r"out/mesh_test/quaternius_suv.glb", force="mesh")
V = np.asarray(mesh.vertices, dtype=np.float64)
print("mesh verts", V.shape, "bounds", V.min(0), V.max(0))
# mesh axes: X width, Y up, Z length
mn, mx = V.min(0), V.max(0)
Wm, Hm, Lm = mx[0]-mn[0], mx[1]-mn[1], mx[2]-mn[2]
# target Fortuner 2016-2020
L, W, H = 4.795, 1.855, 1.835
# map mesh -> local car frame: X=length, Y=width, Z=height, bottom at 0
Xl = (V[:,2] - (mn[2]+mx[2])/2) * (L/Lm)
Yl = (V[:,0] - (mn[0]+mx[0])/2) * (W/Wm)
Zl = (V[:,1] - mn[1]) * (H/Hm)
LOC = np.stack([Xl,Yl,Zl],1)
print("scaled extents", LOC.max(0)-LOC.min(0))

def project(f,th,psi,h,X0,Y0,delta):
    cd,sd=np.cos(delta),np.sin(delta)
    X = X0 + LOC[:,0]*cd - LOC[:,1]*sd
    Y = Y0 + LOC[:,0]*sd + LOC[:,1]*cd
    Z = LOC[:,2]
    dx,dy,dz = X, Y, Z-h
    ct,st=np.cos(th),np.sin(th); cp,sp=np.cos(psi),np.sin(psi)
    fw=np.array([ct*cp,ct*sp,-st]); rw=np.array([sp,-cp,0.]); dw=np.cross(fw,rw)
    xc=rw[0]*dx+rw[1]*dy+rw[2]*dz; yc=dw[0]*dx+dw[1]*dy+dw[2]*dz; zc=fw[0]*dx+fw[1]*dy+fw[2]*dz
    u=CX+f*xc/zc; v=CY+f*yc/zc
    return np.stack([u,v],1), zc

def hull_bbox(uv):
    hull=ConvexHull(uv)
    pts=uv[hull.vertices]
    return pts, np.array([pts[:,0].min(), pts[:,1].min(), pts[:,0].max(), pts[:,1].max()])

f,th,psi,h = 1101.093, 11.803*D2R, 0.122*D2R, 8.220
target=np.array([404.6,525.1,518.7,645.3])
def res(p):
    X0,Y0,delta=p
    uv,zc=project(f,th,psi,h,X0,Y0,delta)
    if np.any(zc<=0): return np.ones(4)*1e3
    _,bb=hull_bbox(uv)
    return bb-target
r=least_squares(res,[20,2.0,0.0],bounds=([3,-12,-20*D2R],[100,12,20*D2R]),max_nfev=10000)
print("fit X0,Y0,delta",r.x[0],r.x[1],r.x[2]/D2R,"rms",np.sqrt(np.mean(r.fun**2)))
uv,zc=project(f,th,psi,h,*r.x)
pts,bb=hull_bbox(uv)
print("hull bbox",np.round(bb,1),"target",target)
img=cv2.imread(r"out\vehicle_id\belmera_frames\t30.png")
out=img.copy()
poly=np.round(pts).astype(np.int32)
# translucent fill
overlay=out.copy()
cv2.fillPoly(overlay,[poly],(0,180,255))
out=cv2.addWeighted(overlay,0.28,out,0.72,0)
cv2.polylines(out,[poly],True,(0,140,255),2,cv2.LINE_AA)
# draw bbox
x1,y1,x2,y2=map(int,target)
cv2.rectangle(out,(x1,y1),(x2,y2),(255,0,255),1,cv2.LINE_AA)
cv2.putText(out,"generic SUV mesh, scaled to Fortuner L/W/H",(360,470),cv2.FONT_HERSHEY_SIMPLEX,0.55,(0,0,0),3,cv2.LINE_AA)
cv2.putText(out,"generic SUV mesh, scaled to Fortuner L/W/H",(360,470),cv2.FONT_HERSHEY_SIMPLEX,0.55,(0,255,255),1,cv2.LINE_AA)
cv2.imwrite(r"out\mesh_test\suv_mesh_overlay.png",out[450:700,340:600])
print("wrote out/mesh_test/suv_mesh_overlay.png")
