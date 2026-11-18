from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import csv,os
from agg import agg
S=agg('scale'); E=agg('sweep8g')
M={}; K={}
for m in [4,8,16,32]:
    for k,v in agg(f'mem{m}g').items(): M[(m,)+k[1:3]]=v
for n in [1,2,4,8,12,16]:
    for k,v in agg(f'cores{n}').items(): K[(n,)+k[1:3]]=v
LAY=['text','parquet','bucketed']; Q=['q1','q5','q18']; SF=[1,10,30,100]
def s(sf,l,q,f='sec'): return S[(sf,l,q,'16')][f]

d=Document()
st=d.styles['Normal']; st.font.name='맑은 고딕'; st.font.size=Pt(10.5)
st.element.rPr.rFonts.set(qn('w:eastAsia'),'맑은 고딕')
for sec in d.sections: sec.left_margin=sec.right_margin=Cm(2.0); sec.top_margin=sec.bottom_margin=Cm(2.0)

def H(t,l=1): d.add_heading(t,l)
def P(t,bold_prefix=None):
    p=d.add_paragraph()
    if bold_prefix: r=p.add_run(bold_prefix); r.bold=True
    p.add_run(t); return p
def B(t,bold=None):
    p=d.add_paragraph(style='List Bullet')
    if bold: r=p.add_run(bold); r.bold=True
    p.add_run(t); return p
def shade(cell,hexc):
    tcPr=cell._tc.get_or_add_tcPr(); sh=OxmlElement('w:shd'); sh.set(qn('w:val'),'clear'); sh.set(qn('w:color'),'auto'); sh.set(qn('w:fill'),hexc); tcPr.append(sh)
def T(header,rows,widths=None,hl=None):
    t=d.add_table(rows=1,cols=len(header)); t.style='Table Grid'
    for i,h in enumerate(header):
        c=t.rows[0].cells[i]; c.text=''; r=c.paragraphs[0].add_run(str(h)); r.bold=True; shade(c,'E8EEF7')
    for ri,row in enumerate(rows):
        cells=t.add_row().cells
        for i,v in enumerate(row):
            cells[i].text=str(v)
            if hl and hl(ri,i,v): 
                for r in cells[i].paragraphs[0].runs: r.bold=True
                shade(cells[i],'E3F5EC')
    for row in t.rows:
        for c in row.cells:
            for p in c.paragraphs:
                for r in p.runs: r.font.size=Pt(9.5)
    d.add_paragraph(); return t
def IMG(name,cap=None):
    d.add_picture(f'charts/{name}.png',width=Cm(16.5)); d.paragraphs[-1].alignment=WD_ALIGN_PARAGRAPH.CENTER
    if cap: p=d.add_paragraph(); r=p.add_run(cap); r.italic=True; r.font.size=Pt(9); r.font.color.rgb=RGBColor(0x52,0x51,0x4e)
f1=lambda x: f'{x:.1f}'
f2=lambda x: f'{x:.2f}'

d.add_heading('TPC-H 실험 결과 정리',0)
P('Team 8 · 빅데이터(CAS4121) · 측정일 2026-10-28 · 맥 스튜디오(HDFS 단일 노드)').runs[0].italic=True
P('보고서가 아니라, 지금까지 돌린 실험이 무엇이고 결과가 어떻게 나왔는지 한곳에 모은 정리 문서입니다. M2 보고서에는 이 중 "계획"만, M3 보고서에는 결과를 사용할 예정입니다.')

H('0. 한눈에 보는 결론')
B(f' SF10→SF100(데이터 10배)에서 실행 시간은 7.5~11배 늘었습니다. 데이터에 거의 비례해 늘어나고, 갑자기 폭증하는 구간은 없었습니다.','선형에 가까운 확장.')
B(f' SF100 기준 text 대비 parquet은 약 3.1~3.5배, bucketed는 Q5 {s(100,"text","q5")/s(100,"bucketed","q5"):.1f}배 · Q18 {s(100,"text","q18")/s(100,"bucketed","q18"):.1f}배 빠릅니다.','저장 형식이 가장 큰 변수.')
B(f' Q18의 셔플이 SF100에서 {s(100,"parquet","q18","shufMB")/1024:.1f}GB → {s(100,"bucketed","q18","shufMB")/1024:.2f}GB로 98% 줄었습니다. orderkey 버킷팅이 Q18의 조인·집계 키와 정확히 맞기 때문입니다.','버킷팅의 핵심 효과는 셔플 제거.')
B(' bucketed는 4g 드라이버 메모리에서도 spill 0. text/parquet은 메모리가 줄수록 spill이 커지고, text Q18은 4g(그리고 SF 스윕 때 8g 한 번)에서 OOM으로 실패했습니다.','메모리 부족에도 bucketed가 가장 강함.')
B(' 8코어까지는 거의 선형(약 6배)으로 빨라지고, 12→16코어(효율 코어 추가)에서는 이득이 2~10%에 그칩니다.','코어 확장은 12코어에서 포화.')
B(' SF1에서 9개 조합(3 쿼리 × 3 레이아웃) 모두 공식 정답과 일치했고, 모든 SF에서 세 레이아웃의 결과 행 수가 같았습니다.','정확성 검증 통과.')

H('1. 실험 환경')
T(['항목','내용'],[
 ['하드웨어','Mac Studio, Apple M4 Max 16코어(성능 12 + 효율 4), RAM 64GB, 내장 SSD'],
 ['소프트웨어','Spark 4.0.1 (PySpark, local[*] 모드), JDK 17, Hadoop 3.5.0'],
 ['저장소','HDFS 단일 노드 (hdfs://localhost:9000, 복제 1)'],
 ['메타스토어','Hive 메타스토어 (내장 Derby)'],
 ['Spark 설정','AQE 켬, broadcast 임계값 10MB, shuffle partitions 200, 드라이버 메모리 32g(기본)'],
 ['데이터','TPC-H dbgen, SF 1 / 10 / 30 / 100 (SF100 = 원본 text 약 107GB)'],
 ['쿼리','Q1(단일 테이블 집계), Q5(6개 테이블 조인), Q18(서브쿼리 + 대형 조인), validation 파라미터'],
 ['측정 방식','쿼리당 5회 실행, 1회차(워밍업) 제외 2~5회 중앙값. Spark REST API로 읽은 양·셔플·spill 수집'],
])
H('세 가지 저장 레이아웃',2)
T(['레이아웃','설명'],[
 ['text','dbgen이 만든 .tbl(구분자 텍스트) 그대로 외부 테이블로 사용. 변환 없음'],
 ['parquet','모든 테이블을 Parquet(열 지향, 압축)으로 변환'],
 ['bucketed','Parquet + LINEITEM/ORDERS를 orderkey 기준으로 버킷팅·정렬. 버킷 수 = max(16, 8×SF) → 16/80/240/800'],
])

H('2. 무엇을 실험했나')
T(['실험','조건','실행 횟수','보는 것'],[
 ['① SF 확장','SF 1/10/30/100 × 3 레이아웃 × 3 쿼리, 32g, 16코어','36조합 × 5회 = 180','실행 시간, 읽은 양, 셔플'],
 ['② 실행 계획','같은 36조합의 최종(AQE 적용 후) 물리 계획','36개 계획','조인 방식, 셔플 횟수, 테이블 스캔 횟수'],
 ['③ 메모리','SF30, 드라이버 메모리 4/8/16/32g × 3 레이아웃 × 3 쿼리','36조합 × 3회','spill, OOM 여부, 시간'],
 ['④ 코어 수','SF30, local[1/2/4/8/12/16] × parquet/bucketed × 3 쿼리','36조합 × 3회','속도 향상(1코어 대비)'],
 ['(부수) 8g 스윕','처음 8g로 돌린 SF1/10/30 측정 (SF30 text Q18 OOM으로 중단)','100행','메모리 부족 사례'],
 ['(부수) 저장·적재','레이아웃별 저장 크기와 변환 시간','SF별 1회','저장 비용'],
])
P('메모리·코어 실험은 각 쿼리를 별도 Spark 프로세스로 실행해서, 하나가 OOM으로 죽어도 나머지는 계속 진행되게 했습니다.')

H('3. 실험 ① SF 확장: 실행 시간')
IMG('f1_scaling','양쪽 축 모두 로그 눈금. 기울기가 1에 가까우면 데이터에 비례해서 늘어난다는 뜻입니다.')
rows=[]
for q in Q:
    for l in LAY:
        rows.append([q.upper(),l]+[f2(s(sf,l,q)) if s(sf,l,q)<10 else f1(s(sf,l,q)) for sf in SF]+[f'{s(100,l,q)/s(1,l,q):.0f}배'])
best=lambda ri,i,v: i in (2,3,4,5) and float(v)==min(float(rows[ri - ri%3 + j][i]) for j in range(3))
T(['쿼리','레이아웃','SF1','SF10','SF30','SF100','SF1→100'],rows,hl=best)
P('표 단위: 초. 초록 칸 = 해당 쿼리·SF에서 가장 빠른 레이아웃.')
IMG('f2_sf100')
H('해석',2)
B(' 단일 테이블 집계라 조인이 없어서 bucketed와 parquet이 똑같습니다. 차이는 순전히 열 지향 저장 덕분(필요한 열만 읽음)이고, text보다 약 3배 빠릅니다.','Q1:')
B(' SF1에서는 bucketed가 6배 빠르지만(0.28초 vs 1.69초), SF가 커질수록 격차가 줄어 SF100에서는 4.1배입니다. 이유는 4·5장에 있습니다(SF가 커지면 버킷 키와 무관한 조인에서 셔플이 생김).','Q5:')
B(' 모든 SF에서 bucketed가 가장 큰 이득(SF100 기준 text 대비 5.6배, parquet 대비 1.6배). Q18의 무거운 부분(LINEITEM GROUP BY orderkey, ORDERS⋈LINEITEM)이 모두 orderkey라서 버킷과 딱 맞습니다.','Q18:')
B(' SF1에서는 Spark 작업 준비 같은 고정 비용 비중이 커서 시간이 SF에 비례하지 않습니다. SF10 이상부터는 거의 선형입니다.','작은 SF의 왜곡:')

H('4. 데이터 이동량: 읽은 양과 셔플')
IMG('f4_input')
B(f' text Q18은 SF100에서 {s(100,"text","q18","inGB"):.0f}GB를 읽습니다. LINEITEM 원본이 약 74GB인데, Q18은 서브쿼리(GROUP BY orderkey)와 본 쿼리에서 LINEITEM을 두 번 스캔하기 때문입니다(실행 계획에서도 LINEITEM 스캔 2회 확인).','LINEITEM 두 번 읽기:')
B(f' 같은 Q18을 parquet은 {s(100,"parquet","q18","inGB"):.1f}GB만 읽습니다. 필요한 열만 읽고 압축되어 있기 때문이고, 이것이 text→parquet 3배 차이의 주된 원인입니다.','열 지향의 효과:')
IMG('f3_shuffle')
T(['쿼리','레이아웃','SF1','SF10','SF30','SF100'],
  [[q.upper(),l]+[f'{s(sf,l,q,"shufMB")/1024:.2f}' for sf in SF] for q in ['q5','q18'] for l in LAY])
P('표 단위: 셔플 쓰기 GB (중앙값). Q1은 모든 경우 1MB 미만.')
B(' 버킷 덕분에 ORDERS⋈LINEITEM 조인과 LINEITEM 집계가 셔플 없이 처리됩니다. SF100에서도 0.15GB.','Q18 bucketed는 셔플이 거의 없음.')
B(' Q5는 orderkey 조인 외에 custkey·suppkey·nationkey 조인이 있습니다. SF가 커지면 CUSTOMER/SUPPLIER가 broadcast 한도(10MB)를 넘어 sort-merge join으로 바뀌고, 이 조인들은 버킷 키가 아니라서 셔플이 다시 생깁니다(SF100: 2.3GB). 그래도 parquet(12.6GB)의 1/5 수준입니다.','Q5 bucketed에 셔플이 남는 이유.')

H('5. 실험 ② 실행 계획 분석')
P('각 쿼리의 최종 물리 계획(AQE 적용 후)에서 연산자 개수를 셌습니다. 아래는 조인이 있는 Q5·Q18만 정리했습니다. Q1은 모든 조건에서 셔플 2회(부분 집계 → 최종 집계 → 정렬), 조인 없음으로 동일합니다.')
pl=[r for r in csv.DictReader(open(os.path.expanduser('~/tpch-m2/results/hdfs/plans.csv')))]
T(['쿼리','SF','레이아웃','Broadcast 조인','Sort-Merge 조인','셔플 Exchange','LINEITEM 스캔'],
  [[r['query'].upper(),r['sf'],r['layout'],r['BroadcastHashJoin'],r['SortMergeJoin'],r['ShuffleExchange'],r['lineitemScans']]
   for q in ['q5','q18'] for r in pl if r['query']==q and r['layout'] in ('parquet','bucketed')])
P('text는 모든 경우 parquet과 계획이 같아서 생략했습니다(SF30 Q5만 셔플 1회 차이).')
B(' (parquet 기준) SF1에서는 5개 조인이 전부 broadcast(작은 테이블을 모든 작업에 복사)였는데, SF100에서는 broadcast 2개 + sort-merge 3개로 바뀝니다. 테이블이 10MB 한도를 넘었기 때문이고, 이것이 SF가 커질수록 Q5 bucketed의 이점이 줄어드는 직접적인 원인입니다.','Q5: SF가 커지면 broadcast → sort-merge.')
B(' SF1 bucketed Q18은 셔플 Exchange가 0개입니다. SF10 이상에서도 3개로, parquet(7개)의 절반 이하입니다.','Q18 bucketed: 셔플 Exchange 0~3개.')
B(' text/parquet Q18은 LINEITEM을 2번 스캔하고 한 번은 이전 결과를 재사용(ReusedExchange)합니다. bucketed는 3번 스캔하지만 각 스캔이 버킷 단위라 셔플이 필요 없어서 결과적으로 더 빠릅니다.','Q18 LINEITEM 스캔.')

H('6. 실험 ③ 메모리 (SF30)')
IMG('f5_memory')
mrow=[]
for l in LAY:
    for q in Q:
        r=[l,q.upper()]
        for m in [4,8,16,32]:
            v=M.get((m,l,q))
            if l=='text' and q=='q18' and m==4: r.append(f"{v['sec']:.1f} / {v['spillMB']/1024:.1f}GB ⚠OOM")
            else: r.append(f"{v['sec']:.1f} / {v['spillMB']/1024:.1f}GB" if v['spillMB']>1 else f"{v['sec']:.1f} / 0")
        mrow.append(r)
T(['레이아웃','쿼리','4g','8g','16g','32g'],mrow)
P('칸 형식: 실행 시간(초) / 디스크 spill. ⚠OOM = 3회 중 1회만 완료되고 2회차에 java.lang.OutOfMemoryError로 실패.')
B(' 모든 메모리에서 spill 0. 버킷 조인은 큰 해시 테이블이나 큰 셔플 정렬이 필요 없기 때문입니다.','bucketed는 메모리를 거의 안 탐.')
B(' Q18은 메모리가 줄수록 spill이 계단식으로 늘고(0 → 1.3 → 1.8 → 3.3GB), Q5는 16g 이상이면 spill이 사라집니다.','text/parquet은 메모리에 민감.')
B(' spill이 생겨도 시간 증가는 10~40% 정도입니다(parquet Q18: 10.3초 → 14.6초). 64GB RAM과 빠른 SSD 덕에 spill 비용이 작습니다. 진짜 위험은 시간보다 OOM 실패입니다.','spill의 시간 비용은 생각보다 작음.')
B(' text Q18 @8g은 SF 스윕(15:16)에서는 OOM으로 실패했고 메모리 실험에서는 통과했습니다. 8g가 이 쿼리의 경계선이라는 뜻입니다. 4g에서는 확실히 실패합니다.','8g는 경계선.')
P('참고: 처음 8g로 돌린 스윕에서는 SF10부터 spill이 생겼습니다(Q5 0.6GB, Q18 0.4GB). SF30에서는 text Q5 spill 2.5GB 후 text Q18이 OOM으로 실패했습니다. 이 일 이후 본 측정은 32g로 다시 했습니다.')

H('7. 실험 ④ 코어 수 확장성 (SF30)')
IMG('f6_cores')
ns=[1,2,4,8,12,16]
T(['레이아웃','쿼리']+[f'{n}코어' for n in ns]+['16코어 속도향상'],
  [[l,q.upper()]+[f1(K[(n,l,q)]['sec']) for n in ns]+[f"×{K[(1,l,q)]['sec']/K[(16,l,q)]['sec']:.1f}"] for l in ['parquet','bucketed'] for q in Q])
P('표 단위: 초 (run 2~3 중앙값).')
B(' 1→8코어에서 약 5.9~6.6배. 작업이 잘 쪼개져 병렬화됩니다.','8코어까지 거의 선형.')
B(' 12→16코어로 늘려도 Q1 −3~10%, Q5 ±2%, Q18 −1~3%. 추가 4개는 효율(E) 코어라 느리고, 메모리 대역폭·셔플 같은 공유 자원이 병목이 되기 시작합니다.','12코어 이후 포화.')
B(' 1코어에서 이미 23초로 빠르기 때문에(parquet은 48초) 고정 비용 비중이 커서 속도 향상 배수가 낮게(×6.5) 나옵니다. 절대 시간은 모든 코어 수에서 bucketed가 가장 빠릅니다.','Q5 bucketed의 배수가 낮은 이유.')
B(' 1코어 bucketed Q18(60초)이 16코어 text Q18(37.5초)보다 크게 느리지 않습니다. 레이아웃 선택이 코어 몇 개를 더 쓰는 것만큼 효과가 있다는 비교 포인트입니다.','레이아웃 vs 코어.')

H('8. 저장 크기와 적재 비용')
IMG('f7_storage')
B(' Parquet은 text의 약 1/3 크기(SF100: 107GB → 33GB).','저장 공간 3배 절약.')
B(' parquet 변환은 SF100에서 159초, bucketed는 227초(버킷팅·정렬 추가 비용 +43%). 쿼리를 몇 번만 돌려도 회수되는 비용입니다(SF100 Q18 한 번에 text 대비 100초 절약).','변환 비용은 한 번만 냄.')

H('9. 정확성 검증')
B(' SF1에서 Q1/Q5/Q18 × text/parquet/bucketed 9개 모두 TPC-H 공식 정답과 일치(OK).','')
B(' SF10/30/100은 공식 정답이 없어서, 세 레이아웃의 결과 행 수가 같은지 확인했습니다(Q1 4행, Q5 5행, Q18 100행으로 모두 일치).','')
B(' 로컬 디스크와 HDFS의 SF1 실행 시간이 거의 같아서, HDFS로 바꿔도 결과에 왜곡이 없음을 확인했습니다.','')

H('10. 측정의 한계와 남은 것')
B(' 모든 수치는 워밍업 후 측정이라 OS 파일 캐시에 데이터가 올라간 상태입니다. 디스크에서 처음 읽는 경우(콜드 캐시)는 더 느릴 수 있습니다. → 선택 실험: sudo purge 후 Q1 콜드/웜 비교.','웜 캐시 기준.')
B(' 한 대의 머신에서 local 모드로 돌렸기 때문에 네트워크 셔플 비용이 없습니다. 실제 클러스터에서는 셔플 감소(bucketed) 효과가 더 커질 것으로 예상됩니다.','단일 노드.')
B(' 메모리·코어 실험은 3회 실행(중앙값 2개)이라 SF 스윕(5회)보다 잡음이 조금 큽니다. 1초 내외 차이는 해석에 주의해야 합니다.','반복 횟수.')

H('11. 데이터 위치')
T(['파일','내용'],[
 ['~/tpch-m2/results/hdfs/timings.csv','모든 실행 기록 (tag: scale / sweep8g / mem4g~32g / cores1~16)'],
 ['~/tpch-m2/results/hdfs/plans.csv, plans/','실행 계획 연산자 수, 계획 원문 36개'],
 ['~/tpch-m2/results/hdfs/load_times.csv','테이블별 적재 시간·크기'],
 ['~/tpch-m2/results/hdfs/failures.csv, notes.md','OOM 실패 기록'],
 ['~/tpch-m2/logs/','실험별 Spark 로그'],
])
d.save('TPC-H_실험결과_정리.docx'); print('saved')
