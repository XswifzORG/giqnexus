import struct,sys
SZ={0:'B',1:'b',2:'H',3:'h',4:'I',5:'i',6:'f',7:'?',10:'Q',11:'q',12:'d'}
def rd(f,fmt): return struct.unpack('<'+fmt,f.read(struct.calcsize(fmt)))[0]
def rs(f): n=rd(f,'Q'); return f.read(n).decode('utf-8','replace')
def val(f,t):
    if t==8: return rs(f)
    if t==9:
        it=rd(f,'I'); n=rd(f,'Q')
        if it==8: return [rs(f) for _ in range(n)]
        fmt=SZ[it]; return list(struct.unpack('<'+fmt*n,f.read(struct.calcsize(fmt)*n)))
    return rd(f,SZ[t])
f=open(sys.argv[1],'rb'); assert f.read(4)==b'GGUF'; rd(f,'I'); rd(f,'Q'); n=rd(f,'Q')
for _ in range(n):
    k=rs(f); t=rd(f,'I'); v=val(f,t)
    if k.startswith('tokenizer') and 'chat_template' not in k:
        if isinstance(v,list): print(k, 'len',len(v), v[-5:] if k.endswith('tokens') else '')
        else: print(k,v)
