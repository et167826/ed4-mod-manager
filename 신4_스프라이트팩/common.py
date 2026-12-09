import sys,os,struct,json
sys.path.insert(0,r'D:\영웅전설 관련\도구\구4_도구')
sys.path.insert(0,r'D:\영웅전설 관련\도구\ED4_도구')
import ed4lib, ed4dec
from ed4_extract import tile_px, pal_brg
from PIL import Image
V=r'D:\영웅전설 관련\게임\백업\ED4_230725_원본_20261205\ED4'
LIB4=r'D:\두기런처\Games\ED4_XP\LIB'
FN=['DATA_%s'%c for c in 'ABCDEFGHIJ']+['DATA10','DATA11','DATA12','DATA13']
PAL=pal_brg()
_arch={}
def old_rec(name):
    f,i=name.split('#'); f=f if f.startswith('DATA1') else 'DATA_'+f
    if f not in _arch: _arch[f]=ed4lib.parse_archive(os.path.join(V,f+'.DAT'))
    x=_arch[f][int(i)]
    try: return ed4lib.decomp_record(x)
    except Exception: return x
def old_tiles(name):
    d=old_rec(name); return [tile_px(d,k*128) for k in range(len(d)//128)]
def old_tile_img(px):
    im=Image.new('RGBA',(16,16),(0,0,0,0))
    for i,v in enumerate(px):
        if v!=15: im.putpixel((i%16,i//16),tuple(PAL[v*3:v*3+3])+(255,))
    return im
_a4={}
def ent4(arc,i):
    if arc not in _a4:
        d=open(os.path.join(LIB4,arc),'rb').read()
        n=struct.unpack_from('<I',d,8)[0]; _a4[arc]=(d,struct.unpack_from('<%dI'%(n+1),d,16))
    d,offs=_a4[arc]
    if i>=len(offs)-1 or offs[i+1]<=offs[i]: return None
    return ed4dec.entry(d,offs[i])
ARC4={0:'COMMON.DAT',2:'BATTLE.DAT',5:'CHR.DAT',7:'EFFECT.DAT',8:'SYSTEM.DAT',15:'MAP.DAT'}
def res4(r):
    return ent4(ARC4[r>>12],r&0xfff)
def rgb(v,a=255):
    return ((v>>10)&31)*255//31,((v>>5)&31)*255//31,(v&31)*255//31,a
CHIP=832
def chips4(b):
    out=[]
    for c in range(len(b)//CHIP):
        im=Image.new('RGBA',(16,16),(0,0,0,0)); px=im.load()
        for r in range(16):
            p=c*CHIP+r*36
            m=struct.unpack_from('<H',b,p)[0]
            v=struct.unpack_from('<16H',b,p+4)
            for i in range(16):
                if not (m>>(15-i))&1: px[i,r]=rgb(v[i])
        out.append(im)
    return out
def frame4(tab,f,ch,base=0):
    im=Image.new('RGBA',(64,64),(0,0,0,0))
    for k,v in enumerate(tab[f*16:(f+1)*16]):
        if v!=0xffff and base+v<len(ch):
            im.alpha_composite(ch[base+v],((k//4)*16,(3-k%4)*16))
    return im
def table4(r):
    b=res4(r); return struct.unpack('<%dH'%(len(b)//2),b)
import numpy as np
def chips4_np(b):
    n=len(b)//CHIP
    a=np.frombuffer(b[:n*CHIP],dtype='<u2').reshape(n,CHIP//2)[:,:16*18].reshape(n,16,18)
    m=a[:,:,0]; px=a[:,:,2:18].astype(np.int32)
    bits=((m[:,:,None]>>(15-np.arange(16)))&1)
    out=np.zeros((n,16,16,4),np.uint8)
    out[...,0]=((px>>10)&31)*255//31; out[...,1]=((px>>5)&31)*255//31; out[...,2]=(px&31)*255//31
    out[...,3]=np.where(bits==1,0,255)
    return out
def old_np(name):
    d=old_rec(name); n=len(d)//128
    out=np.zeros((n,16,16,4),np.uint8)
    P=np.array(list(PAL[:48]),np.uint8).reshape(-1,3)
    for k in range(n):
        px=np.frombuffer(tile_px(d,k*128),np.uint8).reshape(16,16)
        out[k,...,:3]=P[np.minimum(px,15)]
        out[k,...,3]=np.where(px==15,0,255)
    return out
def np_img(a):
    return Image.fromarray(a,'RGBA')
def small(a,s=4):
    """(n,16,16,4) -> (n,16/s,16/s,4) mean, colour premultiplied by alpha"""
    n=a.shape[0]; f=a.astype(np.float32)
    al=f[...,3:4]/255.
    c=np.concatenate([f[...,:3]*al,f[...,3:4]],-1)
    return c.reshape(n,16//s,s,16//s,s,4).mean((2,4))
