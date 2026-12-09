import gzip, sys, numpy as np
fs=256000.0; N=64; CP=4; SYM=68
for pfad in sys.argv[1:]:
    bl=[]; cur=[]
    for l in gzip.open(pfad,'rt'):
        if l.startswith('#'):
            if cur: bl.append(np.array(cur)); cur=[]
            continue
        a,b=l.split()[:2]; cur.append(int(a)+1j*int(b))
    if cur: bl.append(np.array(cur))
    seen=set()
    for i,x in enumerate(bl[:6]):
        key=tuple(x[:8]); 
        if key in seen: continue
        seen.add(key)
        p=np.mean(np.abs(x)**2)
        best=None
        for off in range(SYM):
            y=x[off:off+(len(x)-off)//SYM*SYM].reshape(-1,SYM)
            c=np.sum(y[:,:CP]*np.conj(y[:,N:N+CP]))
            if best is None or abs(c)>abs(best[1]): best=(off,c)
        off,c=best
        cfo=-np.angle(c)/(2*np.pi)*fs/N
        W=2048; seg=x[:len(x)//W*W].reshape(-1,W)*np.hanning(W)
        P=np.fft.fftshift(np.mean(np.abs(np.fft.fft(seg,axis=1))**2,axis=0)); f=np.fft.fftshift(np.fft.fftfreq(W,1/fs))
        inb=np.median(P[(np.abs(f)<80e3)&(np.abs(f)>8e3)]); 
        # Kanten: Halbwertspunkte (−6 dB gegen den Bandmedian), von außen gesucht, geglättet
        k=np.ones(9)/9; Pg=np.convolve(P,k,'same')
        idx=np.where(Pg>inb*0.25)[0]
        lo,hi=f[idx[0]],f[idx[-1]]
        noise=np.median(P[np.abs(f)>112e3])
        print('%s #%d: %.1f dB, CP-Lage %d, Ablage mod 4 kHz %+.0f Hz, Kanten %+.2f … %+.2f kHz, Mitte %+.2f kHz, Band/Rand %.1f dB'%(pfad.split('/')[-1],i,10*np.log10(p),off,cfo,lo/1e3,hi/1e3,(lo+hi)/2e3,10*np.log10(inb/noise)))
