import numpy as np, trimesh, cv2
from scipy.spatial import ConvexHull
from scipy.optimize import least_squares
D2R=np.pi/180; CX,CY=640,360

# Fortuner 2016-2020 specs
L, W, H = 4.795, 1.855, 1.835
WB = 2.745
TRACK_F, TRACK_R = 1.540, 1.555
OH_F, OH_R = 0.990, 1.060
WHEEL_R = 0.38
WHEEL_W = 0.25
GROUND_CLEAR = 0.225

# coordinate: X forward from rear axle, Y width, Z up
# body box from X=-OH_R to X=WB+OH_F, Z=GROUND_CLEAR..H, Y=+-W/2
body_len = WB + OH_F + OH_R
body_center_x = (-OH_R + WB + OH_F)/2
body = trimesh.creation.box(extents=[body_len, W, H-GROUND_CLEAR])
body.apply_translation([body_center_x, 0, GROUND_CLEAR + (H-GROUND_CLEAR)/2])

parts=[body]
for x, track in [(0.0, TRACK_R), (WB, TRACK_F)]:
    for y in (-track/2, track/2):
        cyl = trimesh.creation.cylinder(radius=WHEEL_R, height=WHEEL_W, sections=24)
        # cylinder axis is Z by default; rotate to Y
        cyl.apply_transform(trimesh.transformations.rotation_matrix(np.pi/2, [1,0,0]))
        cyl.apply_translation([x, y, WHEEL_R])
        parts.append(cyl)

mesh = trimesh.util.concatenate(parts)
mesh.export(r"out\mesh_test\fortuner_parametric.glb")
print("mesh verts", len(mesh.vertices), "bounds", mesh.bounds.tolist())

V = np.asarray(mesh.vertices, dtype=np.float64)

def project(f,th,psi,h,X0,Y0,delta):
    cd,sd=np.cos(delta),np.sin(delta)
    X = X0 + V[:,0]*cd - V[:,1]*sd
    Y = Y0 + V[:,0]*sd + V[:,1]*cd
    Z = V[:,2]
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
r=least_squares(res,[20,3.0,0.0],bounds=([3,-12,-20*D2R],[100,12,20*D2R]),max_nfev=10000)
print("fit X0,Y0,delta",round(r.x[0],2),round(r.x[1],2),round(r.x[2]/D2R,2),"rms",round(np.sqrt(np.mean(r.fun**2)),2))
uv,zc=project(f,th,psi,h,*r.x)
pts,bb=hull_bbox(uv)
print("hull bbox",np.round(bb,1),"target",target)

img=cv2.imread(r"out\vehicle_id\belmera_frames\t30.png")
out=img.copy()
poly=np.round(pts).astype(np.int32)
overlay=out.copy()
cv2.fillPoly(overlay,[poly],(0,180,255))
out=cv2.addWeighted(overlay,0.25,out,0.75,0)
cv2.polylines(out,[poly],True,(0,140,255),2,cv2.LINE_AA)
x1,y1,x2,y2=map(int,target)
cv2.rectangle(out,(x1,y1),(x2,y2),(255,0,255),1,cv2.LINE_AA)
cv2.putText(out,"parametric box+wheel mesh (Fortuner dims)",(355,470),cv2.FONT_HERSHEY_SIMPLEX,0.5,(0,0,0),3,cv2.LINE_AA)
cv2.putText(out,"parametric box+wheel mesh (Fortuner dims)",(355,470),cv2.FONT_HERSHEY_SIMPLEX,0.5,(0,255,255),1,cv2.LINE_AA)
cv2.imwrite(r"out\mesh_test\parametric_overlay.png",out[450:700,340:600])
print("wrote out/mesh_test/parametric_overlay.png")
