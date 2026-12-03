"""Charts + results document for design v2 (big-picture framing, 2026-10-28).

    MEM_LOW=2g|3g python tools/report_v2.py <output.docx>

Reads results/hdfs_v2/ (v2 runs), results/hdfs/ (tuning before/after, 22-query check,
load times). Charts go to results/hdfs_v2/charts/. Uses the scratch venv with
matplotlib + python-docx (not the project venv).
"""
import collections
import csv
import os
import statistics
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager
from matplotlib.ticker import FuncFormatter
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
V1, V2 = ROOT / "results" / "hdfs", ROOT / "results" / "hdfs_v2"
CHARTS = V2 / "charts"
CHARTS.mkdir(parents=True, exist_ok=True)
MEM_LOW = os.environ.get("MEM_LOW", "3g")
LAY, Q, SF = ["text", "parquet", "bucketed"], ["q1", "q5", "q18"], [1, 10, 30, 100]


# ---------- data ----------
def load(path):
    return list(csv.DictReader(open(path)))


def agg(rows, tag):
    """median of warm runs (run 1 dropped) per (sf, layout, query)"""
    d = collections.defaultdict(list)
    for r in rows:
        if r["tag"] == tag and r["run"] != "1":
            d[(int(r["sf"]), r["layout"], r["query"])].append(r)
    med = lambda v, f: statistics.median(float(x[f] or 0) for x in v)
    return {k: dict(sec=med(v, "seconds"), inGB=med(v, "inputBytes") / 2**30,
                    shufGB=med(v, "shuffleWriteBytes") / 2**30,
                    spillGB=med(v, "diskBytesSpilled") / 2**30, n=len(v))
            for k, v in d.items()}


r1, r2 = load(V1 / "timings.csv"), load(V2 / "timings.csv")
M = agg(r2, "v2")
EX = {n: agg(r2, f"exec{n}") for n in (1, 2, 4)}
MEM = {"8g": M, "4g": agg(r2, "emem4g"), MEM_LOW: agg(r2, f"emem{MEM_LOW}")}
BEFORE, AFTER = agg(r1, "tune_base"), agg(r1, "tune_bc64")
checks22 = collections.Counter(r["check"] for r in r1 if r["tag"] == "all22")
plans = load(V2 / "plans_v2.csv")
loads = collections.defaultdict(lambda: [0.0, 0])
for r in load(V1 / "load_times.csv"):
    k = (int(float(r["sf"])), r["layout"])
    loads[k][0] += float(r["seconds"])
    loads[k][1] += int(r["bytes"])


def s(sf, l, q, f="sec", d=None):
    return (d or M)[(sf, l, q)][f]


# ---------- charts ----------
font_manager.fontManager.addfont("/System/Library/Fonts/AppleSDGothicNeo.ttc")
plt.rcParams.update({
    "font.family": "Apple SD Gothic Neo", "axes.unicode_minus": False, "font.size": 10,
    "axes.edgecolor": "#c9c8c3", "axes.labelcolor": "#52514e", "xtick.color": "#52514e",
    "ytick.color": "#52514e", "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": "#ebeae6", "grid.linewidth": 0.8, "axes.axisbelow": True,
    "figure.facecolor": "#fcfcfb", "axes.facecolor": "#fcfcfb", "savefig.facecolor": "#fcfcfb",
    "axes.titlesize": 11, "axes.titleweight": "bold"})
COL = {"text": "#2a78d6", "parquet": "#eb6834", "bucketed": "#1baf7a"}
MK = {"text": "o", "parquet": "s", "bucketed": "^"}
PLAIN = FuncFormatter(lambda v, p: f"{v:g}")
W = 0.26


def save(fig, name):
    fig.savefig(CHARTS / f"{name}.png", dpi=130, bbox_inches="tight")
    plt.close(fig)


def title(fig, text):
    fig.suptitle(text, x=0.01, ha="left", fontsize=11, y=1.03)


def bar_labels(ax, xs, vs, fmt, dy):
    for x, v in zip(xs, vs):
        ax.text(x, v + dy, fmt(v), ha="center", va="bottom", fontsize=8.5)


# 1. data scale
fig, axes = plt.subplots(1, 3, figsize=(10, 3.4), sharey=True)
for ax, q in zip(axes, Q):
    for l in LAY:
        ys = [s(sf, l, q) for sf in SF]
        ax.plot(SF, ys, color=COL[l], marker=MK[l], lw=2, ms=6, label=l)
        ax.annotate(f"{ys[-1]:.0f}s", (100, ys[-1]), xytext=(5, 0), textcoords="offset points",
                    va="center", fontsize=8.5)
    ax.set_xscale("log"); ax.set_yscale("log"); ax.yaxis.set_major_formatter(PLAIN)
    ax.set_xticks(SF); ax.set_xticklabels(SF); ax.set_xlim(0.7, 220)
    ax.set_title(q.upper()); ax.set_xlabel("Scale Factor (≈ GB)")
axes[0].set_ylabel("실행 시간 (초, log)"); axes[0].legend(frameon=False, loc="upper left")
title(fig, "그림 1. 데이터 크기(SF)에 따른 실행 시간 — 노드 4개, 5회 중 워밍업 제외 중앙값")
save(fig, "f1_scale")

# 2. SF100 by layout
fig, ax = plt.subplots(figsize=(8, 3.2)); x = np.arange(3)
for i, l in enumerate(LAY):
    vs = [s(100, l, q) for q in Q]
    ax.bar(x + (i - 1) * W, vs, W - 0.02, color=COL[l], label=l)
    for xi, v, q in zip(x + (i - 1) * W, vs, Q):
        t = f"{v:.0f}s" if l == "text" else f"{v:.0f}s\n(×{s(100, 'text', q) / v:.1f})"
        ax.text(xi, v + 2, t, ha="center", va="bottom", fontsize=8.5)
ax.set_xticks(x); ax.set_xticklabels([q.upper() for q in Q]); ax.set_ylim(0, 135)
ax.set_ylabel("실행 시간 (초)"); ax.grid(axis="x", visible=False)
ax.legend(frameon=False, ncol=3, loc="upper left")
ax.set_title("그림 2. SF100(약 100GB)에서 저장 방식별 실행 시간과 text 대비 속도 향상", loc="left")
save(fig, "f2_sf100")

# 3. data read at SF100
fig, ax = plt.subplots(figsize=(8, 3.0))
for i, l in enumerate(LAY):
    vs = [s(100, l, q, "inGB") for q in Q]
    ax.bar(x + (i - 1) * W, vs, W - 0.02, color=COL[l], label=l)
    bar_labels(ax, x + (i - 1) * W, vs, lambda v: f"{v:.0f}" if v >= 10 else f"{v:.1f}", 2)
ax.set_xticks(x); ax.set_xticklabels([q.upper() for q in Q]); ax.set_ylim(0, 190)
ax.set_ylabel("읽은 데이터 (GB)"); ax.grid(axis="x", visible=False)
ax.legend(frameon=False, ncol=3, loc="upper left")
ax.set_title("그림 3. SF100에서 쿼리 한 번이 디스크에서 읽은 데이터 양", loc="left")
save(fig, "f3_read")

# 4. shuffle by SF
fig, axes = plt.subplots(1, 2, figsize=(9, 3.3), sharey=True)
for ax, q in zip(axes, ["q5", "q18"]):
    for l in ["parquet", "bucketed"]:
        sfs = [sf for sf in SF if s(sf, l, q, "shufGB") > 0.001]
        ys = [s(sf, l, q, "shufGB") for sf in sfs]
        if not ys:
            continue
        ax.plot(sfs, ys, color=COL[l], marker=MK[l], lw=2, ms=6, label=l)
        for sf, y in zip(sfs, ys):
            ax.annotate(f"{y:.2f}" if y < 1 else f"{y:.1f}", (sf, y), xytext=(0, 7),
                        textcoords="offset points", ha="center", fontsize=8)
    ax.set_xscale("log"); ax.set_yscale("log"); ax.yaxis.set_major_formatter(PLAIN)
    ax.set_xticks(SF); ax.set_xticklabels(SF); ax.set_title(q.upper()); ax.set_xlabel("Scale Factor")
axes[0].set_ylabel("노드 간 데이터 이동 = 셔플 (GB, log)"); axes[0].legend(frameon=False, loc="upper left")
title(fig, "그림 4. 셔플(노드 간 데이터 이동) 양: parquet vs bucketed  (점이 없는 SF = 1MB 미만)")
save(fig, "f4_shuffle")

# 5. small-table replication threshold, before/after (SF100 Q5)
fig, ax = plt.subplots(figsize=(7.5, 3.0)); x2 = np.arange(2)
for i, (name, d, colr) in enumerate([("기준 10MB (Spark 기본값)", BEFORE, "#9a9994"),
                                     ("기준 64MB (우리 설계)", AFTER, "#1baf7a")]):
    vs = [d[(100, l, "q5")]["sec"] for l in ["parquet", "bucketed"]]
    sh = [d[(100, l, "q5")]["shufGB"] for l in ["parquet", "bucketed"]]
    xs = x2 + (i - 0.5) * 0.36
    ax.bar(xs, vs, 0.34, color=colr, label=name)
    for xi, v, g in zip(xs, vs, sh):
        ax.text(xi, v + 0.6, f"{v:.1f}s\n셔플 {g:.1f}GB", ha="center", va="bottom", fontsize=8.5)
ax.set_xticks(x2); ax.set_xticklabels(["parquet", "bucketed"]); ax.set_ylim(0, 34)
ax.set_ylabel("Q5 실행 시간 (초)"); ax.grid(axis="x", visible=False)
ax.legend(frameon=False, loc="upper right")
ax.set_title("그림 5. 작은 테이블 복제 기준에 따른 SF100 Q5", loc="left")
save(fig, "f5_broadcast")

# 6. node scaling at SF100
NODES = [1, 2, 4]
fig, axes = plt.subplots(1, 3, figsize=(10, 3.3), sharey=True)
for ax, q in zip(axes, Q):
    ax.plot(NODES, NODES, ls="--", color="#9a9994", lw=1, label="이상적 (노드 수만큼)")
    for l in ["parquet", "bucketed"]:
        base = EX[1][(100, l, q)]["sec"]
        ys = [base / EX[n][(100, l, q)]["sec"] for n in NODES]
        ax.plot(NODES, ys, color=COL[l], marker=MK[l], lw=2, ms=6, label=l)
    ends = {l: EX[1][(100, l, q)]["sec"] / EX[4][(100, l, q)]["sec"] for l in ["parquet", "bucketed"]}
    for l, v in ends.items():
        up = v >= max(ends.values())
        ax.annotate(f"×{v:.1f}", (4, v), xytext=(4, 6 if up else -12), textcoords="offset points", fontsize=8.5)
    ax.set_xticks(NODES); ax.set_xlim(0.7, 4.8); ax.set_title(q.upper()); ax.set_xlabel("노드(executor) 수")
axes[0].set_ylabel("노드 1개 대비 속도 향상 (배)"); axes[0].legend(frameon=False, loc="upper left", fontsize=8.5)
title(fig, "그림 6. 노드 수 확장 (SF100, 노드당 4코어·8GB)")
save(fig, "f6_nodes")

# 7. node memory vs spill (Q18 hypothesis)
levels = ["8g", "4g", MEM_LOW]
fig, axes = plt.subplots(1, 2, figsize=(9, 3.2), sharey=True)
for ax, q in zip(axes, ["q5", "q18"]):
    lays = ["parquet", "bucketed"] + (["text"] if q == "q18" else [])
    for i, l in enumerate(lays):
        xs = np.arange(3) + (i - (len(lays) - 1) / 2) * 0.25
        for xi, lv in zip(xs, levels):
            cell = MEM[lv].get((100, l, q))
            if cell is None:
                ax.text(xi, 0.25, "×\n실패", ha="center", va="bottom", fontsize=8.5, color="#c0392b")
                continue
            ax.bar(xi, cell["spillGB"], 0.23, color=COL[l], label=l if lv == "8g" else None)
            ax.text(xi, cell["spillGB"] + 0.2, f"{cell['spillGB']:.1f}", ha="center", fontsize=8)
    ax.set_xticks(range(3)); ax.set_xticklabels([f"노드당 {lv}" for lv in levels])
    ax.set_title(q.upper()); ax.grid(axis="x", visible=False)
axes[0].set_ylabel("디스크로 넘친 양 = spill (GB)")
h, lb = axes[1].get_legend_handles_labels(); axes[1].legend(h, lb, frameon=False, loc="upper left")
title(fig, "그림 7. 노드 메모리를 줄였을 때 디스크로 넘치는 양 (SF100, 노드 4개)")
save(fig, "f7_memory")

# 8. storage size and load time
fig, axes = plt.subplots(1, 2, figsize=(9, 3.1))
for i, l in enumerate(LAY):
    vs = [loads[(sf, l)][1] / 2**30 for sf in SF]
    xs = np.arange(4) + (i - 1) * W
    axes[0].bar(xs, vs, W - 0.02, color=COL[l], label=l)
    for xi, v in zip(xs, vs):
        if v > 5:
            axes[0].text(xi, v + 1.5, f"{v:.0f}", ha="center", fontsize=8)
    if l != "text":
        vs = [loads[(sf, l)][0] for sf in SF]
        xs = np.arange(4) + (i - 1.5) * W
        axes[1].bar(xs, vs, W - 0.02, color=COL[l], label=l)
        bar_labels(axes[1], xs, vs, lambda v: f"{v:.0f}", 3)
for ax in axes:
    ax.set_xticks(range(4)); ax.set_xticklabels([f"SF{sf}" for sf in SF])
    ax.grid(axis="x", visible=False); ax.legend(frameon=False)
axes[0].set_title("저장 크기 (GB, 8개 테이블 합)", loc="left")
axes[1].set_title("변환(적재) 시간 (초)", loc="left")
title(fig, "그림 8. 저장 방식별 저장 크기와 변환 시간 (text는 원본 그대로 등록만 함)")
save(fig, "f8_storage")


# ---------- document ----------
doc = Document()
st = doc.styles["Normal"]; st.font.name = "맑은 고딕"; st.font.size = Pt(10.5)
st.element.rPr.rFonts.set(qn("w:eastAsia"), "맑은 고딕")
for sec in doc.sections:
    sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = Cm(2.0)


def H(t, lvl=1):
    doc.add_heading(t, lvl)


def P(t, italic=False):
    p = doc.add_paragraph(); r = p.add_run(t); r.italic = italic
    return p


def B(t, bold=""):
    p = doc.add_paragraph(style="List Bullet")
    if bold:
        p.add_run(bold).bold = True
    p.add_run(t)


def shade(cell, fill):
    pr = cell._tc.get_or_add_tcPr(); sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), fill); pr.append(sh)


def T(header, rows, hl=None):
    t = doc.add_table(rows=1, cols=len(header)); t.style = "Table Grid"
    for i, h in enumerate(header):
        c = t.rows[0].cells[i]; c.text = ""; c.paragraphs[0].add_run(str(h)).bold = True; shade(c, "E8EEF7")
    for ri, row in enumerate(rows):
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = str(v)
            if hl and hl(ri, i):
                for r in cells[i].paragraphs[0].runs:
                    r.bold = True
                shade(cells[i], "E3F5EC")
    for row in t.rows:
        for c in row.cells:
            for p in c.paragraphs:
                for r in p.runs:
                    r.font.size = Pt(9.5)
    doc.add_paragraph()


def IMG(name, cap=None):
    doc.add_picture(str(CHARTS / f"{name}.png"), width=Cm(16.5))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    if cap:
        p = doc.add_paragraph(); r = p.add_run(cap); r.italic = True; r.font.size = Pt(9)
        r.font.color.rgb = RGBColor(0x52, 0x51, 0x4E)


fmt = lambda v: f"{v:.2f}" if v < 10 else f"{v:.1f}"
x_text = lambda q, l: s(100, "text", q) / s(100, l, q)
n_ok = checks22["OK"]; n_all = sum(checks22.values())
mem_low_fail = [k for k in [("parquet", "q18"), ("text", "q18")] if (100, *k) not in MEM[MEM_LOW]]

doc.add_heading("TPC-H 실험 결과 정리", 0)
P("Team 8 · 빅데이터(CAS4121) · 측정 2026-10-28 · 최종 설계(v2) 기준", italic=True)
P("지금까지 돌린 실험이 무엇이고 결과가 어떻게 나왔는지 한곳에 모은 정리 문서입니다(보고서 아님). "
  "M1에서 찾은 데이터·쿼리의 특징을 빅데이터 설계 결정으로 옮기고, 그 결정이 실제로 효과가 있었는지를 확인하는 순서로 정리했습니다.")

H("0. 한눈에 보는 결론")
B(f" 22개 TPC-H 쿼리를 모두 실행했고, SF1에서 3가지 저장 방식 모두 21개가 공식 정답과 일치했습니다 (Q17은 0.03 차이).", "시스템이 전체 워크로드를 정확히 처리.")
B(f" SF10→SF100(데이터 10배)에서 실행 시간은 약 7~11배. 데이터 크기에 거의 비례해서 늘고 갑자기 폭증하는 구간이 없습니다.", "데이터 확장성.")
B(f" SF100에서 text 대비 parquet은 약 {x_text('q1','parquet'):.1f}배(Q1), bucketed는 Q5 {x_text('q5','bucketed'):.1f}배 · Q18 {x_text('q18','bucketed'):.1f}배 빠릅니다.", "저장 방식이 가장 큰 변수.")
B(f" orderkey 버킷팅으로 SF100 Q18의 셔플이 {s(100,'parquet','q18','shufGB'):.1f}GB → {s(100,'bucketed','q18','shufGB'):.2f}GB로 줄었습니다.", "데이터 배치(버킷팅)가 노드 간 이동을 없앰.")
B(f" 노드를 1→4개로 늘리면 2.1~2.9배 빨라집니다(1→2개는 거의 2배).", "노드 수 확장성.")
B(" 노드 메모리를 줄이면 parquet·text의 Q18은 디스크로 넘치기 시작하지만, 버킷팅한 Q18은 영향이 없습니다.", "M1의 메모리 가설 확인.")

H("1. 시스템 구성")
T(["계층", "구성", "역할"], [
    ["저장", "HDFS (NameNode + DataNode, 복제 1)", "데이터를 블록 단위로 나눠 저장하는 분산 파일 시스템"],
    ["메타데이터", "Hive 메타스토어", "테이블 이름 ↔ 파일 위치·스키마·통계 관리"],
    ["처리", "Spark SQL, Standalone 클러스터: 마스터 1 + 워커(노드) 4개", "SQL을 작업으로 쪼개 여러 노드가 동시에 처리"],
    ["노드 구성", "노드당 4코어 · 메모리 8GB (드라이버 4GB)", "총 16코어 · 32GB"],
    ["데이터", "TPC-H dbgen, SF 1 / 10 / 30 / 100", "SF100 ≈ 원본 text 107GB, 8억 6천만 행"],
    ["측정", "쿼리당 5회 실행, 1회차(워밍업) 제외 중앙값", "실행 시간, 읽은 양, 셔플 양, spill 기록"],
])
P("모든 노드는 한 대의 Mac Studio(64GB) 안에서 별도 프로세스로 실행했습니다. 실제 여러 대 클러스터와 같은 구조(노드끼리 데이터를 주고받는 방식)로 동작하지만, 디스크와 메모리는 한 대의 것을 나눠 씁니다.")

H("M1 분석 → 설계 결정", 2)
T(["M1에서 발견한 것", "설계 결정"], [
    ["SF100이면 약 100GB로 한 대 메모리에 담기 어려움", "HDFS 분산 저장 + 여러 노드 분산 처리"],
    ["쿼리는 많은 행을 읽지만 열은 일부만 사용 (Q1: 16개 중 7개)", "Parquet 열 지향 저장 (필요한 열만 읽음, 압축)"],
    ["LINEITEM + ORDERS가 데이터의 83%, 둘의 orderkey 조인이 22개 중 10개 쿼리", "두 테이블을 orderkey로 버킷팅 + 키 순서로 정렬해 저장 → 같은 주문은 같은 칸에"],
    ["NATION·REGION·SUPPLIER처럼 작은 테이블은 모든 노드에 복사해도 비용이 작음", "작은 테이블 복제(broadcast) 기준을 Spark 기본 10MB → 64MB로 설정 (필터 후 SUPPLIER ≈ 수 MB, M1 표 6)"],
    ["Q18은 주문 1.5억 개를 그룹으로 묶어 메모리를 많이 씀", "버킷팅으로 같은 주문을 한 노드에 모아 집계 → 셔플·메모리 부담 감소"],
    ["데이터가 균등 분포 (skew 없음)", "키 해시로 나누면 노드마다 일이 고르게 배분됨 → 별도 대책 불필요"],
])
H("세 가지 저장 방식 (실험군)", 2)
T(["저장 방식", "설명"], [
    ["text", "dbgen이 만든 텍스트 파일 그대로 (기준선)"],
    ["parquet", "모든 테이블을 Parquet(열 지향, 압축)으로 변환"],
    ["bucketed", "Parquet + LINEITEM·ORDERS를 orderkey 기준 버킷으로 나눠 정렬 저장. 버킷 수 = max(16, 8×SF) → 16/80/240/800"],
])

H("2. 무엇을 실험했나")
T(["실험", "조건", "보는 것"], [
    ["① 정확성", "22개 쿼리 × 3 저장 방식, SF1", "공식 정답과 일치 여부"],
    ["② 데이터 확장", "SF 1/10/30/100 × 3 저장 방식 × Q1·Q5·Q18, 5회", "실행 시간, 읽은 양, 셔플"],
    ["③ 작은 테이블 복제 기준", "SF100 Q5, 기준 10MB vs 64MB", "셔플·시간 변화"],
    ["④ 노드 수 확장", "SF100 (및 SF30), 노드 1/2/4개 × parquet·bucketed, 3회", "노드 1개 대비 속도 향상"],
    ["⑤ M1 가설 검증: 메모리", f"SF100, 노드 메모리 8g / 4g / {MEM_LOW}, 3회", "디스크로 넘치는 양(spill)"],
])

H("3. 실험 ① 정확성: 22개 쿼리")
P(f"SF1에서 22개 쿼리 × 3가지 저장 방식 = {n_all}개 실행 중 {n_ok}개가 공식 정답과 소수점 둘째 자리까지 일치했습니다. "
  "나머지는 모두 Q17(3개)로, 348406.05 vs 정답 파일 348406.02의 차이(0.00001%)입니다. TPC-H 규격은 평균·비율 값에 1% 오차를 허용하므로 22개 모두 규격상 통과입니다.")
P("깊이 분석하는 쿼리는 M1에서 고른 Q1(대량 스캔)·Q5(다중 조인)·Q18(대량 그룹 집계) 3개입니다.")

H("4. 실험 ② 데이터 확장 (SF 1 → 100)")
IMG("f1_scale", "양쪽 축 모두 로그 눈금. 기울기가 1에 가까우면 데이터 크기에 비례해서 늘어난다는 뜻입니다.")
rows = []
for q in Q:
    for l in LAY:
        rows.append([q.upper(), l] + [fmt(s(sf, l, q)) for sf in SF] + [f"{s(100, l, q) / s(10, l, q):.1f}배"])
best = lambda ri, i: 2 <= i <= 5 and float(rows[ri][i]) == min(float(rows[ri - ri % 3 + j][i]) for j in range(3))
T(["쿼리", "저장 방식", "SF1", "SF10", "SF30", "SF100", "SF10→100"], rows, hl=best)
P("단위: 초. 초록 칸 = 그 쿼리·SF에서 가장 빠른 저장 방식.")
IMG("f2_sf100")
B(" 조인이 없어서 parquet과 bucketed가 같습니다. 필요한 7개 열만 읽는 열 지향 저장 덕분에 text보다 약 3배 빠릅니다.", "Q1:")
B(" bucketed가 가장 빠릅니다. 큰 두 테이블의 조인은 버킷끼리 맞추고, 작은 테이블은 모든 노드에 복사해서 데이터 이동을 최소화했기 때문입니다.", "Q5:")
B(" bucketed가 가장 빠릅니다. 주문별 집계와 ORDERS⋈LINEITEM 조인이 모두 orderkey라 버킷과 정확히 맞습니다.", "Q18:")
B(" SF1(약 1GB)은 쿼리가 1초 안팎이라 작업을 노드에 나눠 보내는 고정 비용이 상대적으로 큽니다. 분산 처리의 이점은 데이터가 클수록 드러납니다.", "작은 데이터:")

H("5. 저장 방식의 효과: 읽는 양과 저장 크기")
IMG("f3_read")
B(f" text Q18은 SF100에서 {s(100,'text','q18','inGB'):.0f}GB를 읽습니다. LINEITEM(약 74GB)을 서브쿼리와 본 쿼리에서 두 번 읽기 때문입니다(M1 예측과 일치).", "LINEITEM 두 번 읽기:")
B(f" 같은 Q18을 parquet은 {s(100,'parquet','q18','inGB'):.1f}GB만 읽습니다. 필요한 열만, 압축된 상태로 읽기 때문입니다.", "열 지향 저장:")
IMG("f8_storage")
B(" Parquet은 text의 약 1/3 크기입니다(SF100: 107GB → 33GB).", "저장 공간:")
B(" 변환은 한 번만 하면 됩니다. SF100 bucketed 변환(약 4분)은 text Q18 한 번 실행보다 짧고, 이후 모든 쿼리가 빨라집니다.", "변환 비용:")

H("6. 데이터 이동(셔플)과 작은 테이블 복제")
IMG("f4_shuffle")
T(["쿼리", "저장 방식", "SF1", "SF10", "SF30", "SF100"],
  [[q.upper(), l] + [f"{s(sf, l, q, 'shufGB'):.2f}" for sf in SF] for q in ["q5", "q18"] for l in LAY])
P("단위: 셔플 GB. Q1은 모든 경우 1MB 미만.")
B(" 버킷팅으로 주문별 집계와 ORDERS⋈LINEITEM 조인이 노드 간 이동 없이 처리됩니다. SF1에서는 0, SF100에서도 0.15GB.", "Q18 bucketed:")
B(" Q5는 orderkey 외에 custkey·suppkey로도 조인합니다. 이 조인들은 버킷 키가 아니라서 데이터가 커지면 이동이 생깁니다. 그래도 parquet의 1/10 이하입니다.", "Q5 bucketed:")
H("실험 ③ 작은 테이블 복제 기준", 2)
IMG("f5_broadcast", "같은 기계·같은 데이터에서 기준만 바꿔 측정(단일 프로세스 실행).")
b, a = BEFORE[(100, "bucketed", "q5")], AFTER[(100, "bucketed", "q5")]
B(f" Spark 기본 기준(10MB)에서는 SF100의 SUPPLIER가 기준을 넘어 '복사' 대신 '양쪽 데이터를 섞어 맞추는' 방식(셔플 조인)으로 처리됐습니다. 그 결과 1994년 주문의 품목 약 9천만 행이 노드 사이를 이동했습니다.", "문제:")
B(f" M1 표 6에서 계산한 필터 후 크기를 근거로 기준을 64MB로 올리자, bucketed Q5가 {b['sec']:.1f}초 → {a['sec']:.1f}초, 셔플 {b['shufGB']:.1f}GB → {a['shufGB']:.1f}GB로 줄었습니다.", "결과:")
q5plan = {(r["sf"], r["layout"]): r for r in plans if r["query"] == "q5"}
T(["SF", "복사 방식 조인 (broadcast)", "셔플 방식 조인 (sort-merge)"],
  [[sf, q5plan[(str(sf), "bucketed")]["BroadcastHashJoin"], q5plan[(str(sf), "bucketed")]["SortMergeJoin"]] for sf in SF])
P("bucketed Q5의 최종 실행 계획에서 조인 5개가 어떤 방식으로 처리됐는지. 데이터가 커질수록 '복사' 조인이 줄고 '셔플' 조인이 늘어납니다.")

H("7. 실험 ④ 노드 수 확장")
IMG("f6_nodes")
NODES = [1, 2, 4]
T(["SF", "저장 방식", "쿼리", "노드 1개", "노드 2개", "노드 4개", "1→4개 향상"],
  [[sf, l, q.upper()] + [fmt(EX[n][(sf, l, q)]["sec"]) for n in NODES]
   + [f"×{EX[1][(sf, l, q)]['sec'] / EX[4][(sf, l, q)]['sec']:.1f}"]
   for sf in (30, 100) for l in ["parquet", "bucketed"] for q in Q])
P("단위: 초 (3회 중 워밍업 제외 중앙값). 노드 하나 = 4코어 · 8GB.")
B(" 노드 1→2개에서는 대부분 거의 2배 빨라집니다. 일이 노드마다 고르게 나뉜다는 뜻입니다(데이터가 균등 분포라는 M1 분석과 일치).", "선형에 가까운 구간:")
B(" 2→4개에서는 이득이 줄어듭니다. 이 실험의 노드들은 한 대의 기계 안에서 디스크와 메모리를 나눠 쓰기 때문에, 노드를 늘려도 공유 자원은 늘지 않습니다. 실제 여러 대 클러스터라면 저장 공간과 메모리도 함께 늘어납니다.", "이득이 줄어드는 구간:")
B(" bucketed Q5는 노드 1개에서도 이미 빨라서(셔플이 적음) 확장 배수가 작게 나옵니다. 절대 시간은 모든 노드 수에서 bucketed가 가장 빠릅니다.", "bucketed Q5:")

H("8. 실험 ⑤ M1 가설 검증: Q18의 메모리 부담")
P("M1은 Q18이 주문 1.5억 개의 합계를 메모리에 들고 있어야 해서 메모리가 병목이 될 것이라고 예측했습니다. 노드당 메모리를 줄여, 메모리가 모자랄 때 디스크로 넘치는 양(spill)을 확인했습니다.")
IMG("f7_memory")
mrows = []
for q in ["q5", "q18"]:
    for l in LAY:
        if l == "text" and q == "q5":
            continue
        row = [q.upper(), l]
        for lv in levels:
            c = MEM[lv].get((100, l, q))
            row.append("실행 실패 (메모리 부족)" if c is None else f"{c['sec']:.1f}초 / {c['spillGB']:.1f}GB")
        mrows.append(row)
T(["쿼리", "저장 방식"] + [f"노드당 {lv}" for lv in levels], mrows)
P("칸 형식: 실행 시간 / 디스크로 넘친 양(spill). text는 Q18만 측정.")
B(" 메모리를 줄일수록 parquet·text의 Q18은 디스크로 넘치는 양이 커지고 느려집니다. M1의 예측대로 Q18은 메모리를 많이 쓰는 쿼리입니다.", "가설 확인:")
B(" 버킷팅한 Q18은 메모리를 줄여도 넘치는 양이 0이고 시간도 거의 같습니다. 같은 주문의 품목이 이미 한곳에 정렬돼 있어서, 큰 중간 결과를 메모리에 쌓을 필요가 없기 때문입니다.", "버킷팅의 효과:")
if mem_low_fail:
    B(f" 노드당 {MEM_LOW}에서는 parquet·text의 Q18이 메모리 부족으로 실행 자체가 실패했습니다(반복 측정에서도 동일). 같은 조건에서 bucketed는 정상 실행됐습니다.", "메모리가 크게 부족하면:")

H("9. 측정의 한계")
B(" 모든 노드가 한 대의 기계 안에 있어서 노드 간 이동이 실제 네트워크를 타지 않습니다. 실제 여러 대 클러스터에서는 셔플 비용이 더 크므로, 셔플을 줄인 버킷팅의 효과는 더 커질 것으로 예상됩니다.", "단일 기계:")
B(" 워밍업 후 측정이라 데이터가 메모리(파일 캐시)에 올라간 상태의 결과입니다.", "워밍업 기준:")
B(" 노드 수·메모리 실험은 3회(워밍업 제외 2회 중앙값)라 본 측정(5회)보다 잡음이 조금 큽니다.", "반복 횟수:")

H("10. 데이터 위치")
T(["파일", "내용"], [
    ["~/tpch-m2/results/hdfs_v2/timings.csv", "최종 설계 측정 전체 (tag: v2 / exec1·2·4 / emem4g·3g·2g …)"],
    ["~/tpch-m2/results/hdfs_v2/plans_v2.csv, plans_v2/", "최종 실행 계획"],
    ["~/tpch-m2/results/hdfs/timings.csv", "설계 전 측정(v1)·복제 기준 비교(tune_base / tune_bc64)·22개 쿼리 검증(all22)"],
    ["~/tpch-m2/results/hdfs/load_times.csv", "테이블별 변환 시간·크기"],
    ["~/tpch-m2/results/hdfs_v2/charts/", "이 문서의 그림"],
])
out = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "TPC-H_실험결과_정리.docx")
doc.save(out)
print("saved", out)
