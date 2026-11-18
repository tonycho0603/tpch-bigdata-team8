import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
import csv,os,statistics as st,collections as c
from agg import agg, rows
fm.fontManager.addfont('/System/Library/Fonts/AppleSDGothicNeo.ttc')
plt.rcParams.update({'font.family':'Apple SD Gothic Neo','axes.unicode_minus':False,'font.size':10,
  'axes.edgecolor':'#c9c8c3','axes.labelcolor':'#52514e','xtick.color':'#52514e','ytick.color':'#52514e',
  'axes.spines.top':False,'axes.spines.right':False,'axes.grid':True,'grid.color':'#ebeae6','grid.linewidth':0.8,
  'figure.facecolor':'#fcfcfb','axes.facecolor':'#fcfcfb','savefig.facecolor':'#fcfcfb','axes.titlesize':11,'axes.titleweight':'bold','axes.axisbelow':True})
from matplotlib.ticker import FuncFormatter
PLAIN=FuncFormatter(lambda v,p: f'{v:g}')
COL={'text':'#2a78d6','parquet':'#eb6834','bucketed':'#1baf7a'}
MK={'text':'o','parquet':'s','bucketed':'^'}
LAY=['text','parquet','bucketed']; Q=['q1','q5','q18']; SF=[1,10,30,100]
S=agg('scale')
def g(sf,l,q,f='sec',cores='16',d=S): return d[(sf,l,q,cores)][f]
def save(fig,name): fig.savefig(f'charts/{name}.png',dpi=130,bbox_inches='tight'); plt.close(fig)

# 1. SF scaling
fig,ax=plt.subplots(1,3,figsize=(10,3.4),sharey=True)
for a,q in zip(ax,Q):
    for l in LAY:
        ys=[g(s,l,q) for s in SF]
        a.plot(SF,ys,color=COL[l],marker=MK[l],lw=2,ms=6,label=l)
        a.annotate(f'{ys[-1]:.0f}s',(100,ys[-1]),xytext=(5,0),textcoords='offset points',va='center',fontsize=8.5,color='#0b0b0b')
    a.set_xscale('log');a.set_yscale('log');a.yaxis.set_major_formatter(PLAIN);a.set_xticks(SF);a.set_xticklabels(SF);a.set_title(q.upper());a.set_xlabel('Scale Factor')
    a.set_xlim(0.7,220)
ax[0].set_ylabel('실행 시간 (초, log)')
ax[0].legend(frameon=False,loc='upper left')
fig.suptitle('그림 1. SF 증가에 따른 실행 시간 (32g, 16코어, run 2–5 중앙값)',x=0.01,ha='left',fontsize=11,y=1.03)
save(fig,'f1_scaling')

# 2. SF100 runtime bars + speedup
import numpy as np
fig,ax=plt.subplots(figsize=(8,3.2)); x=np.arange(3); w=0.26
for i,l in enumerate(LAY):
    v=[g(100,l,q) for q in Q]
    b=ax.bar(x+(i-1)*w,v,w-0.02,color=COL[l],label=l)
    for xi,vi,q in zip(x+(i-1)*w,v,Q):
        t=f'{vi:.0f}s' if l=='text' else f'{vi:.0f}s\n(×{g(100,"text",q)/vi:.1f})'
        ax.text(xi,vi+2,t,ha='center',va='bottom',fontsize=8.5)
ax.set_xticks(x);ax.set_xticklabels([q.upper() for q in Q]);ax.set_ylabel('실행 시간 (초)');ax.set_ylim(0,145)
ax.legend(frameon=False,ncol=3,loc='upper left');ax.grid(axis='x',visible=False)
ax.set_title('그림 2. SF100 실행 시간과 text 대비 속도 향상',loc='left')
save(fig,'f2_sf100')

# 3. shuffle by SF (Q5, Q18)
fig,ax=plt.subplots(1,2,figsize=(9,3.3),sharey=True)
for a,q in zip(ax,['q5','q18']):
    for l in ['parquet','bucketed']:
        sfs=[s for s in SF if g(s,l,q,'shufMB')>1]
        ys=[g(s,l,q,'shufMB')/1024 for s in sfs]
        a.plot(sfs,ys,color=COL[l],marker=MK[l],lw=2,ms=6,label=l)
        for s,y in zip(sfs,ys): a.annotate(f'{y:.2f}' if y<1 else f'{y:.1f}',(s,y),xytext=(0,7),textcoords='offset points',ha='center',fontsize=8)
    a.set_xscale('log');a.set_yscale('log');a.yaxis.set_major_formatter(PLAIN);a.set_xticks(SF);a.set_xticklabels(SF);a.set_title(q.upper());a.set_xlabel('Scale Factor')
[a.text(1,0.03,'bucketed SF1 = 0',fontsize=8.5,color='#52514e') for a in ax];ax[0].set_ylabel('셔플 쓰기 (GB, log)');ax[0].legend(frameon=False,loc='upper left')
fig.suptitle('그림 3. 셔플량: parquet vs bucketed (text는 parquet과 거의 같음)',x=0.01,ha='left',fontsize=11,y=1.03)
save(fig,'f3_shuffle')

# 4. data read at SF100
fig,ax=plt.subplots(figsize=(8,3.0))
for i,l in enumerate(LAY):
    v=[g(100,l,q,'inGB') for q in Q]
    ax.bar(x+(i-1)*w,v,w-0.02,color=COL[l],label=l)
    for xi,vi in zip(x+(i-1)*w,v): ax.text(xi,vi+2,f'{vi:.0f}' if vi>=10 else f'{vi:.1f}',ha='center',va='bottom',fontsize=8.5)
ax.set_xticks(x);ax.set_xticklabels([q.upper() for q in Q]);ax.set_ylabel('읽은 데이터 (GB)');ax.set_ylim(0,190)
ax.legend(frameon=False,ncol=3,loc='upper left');ax.grid(axis='x',visible=False)
ax.set_title('그림 4. SF100에서 쿼리 하나가 읽은 데이터 양 (inputBytes)',loc='left')
save(fig,'f4_input')

# 5. memory spill
M=agg_m={}
for mem in [4,8,16,32]:
    for k,v in agg(f'mem{mem}g').items(): M[(mem,)+k[1:3]]=v
fig,ax=plt.subplots(1,2,figsize=(9,3.3),sharey=True)
mems=[4,8,16,32]
for a,q in zip(ax,['q5','q18']):
    for l in LAY:
        ys=[M[(m,l,q)]['spillMB']/1024 for m in mems]
        a.plot(range(4),ys,color=COL[l],marker=MK[l],lw=2,ms=6,label=l)
    a.set_xticks(range(4));a.set_xticklabels([f'{m}g' for m in mems]);a.set_title(q.upper());a.set_xlabel('driver memory')
    a.set_ylim(-0.2,4.3)
ax[1].annotate('text Q18 @4g:\n3회 중 1회 후 OOM',(0,3.26),xytext=(0.7,3.9),fontsize=8.5,arrowprops=dict(arrowstyle='->',color='#52514e'))
ax[0].annotate('bucketed: 모든 메모리에서 spill 0',(1.5,0),xytext=(1.2,0.6),fontsize=8.5,color='#0b0b0b')
ax[0].set_ylabel('디스크 spill (GB)');ax[0].legend(frameon=False,loc='upper right')
fig.suptitle('그림 5. 메모리별 spill (SF30). text와 parquet 선은 거의 겹침 · Q1은 전 조건 spill 0',x=0.01,ha='left',fontsize=11,y=1.03)
save(fig,'f5_memory')

# 6. cores speedup
K={}
for n in [1,2,4,8,12,16]:
    for k,v in agg(f'cores{n}').items(): K[(n,)+k[1:3]]=v
ns=[1,2,4,8,12,16]
fig,ax=plt.subplots(1,3,figsize=(10,3.4),sharey=True)
for a,q in zip(ax,Q):
    a.axvspan(12,16.5,color='#ebeae6',lw=0)
    a.plot(ns,ns,ls='--',color='#9a9994',lw=1,label='이상적 (선형)')
    end={l:K[(1,l,q)]['sec']/K[(16,l,q)]['sec'] for l in ['parquet','bucketed']}
    for l in ['parquet','bucketed']:
        ys=[K[(1,l,q)]['sec']/K[(n,l,q)]['sec'] for n in ns]
        a.plot(ns,ys,color=COL[l],marker=MK[l],lw=2,ms=6,label=l)
        up=end[l]>=max(end.values())
        a.annotate(f'×{ys[-1]:.1f}',(16,ys[-1]),xytext=(2,8 if up else -12),textcoords='offset points',fontsize=8.5)
    a.set_xticks(ns);a.set_title(q.upper());a.set_xlabel('코어 수 (local[N])');a.set_xlim(0,19)
ax[0].text(14.2,1,'효율\n코어',ha='center',fontsize=8,color='#52514e')
ax[0].set_ylabel('1코어 대비 속도 향상 (배)');ax[0].legend(frameon=False,loc='upper left',fontsize=8.5)
fig.suptitle('그림 6. 코어 수 확장성 (SF30, 32g). 회색 영역 = M4 Max 효율 코어(13–16번째)',x=0.01,ha='left',fontsize=11,y=1.03)
save(fig,'f6_cores')

# 7. storage & load
L=c.defaultdict(lambda:[0,0])
for r in csv.DictReader(open(os.path.expanduser('~/tpch-m2/results/hdfs/load_times.csv'))):
    k=(int(float(r['sf'])),r['layout']); L[k][0]+=float(r['seconds']); L[k][1]+=int(r['bytes'])
fig,ax=plt.subplots(1,2,figsize=(9,3.1))
for i,l in enumerate(LAY):
    v=[L[(s,l)][1]/2**30 for s in SF]
    ax[0].bar(np.arange(4)+(i-1)*w,v,w-0.02,color=COL[l],label=l)
    for xi,vi in zip(np.arange(4)+(i-1)*w,v):
        if vi>5: ax[0].text(xi,vi+1.5,f'{vi:.0f}',ha='center',fontsize=8)
    if l!='text':
        v=[L[(s,l)][0] for s in SF]
        ax[1].bar(np.arange(4)+(i-1.5)*w,v,w-0.02,color=COL[l],label=l)
        for xi,vi in zip(np.arange(4)+(i-1.5)*w,v): ax[1].text(xi,vi+3,f'{vi:.0f}',ha='center',fontsize=8)
for a in ax: a.set_xticks(range(4));a.set_xticklabels([f'SF{s}' for s in SF]);a.grid(axis='x',visible=False)
ax[0].set_title('저장 크기 (GB, 8개 테이블 합)',loc='left');ax[0].legend(frameon=False)
ax[1].set_title('적재(변환) 시간 (초)',loc='left');ax[1].legend(frameon=False)
fig.suptitle('그림 7. 레이아웃별 저장 크기와 적재 시간 (text는 외부 테이블이라 적재 ≈ 0.5초)',x=0.01,ha='left',fontsize=11,y=1.04)
save(fig,'f7_storage')
print('ok')
