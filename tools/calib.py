import sys; sys.path.insert(0,'tools'); import json,math,outlook as K,statistics as st; from build import load; from multiprocessing import Pool; from collections import defaultdict
def init():
    global Q,DS; Q=load('quote','twse'); DS=sorted(Q)
def one(cs):
    out=[];tr=[]
    for c in cs:
        k=[(d,)+tuple(Q[d][c][1:6]) for d in DS if d>='20230701' and c in Q[d]]; n=len(k)
        for i in range(130+hash(c)%7 if 0 else 130+int(c[:4])%7,n-10,7):
            w=[x[1:] for x in k[i-250 if i>=250 else 0:i+1]]
            if any(x[4]<=0 for x in w[-20:]) or st.mean(x[3]*x[4] for x in w[-20:])<2e4: continue
            f=[x[1:] for x in k[i+1:i+11]]; cc=[w[-1][3]]+[x[3] for x in f]; z=[x[3] for x in w[-130:]]
            if any(abs(b/a-1)>.105 for a,b in zip(cc,cc[1:])) or any(abs(b/a-1)>.105 for a,b in zip(z,z[1:])): continue
            x=K.levels(w); t,s=x['T'][0][0],x['S'][0][0]; r=2
            for o,h,l,cl,v in f:
                if l<=s: r=1;break
                if h>=t: r=0;break
            C=[y[3] for y in w]; dd=K.deduct(C,20); m0=st.mean(C[-20:]); C2=(C+[y[3] for y in f[:5]])[-20:]
            tn=[e for _,e,_,_ in K.turn([y[1] for y in w],[y[2] for y in w])]; H5=[y[1] for y in w[-6:]]+[y[1] for y in f[:5]]; L5=[y[2] for y in w[-6:]]+[y[2] for y in f[:5]]
            piv=H5[5]==max(H5) or L5[5]==min(L5)
            out.append((k[i][0],x['tw'],x['a'],x['b'],r,math.log(f[-1][3]/x['p'])/x['z'],f[-1][3]/x['p']-1,t/x['p']-1,s/x['p']-1,x['p']>dd,st.mean(C2)>m0,tn,piv,x))
    return out
def table(R):
    n=defaultdict(lambda:[0,0,0])
    for x in R:
        a,b=K.bucket(x[2]),K.bucket(x[3]); n[f'{x[1]}{a}{b}'][x[4]]+=1; n[f'-{a}{b}'][x[4]]+=1; n['all'][x[4]]+=1
    od={}
    A=n['all']; N=sum(A); sm=lambda v,g:[(v[j]+100*g[j]/sum(g))/(sum(v)+100) for j in range(3)]
    for k,v in n.items():
        q=[y/N for y in A] if k=='all' else sm(v,A) if k[0]=='-' else sm(v,sm(n['-'+k[1:]],A)); od[k]=[round(y*100) for y in q]+[sum(v)]
    qs=lambda y:[y[int(len(y)*.15)],y[int(len(y)*.5)],y[int(len(y)*.85)]]
    return {'odds':od,'band':[[round(v,3) for v in qs(sorted(x[5] for x in R if x[1]==t))] for t in range(3)],'n':len(R)}
if __name__=='__main__':
    init(); cs=[c for c in Q[DS[-1]]]; 
    with Pool(8,init) as p: R=sum(p.imap_unordered(one,[cs[i::48] for i in range(48)]),[])
    tr=[x for x in R if x[0]<'20251215']; te=[x for x in R if x[0]>='20260101']; print('樣本',len(tr),len(te))
    K.TAB=table(tr); g=defaultdict(list)
    for x in te:
        o=K.TAB['odds'].get(f'{x[1]}{K.bucket(x[2])}{K.bucket(x[3])}') or K.TAB['odds'].get(f'-{K.bucket(x[2])}{K.bucket(x[3])}')
        if o: g[min(o[0]//10,8)].append((o[0],x[4]==0,o[1],x[4]==1,x))
    print('2026 檢驗（表只用 2025 以前）：預測先到上方 → 實際')
    for k in sorted(g): v=g[k]; print(f'  {k*10}%級 n={len(v)} 上 {st.mean(y[0] for y in v):.0f}→{100*st.mean(y[1] for y in v):.0f}  下 {st.mean(y[2] for y in v):.0f}→{100*st.mean(y[3] for y in v):.0f}')
    q=K.TAB['band']; print('區間涵蓋（應70%）',[round(100*st.mean(q[t][0]<=x[5]<=q[t][2] for x in te if x[1]==t)) for t in range(3)],q)
    for nm,S in (('訓練',tr),('2026',te)):
        print(nm,'10日報酬 弱/中/強',[round(100*st.mean(x[6] for x in S if x[1]==t),2) for t in range(3)],'| 現價>月線扣抵→5日後月線上揚',round(100*st.mean(x[10] for x in S if x[9])),'%；現價<扣抵→月線下彎',round(100*st.mean(not x[10] for x in S if not x[9])),'%')
        A=[x[12] for x in S if any(min(abs(e-t) for t in K.TURN)<=0 for e in x[11])]; B=[x[12] for x in S if x[11] and not any(min(abs(e-t) for t in K.TURN)<=1 for e in x[11])]
        print('   轉折日當天是短線高低點的機率',round(100*st.mean(A),1),'% 其他日子',round(100*st.mean(B),1),'%',len(A),len(B))
        for t in (True,False):
            v=[(x[7] if x[4]==0 else x[8] if x[4]==1 else x[6])-.006 for x in S if K.odds(x[13]) and K.buyable(x[13])==t]; print('    可進場' if t else '    其他',len(v),'平均每筆（扣 0.6% 成本）',round(100*st.mean(v),2),'% 勝率',round(100*st.mean(y>0 for y in v)),'%')
        u=defaultdict(list)
        for x in S:
            if K.odds(x[13]) and K.buyable(x[13]): u[x[0][:4]+'Q'+str((int(x[0][4:6])+2)//3)].append((x[7] if x[4]==0 else x[8] if x[4]==1 else x[6])-.006)
        print('    可進場逐季',{q:round(100*st.mean(v),1) for q,v in sorted(u.items())})
    T=table([x for x in R]); json.dump(T,open('tools/outlook_table.json','w'),ensure_ascii=False,separators=(',',':'))
