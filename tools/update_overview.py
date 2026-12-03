"""Update 'TPC-H_시스템_한눈에보기.docx' to the final design (v2) and its SF 1-100 results.

    python tools/update_overview.py <in.docx> <out.docx>

Redraws figure 4 (system flow), swaps figure 6 for the SF100 chart from report_v2.py,
and rewrites the text/tables that described the first MacBook SF1 measurement.
"""
import copy
import csv
import statistics
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyBboxPatch
from docx import Document
from docx.shared import Cm

ROOT = Path(__file__).resolve().parent.parent
V1, V2 = ROOT / "results" / "hdfs", ROOT / "results" / "hdfs_v2"
CHARTS = V2 / "charts"


# ---------- numbers ----------
def agg(path, tag):
    d = {}
    for r in csv.DictReader(open(path)):
        if r["tag"] == tag and r["run"] != "1":
            d.setdefault((int(r["sf"]), r["layout"], r["query"]), []).append(r)
    med = lambda v, f: statistics.median(float(x[f] or 0) for x in v)
    return {k: dict(sec=med(v, "seconds"), inGB=med(v, "inputBytes") / 2**30,
                    shufGB=med(v, "shuffleWriteBytes") / 2**30) for k, v in d.items()}


M = agg(V2 / "timings.csv", "v2")
EX = {n: agg(V2 / "timings.csv", f"exec{n}") for n in (1, 4)}
BEFORE, AFTER = agg(V1 / "timings.csv", "tune_base"), agg(V1 / "timings.csv", "tune_bc64")
s = lambda l, q, f="sec": M[(100, l, q)][f]
li = {r["layout"]: int(r["bytes"]) / 2**30 for r in csv.DictReader(open(V1 / "load_times.csv"))
      if r["sf"] == "100" and r["table"] == "lineitem"}
best = max(s("text", q) / s("bucketed", q) for q in ("q1", "q5", "q18"))
node_gain = [EX[1][(100, l, q)]["sec"] / EX[4][(100, l, q)]["sec"]
             for l in ("parquet", "bucketed") for q in ("q1", "q5", "q18")]

# ---------- figure 4: system flow ----------
font_manager.fontManager.addfont("/System/Library/Fonts/AppleSDGothicNeo.ttc")
plt.rcParams.update({"font.family": "Apple SD Gothic Neo", "axes.unicode_minus": False})
GRAY, BLUE, ORANGE, GREEN, EDGE = "#f1f0ee", "#e5effa", "#fcebe3", "#e2f3ec", "#8b8984"
fig, ax = plt.subplots(figsize=(9, 13)); ax.set_xlim(0, 100); ax.set_ylim(0, 150); ax.axis("off")


def box(y, h, fill, head, body, x=5, w=90, edge=EDGE, hs=15, bs=10.5, lw=1.6):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=1.6",
                                fc=fill, ec=edge, lw=lw))
    ax.text(x + w / 2, y + h - 3, head, ha="center", va="top", fontsize=hs, color="#1f1f1d")
    ax.text(x + w / 2, y + h - 8.5, body, ha="center", va="top", fontsize=bs, color="#52514e", linespacing=1.6)


def arrow(y0, y1):
    ax.annotate("", (50, y1), (50, y0), arrowprops=dict(arrowstyle="-|>", color="#4a4a48", lw=1.8))


box(133, 16, GRAY, "① 데이터 만들기",
    "dbgen (TPC-H 공식 생성기) → 8개 테이블의 텍스트 파일(.tbl)\nSF 1 / 10 / 30 / 100  (SF 100 ≈ 107GB, 8억 6천만 행)")
arrow(133, 128.5)
box(112, 16, BLUE, "② HDFS에 올리기  — 저장 계층",
    "분산 파일 시스템: 파일을 128MB 블록으로 나눠 저장\n/tpch (원본 텍스트)  ·  /warehouse (변환한 테이블)")
arrow(112, 107.5)
box(93.5, 14, GRAY, "③ 테이블 등록  — 메타데이터 계층 (Hive 메타스토어)",
    "\"lineitem 테이블 = 이 파일들, 이런 컬럼\"을 장부에 기록 → SQL에서 테이블 이름으로 사용")
arrow(93.5, 89)
ax.add_patch(FancyBboxPatch((5, 56), 90, 33, boxstyle="round,pad=0,rounding_size=1.6", fc=BLUE, ec=EDGE, lw=1.6))
ax.text(50, 86, "④ 저장 방식 3가지로 준비", ha="center", va="top", fontsize=15, color="#1f1f1d")
for x, head, body in [(8.5, "텍스트 (.tbl)", "dbgen 원본 그대로\n한 줄 = 한 행\n비교 기준(baseline)"),
                      (37.5, "Parquet", "컬럼별로 묶어 압축\n필요한 컬럼만 읽음\nSF100: 107GB → 33GB"),
                      (66.5, "Parquet + 버킷", "LINEITEM·ORDERS를\norderkey 번호별 칸에\n정렬해 저장 (SF100: 800칸)")]:
    box(59, 20, "white", head, body, x=x, w=25, edge="#2a78d6", hs=12, bs=9.5, lw=1.8)
arrow(56, 51.5)
box(27, 24.5, ORANGE, "⑤ Spark 클러스터가 쿼리 실행  — 처리 계층",
    "마스터 1 + 워커(노드) 4개, 노드당 4코어 · 8GB\n"
    "SQL → 실행 계획 → 작업을 잘게 나눠 4개 노드가 동시에 처리 → 결과 합치기\n"
    "작은 테이블(64MB 이하)은 모든 노드에 복사해서 조인")
arrow(27, 22.5)
box(5.5, 17, GREEN, "⑥ 측정 · 검증",
    "실행 시간 · 읽은 데이터 양 · 셔플(노드 간 이동량) · spill(메모리 부족)\n"
    "쿼리당 5회, SF 1에서 22개 쿼리 모두 공식 정답과 비교")
fig.savefig(CHARTS / "overview_fig4_system.png", dpi=150, bbox_inches="tight", facecolor="white")
plt.close(fig)

# ---------- document ----------
doc = Document(sys.argv[1])
P = doc.paragraphs


def find(prefix):
    hits = [p for p in doc.paragraphs if p.text.startswith(prefix)]
    assert len(hits) == 1, (prefix, len(hits))
    return hits[0]


def set_text(p, text):
    """Replace a paragraph's text, keeping a leading bold label run ("결과:") if there is one."""
    runs = p.runs
    if len(runs) > 1 and runs[0].bold and text.startswith(runs[0].text):
        runs[0].text, rest, keep = runs[0].text, text[len(runs[0].text):], 2
        runs[1].text = rest
    else:
        runs[0].text, keep = text, 1
    for r in runs[keep:]:
        r._r.getparent().remove(r._r)


def insert_after(p, text, like=None):
    """New paragraph after p, styled like `like` (default: p)."""
    src = like or p
    new = copy.deepcopy(src._p)
    p._p.addnext(new)
    from docx.text.paragraph import Paragraph
    q = Paragraph(new, p._parent)
    set_text(q, text)
    return q


def prev(p):
    """the paragraph right before p (the image above a caption)"""
    ps = doc.paragraphs
    return ps[[x._p for x in ps].index(p._p) - 1]


def replace_image(p, png, width_cm=16):
    for r in list(p.runs):
        r._r.getparent().remove(r._r)
    p.add_run().add_picture(str(png), width=Cm(width_cm))


def set_row(row, values):
    for c, v in zip(row.cells, values):
        for extra in c.paragraphs[1:]:
            extra._p.getparent().remove(extra._p)
        set_text(c.paragraphs[0], v) if c.paragraphs[0].runs else c.paragraphs[0].add_run(v)


def add_row(table, values):
    new = copy.deepcopy(table.rows[-1]._tr)
    table._tbl.append(new)
    set_row(table.rows[-1], values)


set_text(find("Team 8 · Milestone 2"), "Team 8 · Milestone 2 · 2026-10-28 기준 (최종 설계: HDFS + Spark 클러스터, SF 1~100)")
set_text(find("이 문서는"), "이 문서는 '우리 쿼리가 무엇을 하는지'와 '우리가 만든 시스템이 어떻게 생겼고 어떻게 동작하는지'를 "
         "그림으로 쉽게 설명하기 위한 팀 내부 자료입니다. 숫자는 Mac Studio 한 대 위에 꾸린 HDFS + Spark 클러스터"
         "(노드 4개)에서 SF 1~100(약 1~100GB)으로 잰 결과입니다.")
set_text(find("시스템:"), "시스템: dbgen으로 데이터 생성 → HDFS(분산 저장)에 올리기 → 메타스토어에 테이블 등록 → "
         "저장 방식 3가지(텍스트/Parquet/Parquet+버킷) → Spark 클러스터(노드 4개)로 실행 → 시간·지표 측정.")
set_text(find("결과:"), f"결과: SF 100(약 100GB)에서 Parquet로 읽는 양이 약 1/{s('text','q1','inGB') / s('parquet','q1','inGB'):.0f}, "
         f"버킷으로 Q18의 노드 간 데이터 이동이 {(1 - s('bucketed','q18','shufGB') / s('parquet','q18','shufGB')) * 100:.0f}% 감소. "
         f"텍스트 대비 최대 {best:.1f}배 빨라짐. 22개 쿼리 중 21개가 공식 정답과 일치 (Q17은 0.03 차이).")
set_text(find("TPC-H는 '부품을"), find("TPC-H는 '부품을").text.replace(
    "SF 10이면 약 10GB입니다.", "SF 10이면 약 10GB, 우리가 실험한 최대인 SF 100이면 약 100GB입니다."))

# 3. system
fig4 = find("그림 4.")
replace_image(prev(fig4), CHARTS / "overview_fig4_system.png", 14.5)
set_text(fig4, "그림 4. 데이터 생성부터 측정까지 전체 흐름 (저장 · 메타데이터 · 처리 3계층)")
comp = doc.tables[2]
set_row(comp.rows[4], ["Spark SQL (클러스터)", "SQL을 받아 실행 계획을 세우고, 작업을 잘게 나눠 마스터가 워커(노드) 4개에 나눠 줌", "작업반장 + 일꾼 4명"])
add_row(comp, ["HDFS", "큰 파일을 블록으로 나눠 저장하는 분산 파일 시스템. 원본과 변환한 테이블을 모두 여기에 둠", "여러 창고에 나눠 쌓아 둔 재고"])

cmds = [find("scripts/gen_data.sh 1"), find("src/load_tables.py"), find("src/run_queries.py"), find("scripts/run_all.sh 1")]
set_text(cmds[0], "scripts/hdfs.sh start, scripts/standalone.sh start  → HDFS와 Spark 클러스터(마스터 1 + 워커 4) 켜기")
set_text(cmds[1], "scripts/gen_data.sh 100  → dbgen으로 SF 100 텍스트 파일 생성 후 HDFS에 올리기")
set_text(cmds[2], "src/load_tables.py  → text / parquet / bucketed 세 가지 방식으로 테이블 등록·변환 (HDFS /warehouse)")
set_text(cmds[3], "src/run_queries.py  → 각 방식에서 쿼리를 5번씩 실행, 시간과 지표 기록, SF 1은 정답 비교")
insert_after(cmds[3], "scripts/run_all.sh 100  → 생성부터 실행까지 한 번에  ·  scripts/v2_all.sh  → 최종 실험 전체")

# 4. ideas
set_text(find("4. 어떻게 빨라지나"), "4. 어떻게 빨라지나: 세 가지 아이디어")
set_text(find("LINEITEM 저장 크기:"), f"LINEITEM 저장 크기 (SF 100): {li['text']:.0f}GB(텍스트) → {li['parquet']:.0f}GB(Parquet), "
         f"{li['text'] / li['parquet']:.1f}배 작아짐")
set_text(find("Q1이 실제로 읽은 양:"), f"Q1이 실제로 읽은 양 (SF 100): {s('text','q1','inGB'):.0f}GB → {s('parquet','q1','inGB'):.1f}GB "
         f"(약 1/{s('text','q1','inGB') / s('parquet','q1','inGB'):.0f})")
fig5 = find("그림 5.")
set_text(fig5, "그림 5. 버킷이 없으면 셔플이 일어나고, 버킷이 있으면 같은 번호끼리 바로 조인 (그림 속 숫자는 SF 1 기준. "
         f"SF 100에서 Q18 셔플은 {s('parquet','q18','shufGB'):.1f}GB → {s('bucketed','q18','shufGB'):.2f}GB)")
b, a = BEFORE[(100, "bucketed", "q5")], AFTER[(100, "bucketed", "q5")]
h3 = insert_after(fig5, "아이디어 ③ 작은 테이블은 모든 노드에 복사해 두기", like=find("아이디어 ② 버킷"))
t3 = insert_after(h3, "NATION(25행)·REGION(5행)이나 아시아로 걸러진 SUPPLIER처럼 작은 테이블은, 큰 테이블을 섞어 보내는 대신 "
                  "모든 노드에 통째로 복사해 두면 셔플 없이 조인할 수 있습니다(broadcast). Spark는 기본적으로 10MB 이하만 복사하는데, "
                  "SF 100에서는 SUPPLIER가 이 기준을 넘어 큰 셔플이 생겼습니다. M1에서 계산한 필터 후 크기를 근거로 기준을 64MB로 정했습니다.",
                  like=find("LINEITEM과 ORDERS를 저장할"))
insert_after(t3, f"SF 100 Q5 (Parquet + 버킷): {b['sec']:.1f}초 → {a['sec']:.1f}초, 셔플 {b['shufGB']:.1f}GB → {a['shufGB']:.1f}GB",
             like=find("Q1이 실제로 읽은 양"))

# 5. results
set_text(find("5. 첫 측정 결과"), "5. 측정 결과 (SF 1 → 100)")
fig6 = find("그림 6.")
replace_image(prev(fig6), CHARTS / "f2_sf100.png", 16)
set_text(fig6, "그림 6. SF 100(약 100GB)에서 저장 방식별 실행 시간과 텍스트 대비 속도 향상 (낮을수록 좋음)")
res = doc.tables[3]
set_row(res.rows[0], ["쿼리 (SF 100)", "지표", "텍스트", "Parquet", "Parquet + 버킷"])
fmt = lambda l, q, f: (f"{s(l, q):.1f}초 / {s(l, q, f):.1f}GB" if s(l, q, f) >= 1 else
                      f"{s(l, q):.1f}초 / {s(l, q, f):.2f}GB" if s(l, q, f) >= 0.01 else f"{s(l, q):.1f}초 / {s(l, q, f) * 1024:.0f}MB")
set_row(res.rows[1], ["Q1", "시간 / 읽은 양"] + [fmt(l, "q1", "inGB") for l in ("text", "parquet", "bucketed")])
set_row(res.rows[2], ["Q5", "시간 / 셔플"] + [fmt(l, "q5", "shufGB") for l in ("text", "parquet", "bucketed")])
set_row(res.rows[3], ["Q18", "시간 / 셔플"] + [fmt(l, "q18", "shufGB") for l in ("text", "parquet", "bucketed")])
set_row(res.rows[4], ["정답 검증 (SF 1)", "22개 쿼리", "21/22 일치", "21/22 일치", "21/22 일치"])
r1 = find("Q1: Parquet로 2.9배"); r5 = find("Q5: Parquet만으로는"); r18 = find("Q18: 텍스트에서")
set_text(r1, f"Q1: Parquet로 {s('text','q1') / s('parquet','q1'):.1f}배 빨라짐. 조인이 없어서 버킷은 효과 없음 — 예상대로.")
set_text(r5, f"Q5: 버킷 + 작은 테이블 복사로 텍스트 대비 {s('text','q5') / s('bucketed','q5'):.1f}배. "
         f"셔플이 Parquet {s('parquet','q5','shufGB'):.1f}GB → 버킷 {s('bucketed','q5','shufGB'):.1f}GB.")
set_text(r18, f"Q18: 텍스트에서 {s('text','q18','inGB'):.0f}GB를 읽음 = LINEITEM(약 74GB)을 두 번 읽은 것(M1 분석 확인). "
         f"버킷으로 셔플이 거의 사라져 텍스트 대비 {s('text','q18') / s('bucketed','q18'):.1f}배.")
x = insert_after(r18, "데이터 확장: SF 10 → 100(10배)에서 실행 시간은 약 7~11배 — 데이터 크기에 거의 비례.")
x = insert_after(x, f"노드 확장: 노드 1 → 4개에서 {min(node_gain):.1f}~{max(node_gain):.1f}배 빨라짐 (1 → 2개는 거의 2배).")
insert_after(x, "메모리: 노드 메모리를 줄이면 Parquet·텍스트의 Q18은 디스크로 넘치거나(4g) 실행이 실패(2g)하지만, "
             "버킷 Q18은 영향 없음 — M1의 'Q18 = 메모리' 예측 확인. 자세한 내용은 'TPC-H 실험 결과 정리' 문서.")

# 6. remaining
set_text(find("6. 아직 남은 것"), "6. 한계와 남은 것")
rest = [find("SF 1은 쿼리가"), find("지금은 컴퓨터 1대라"), find("Q18의 메모리 병목은"), find("Q1 속도 향상이"), find("저장 계층을 HDFS로")]
set_text(rest[0], "노드 4개가 모두 한 대의 컴퓨터 안에 있어서 셔플이 실제 네트워크를 타지 않음 → 셔플 양으로 간접 확인. "
         "실제 여러 대 클러스터라면 셔플을 줄인 버킷의 효과가 더 커질 것")
set_text(rest[1], "노드끼리 디스크·메모리를 나눠 쓰기 때문에 노드 2 → 4개에서는 확장 이득이 줄어듦")
set_text(rest[2], "(선택) 캐시를 비운 상태에서 측정해 디스크에서 처음 읽을 때의 차이 확인")
set_text(rest[3], "M2 보고서·발표 작성 (M3 실험 결과는 M2에는 계획으로만)")
rest[4]._p.getparent().remove(rest[4]._p)

# glossary
g = doc.tables[4]
set_row(g.rows[1], ["SF (Scale Factor)", "데이터 크기 배율. SF 1 ≈ 1GB, SF 10 ≈ 10GB, SF 100 ≈ 100GB"])
add_row(g, ["HDFS", "큰 파일을 블록 단위로 나눠 여러 컴퓨터에 저장하는 분산 파일 시스템"])
add_row(g, ["노드 (워커)", "클러스터에서 실제로 일을 하는 컴퓨터. 이번 실험에서는 같은 기계 안의 별도 프로세스 4개"])

doc.save(sys.argv[2])
print("saved", sys.argv[2])
