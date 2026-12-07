"""Copy a GGUF file, replacing the text of one token id (header rewrite, data copied verbatim)."""
import struct, sys, shutil
src, dst, tid, newtext = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
SZ={0:'B',1:'b',2:'H',3:'h',4:'I',5:'i',6:'f',7:'?',10:'Q',11:'q',12:'d'}
f=open(src,'rb')
def rd(fmt): return struct.unpack('<'+fmt,f.read(struct.calcsize(fmt)))[0]
def rs(): n=rd('Q'); return f.read(n)
out=bytearray()
def w(fmt,v): out.extend(struct.pack('<'+fmt,v))
def ws(b): w('Q',len(b)); out.extend(b)
assert f.read(4)==b'GGUF'; out.extend(b'GGUF')
ver=rd('I'); w('I',ver); nt=rd('Q'); w('Q',nt); nkv=rd('Q'); w('Q',nkv)
align=32
for _ in range(nkv):
    k=rs(); ws(k); t=rd('I'); w('I',t)
    if t==8: ws(rs())
    elif t==9:
        it=rd('I'); n=rd('Q'); w('I',it); w('Q',n)
        if it==8:
            for i in range(n):
                s=rs()
                if k==b'tokenizer.ggml.tokens' and i==tid:
                    print('replace', s, '->', newtext); s=newtext.encode()
                ws(s)
        else:
            sz=struct.calcsize(SZ[it])*n; out.extend(f.read(sz))
    else:
        v=rd(SZ[t]); w(SZ[t],v)
        if k==b'general.alignment': align=v
for _ in range(nt):
    ws(rs()); nd=rd('I'); w('I',nd)
    for _ in range(nd): w('Q',rd('Q'))
    w('I',rd('I')); w('Q',rd('Q'))
pos=f.tell(); data_start=(pos+align-1)//align*align
out.extend(b'\0'*((-len(out))%align))
f.seek(data_start)
with open(dst,'wb') as g:
    g.write(out); shutil.copyfileobj(f,g,16<<20)
print('ok', dst)
