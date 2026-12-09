import re,sys
p=sys.argv[1]; nmax=int(sys.argv[2]) if len(sys.argv)>2 else 12
L=open(p,errors='replace').read().splitlines()
st=max([i for i,l in enumerate(L) if 'Started' in l] or [0])
n=0; tap=0
for l in L[st:]:
    if l.startswith('[UE] C1 MAC') or l.startswith('[BS] C1 MAC'): continue
    if 'could not write to TAP' in l: tap+=1; continue
    m=re.match(r'\[(UE|BS)\] NG (\d+) s: (.*)',l)
    if m:
        n+=1
        if n>nmax: continue
        t=m.group(3)
        if m.group(1)=='UE':
            f=[re.search(r,t) for r in (r'^[^;]*',r'Worte DL \+\d+ \([^)]*\), UL \+\d+ \([^)]*\)',r'DL gut/falsch/verloren je Stufe [^;]*',r'UL gesendet je Stufe [^;,]*',r'SREF (SNR [-\d.]+ dB|keine Messwerte)',r'Ablage [-+\d]+ Hz',r'NG_KTX[^;]*',r'RA \+\d+[^;]*',r'Rahmensprünge \d+',r'CNT_LATE \+\d+')]
        else:
            f=[re.search(r,t) for r in (r'^[^;]*',r'Worte DL \+\d+ \([^)]*\), UL \+\d+ \([^)]*\)',r'DL-Blöcke je Stufe [^;]*',r'UL gut/falsch/verloren je Stufe [^;]*',r'CNT_LATE \+\d+',r'UL SNR [-\d.]+ dB',r'Ablage [-+\d]+ Hz \([^)]*\)',r'tau [-+\d.]+/8 \([^)]*\)',r'Plan µs[^;]*',r'RA \+\d+[^;]*')]
        print(' %3s s:'%m.group(2),' | '.join(x.group(0) for x in f if x)[:400])
    else: print(l[:240])
if tap: print('(%d Zeilen "could not write to TAP device" ausgelassen)'%tap)
