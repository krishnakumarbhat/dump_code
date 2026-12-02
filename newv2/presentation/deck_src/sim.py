import numpy as np, json
E0=1.2; SIG=0.5; N=400; TOL=0.1; HOLD=10
def gain(kind,n):
    if kind=='old': return np.full_like(n,0.0025,dtype=float)
    kf,a={'fw':(0.05,0.1),'paper':(0.15,0.05),'p2':(0.15,0.1)}[kind]
    return kf*np.exp(-a*n)+0.0025
def run(kind,sig,seed):
    rng=np.random.default_rng(seed); e=E0; tr=[]; h=0; lock=None
    g=gain(kind,np.arange(N))
    for f in range(N):
        e=(1-g[f])*e+g[f]*sig*rng.standard_normal(); tr.append(abs(e))
        h=h+1 if abs(e)<=TOL else 0
        if h>=HOLD and lock is None: lock=f+1-HOLD+1
    return np.array(tr),lock
out={}
for k in ['old','fw','paper','p2']:
    g=gain(k,np.arange(N)); theory=E0*np.cumprod(1-g)
    t0,l0=run(k,0,0)
    locks=[run(k,SIG,s)[1] for s in range(100)]
    tr=np.mean([run(k,SIG,s)[0] for s in range(100)],axis=0)
    ok=[l for l in locks if l]
    th_first=int(np.argmax(theory<=TOL))+1 if (theory<=TOL).any() else None
    out[k]=dict(theory=theory.tolist(),noisy_mean=tr.tolist(),theory_frames=th_first,
       noisy_locked=len(ok),noisy_mean_frames=float(np.mean(ok)) if ok else None,
       noisy_ci=[float(np.percentile(ok,2.5)),float(np.percentile(ok,97.5))] if ok else None,
       shrink=float(np.exp(-sum(gain(k,np.arange(10000))-0.0025))) if k!='old' else 1)
    print(k,th_first,len(ok),out[k]['noisy_mean_frames'],out[k]['noisy_ci'],round(out[k]['shrink'],3), 'final theory',round(theory[-1],3),'noisy',round(tr[-1],3))
json.dump(out,open('sim.json','w'))
