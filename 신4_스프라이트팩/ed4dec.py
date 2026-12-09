import struct,sys,os
class Bits:
    def __init__(s,d,p): s.d=d; s.p=p+2; s.f=d[p+1]; s.n=8
    def bit(s):
        if s.n==0:
            s.f=s.d[s.p]|(s.d[s.p+1]<<8); s.p+=2; s.n=16
        b=s.f&1; s.f>>=1; s.n-=1; return b
    def bits(s,k):
        v=0
        for _ in range(k): v=(v<<1)|s.bit()
        return v
    def byte(s):
        b=s.d[s.p]; s.p+=1; return b
def decA(d,p,out):
    b=Bits(d,p)
    while True:
        if not b.bit():
            out.append(b.byte()); continue
        if not b.bit():
            off=b.byte()
        else:
            off=(b.bits(5)<<8)|b.byte()
            if off==0: return b.p
            if off==1:
                if not b.bit(): n=b.bits(4)
                else: n=(b.bits(4)<<8)|b.byte()
                v=b.byte(); out.extend([v]*(n+0xe)); continue
        if b.bit(): L=2
        elif b.bit(): L=3
        elif b.bit(): L=4
        elif b.bit(): L=5
        elif not b.bit(): L=b.byte()+0xe
        else: L=b.bits(3)+6
        s=len(out)-off
        for k in range(L): out.append(out[s+k])
def decB(d,p,size,out):
    i=p; bx=2
    while bx!=size:
        a=d[i]; i+=1; bx+=1
        if a&0x80:
            off=((a&0x1f)<<8)|d[i]; i+=1; bx+=1; L=((a>>5)&3)+4
            if bx!=size:
                while (d[i]&0xe0)==0x60:
                    L+=d[i]&0x1f; i+=1; bx+=1
            s=len(out)-off
            for k in range(L): out.append(out[s+k])
        elif a&0x40:
            if a&0x10:
                n=((a&0xf)<<8)+d[i]+4; v=d[i+1]; i+=2; bx+=2
            else:
                n=(a&0xf)+4; v=d[i]; i+=1; bx+=1
            out.extend([v]*n)
        else:
            n=a&0x1f
            if a&0x20:
                n=(n<<8)+d[i]; i+=1; bx+=n+1
            else: bx+=n
            out.extend(d[i:i+n]); i+=n
    return i
def entry(d,p):
    out=bytearray()
    while True:
        size=struct.unpack_from('<H',d,p)[0]; c=p+2
        if d[c]==0: e=decA(d,c,out)
        else: e=decB(d,c,size,out)
        p=c+size-1
        if d[e]==0: break
    return bytes(out)
if __name__=='__main__':
    d=open(sys.argv[1],'rb').read(); od=sys.argv[2]; os.makedirs(od,exist_ok=True)
    n=struct.unpack_from('<I',d,8)[0]; offs=struct.unpack_from('<%dI'%(n+1),d,16)
    ok=bad=0
    for i in range(n):
        if offs[i+1]<=offs[i]: continue
        try:
            o=entry(d,offs[i]); open(os.path.join(od,'%03d.bin'%i),'wb').write(o); ok+=1
        except Exception as ex:
            bad+=1; print('fail',i,repr(ex))
    print('ok',ok,'bad',bad)
