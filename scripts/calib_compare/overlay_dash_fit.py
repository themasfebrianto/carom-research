import cv2, json, math, argparse
from pathlib import Path

def proj(p,X,Y,CX,CY):
    f=p['f']; th=math.radians(p['pitch_deg']); psi=math.radians(p['yaw_deg']); h=p['h_m']
    cp,sp,cw,sw=math.cos(th),math.sin(th),math.cos(psi),math.sin(psi)
    fw=[cp*cw,cp*sw,-sp]; rw=[sw,-cw,0]
    dw=[fw[1]*rw[2]-fw[2]*rw[1], fw[2]*rw[0]-fw[0]*rw[2], fw[0]*rw[1]-fw[1]*rw[0]]
    dx,dy,dz=X,Y,-h
    xc=rw[0]*dx+rw[1]*dy+rw[2]*dz
    yc=dw[0]*dx+dw[1]*dy+dw[2]*dz
    zc=fw[0]*dx+fw[1]*dy+fw[2]*dz
    return (CX+f*xc/zc, CY+f*yc/zc), zc

ap=argparse.ArgumentParser()
ap.add_argument('--image',required=True); ap.add_argument('--fit',required=True); ap.add_argument('--dashes',required=True)
ap.add_argument('--solid',default=None); ap.add_argument('--out',required=True)
a=ap.parse_args()
img=cv2.imread(a.image); h,w=img.shape[:2]; CX,CY=w/2,h/2
fit=json.load(open(a.fit)); dashes=json.load(open(a.dashes))
solid=json.load(open(a.solid)) if a.solid else []
W=fit['anchor_w_m']; P=fit['period_m']; D=fit['dash_length_m']; Y0=fit['Y0_m']; Xp=fit['Xp_m']
cols=[(0,255,0),(0,200,255),(255,200,0),(255,0,255)]
for d in dashes:
    lane=int(d['lane']); row=int(d['row']); Y=Y0-lane*W; Xn=Xp+row*P
    q1,z1=proj(fit,Xn,Y,CX,CY); q2,z2=proj(fit,Xn+D,Y,CX,CY)
    if z1>0 and z2>0:
        cv2.line(img,(int(q1[0]),int(q1[1])),(int(q2[0]),int(q2[1])),cols[lane%len(cols)],2)
        cv2.circle(img,(int(d['u']),int(d['yFar'])),3,(0,0,255),-1)
        cv2.circle(img,(int(d['u']),int(d['yNear'])),3,(0,0,255),-1)
        cv2.putText(img,f"{lane}/{row}",(int(q1[0])+4,int(q1[1])-4),cv2.FONT_HERSHEY_SIMPLEX,0.45,cols[lane%len(cols)],1,cv2.LINE_AA)
if solid:
    Ys=Y0+fit.get('solid_offset_lanes',-1)*W
    q1,_=proj(fit,10,Ys,CX,CY); q2,_=proj(fit,100,Ys,CX,CY)
    cv2.line(img,(int(q1[0]),int(q1[1])),(int(q2[0]),int(q2[1])),(255,128,0),2)
    for p in solid:
        cv2.circle(img,(int(p['u']),int(p['v'])),2,(0,0,255),-1)
txt=f"f={fit['f']:.1f}px pitch={fit['pitch_deg']:.2f} yaw={fit['yaw_deg']:.2f} h={fit['h_m']:.2f}m RMS={fit['rms_px']:.2f}px"
cv2.rectangle(img,(0,0),(w-1,30),(0,0,0),-1)
cv2.putText(img,txt,(8,21),cv2.FONT_HERSHEY_SIMPLEX,0.6,(255,255,255),1,cv2.LINE_AA)
Path(a.out).parent.mkdir(parents=True,exist_ok=True)
cv2.imwrite(a.out,img)
print('wrote',a.out)
