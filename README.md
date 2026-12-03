# TPC-H 빅데이터 시스템 — Team 8 (Big Data, CAS4121)

TPC-H 데이터와 쿼리로 end-to-end 빅데이터 시스템을 설계·구축하고, 데이터 크기(SF 1 → 100)와 노드 수에 따른 성능을 측정한 팀 프로젝트입니다.

| 마일스톤 | 내용 | 문서 |
|---|---|---|
| M1 | 대상 데이터·워크로드 분석 | [`docs/Team8_Milestone1_Report.pdf`](docs/Team8_Milestone1_Report.pdf) |
| M2 | 시스템 아키텍처 설계 및 구축 | [`docs/Team8_Milestone2_Report.pdf`](docs/Team8_Milestone2_Report.pdf) |
| M3 | 성능 분석·확장성 실험 | 실험 결과: [`docs/TPC-H_실험결과_정리.docx`](docs/TPC-H_실험결과_정리.docx) |

시스템 구조와 쿼리를 그림으로 설명한 문서: [`docs/TPC-H_시스템_한눈에보기.docx`](docs/TPC-H_시스템_한눈에보기.docx)

## 시스템 구성

| 계층 | 구성 |
|---|---|
| 저장 | HDFS (단일 노드 NameNode + DataNode, 복제 1) |
| 메타데이터 | Hive 메타스토어 (내장 Derby) |
| 처리 | Spark SQL 4.0.1, Standalone 클러스터: 마스터 1 + 워커(노드) 4개, 노드당 4코어 · 8GB |
| 데이터 | TPC-H dbgen, SF 1 / 10 / 30 / 100 (SF 100 ≈ 107GB) |

M1 분석에서 나온 설계 결정:

| M1에서 발견한 것 | 설계 결정 |
|---|---|
| SF 100이면 약 100GB — 한 대 메모리에 담기 어려움 | HDFS 분산 저장 + 여러 노드 분산 처리 |
| 많은 행을 읽지만 열은 일부만 사용 (Q1: 16개 중 7개) | Parquet 열 지향 저장 |
| LINEITEM ⋈ ORDERS(orderkey)가 22개 중 10개 쿼리, 두 테이블이 데이터의 83% | 두 테이블을 orderkey로 버킷팅 + 정렬 저장 |
| NATION·REGION·SUPPLIER 같은 작은 테이블은 복사 비용이 작음 | 작은 테이블 복제(broadcast) 기준 10MB → 64MB |

비교한 저장 방식: `text`(dbgen 원본, 기준선) · `parquet` · `bucketed`(Parquet + LINEITEM·ORDERS orderkey 버킷, 버킷 수 max(16, 8×SF)).

## 주요 결과 (SF 100, 노드 4개)

| 쿼리 | text | parquet | bucketed |
|---|---|---|---|
| Q1 (대량 스캔) | 82.9초 | 25.7초 | 25.2초 |
| Q5 (6개 테이블 조인) | 67.4초 | 19.7초 | **8.1초** |
| Q18 (1.5억 그룹 집계) | 111.4초 | 33.0초 | **19.2초** |

- SF 1에서 22개 쿼리 중 21개가 공식 정답과 일치 (3가지 저장 방식 모두). Q17은 348406.05로 정답 파일(348406.02)과 0.03 차이
- SF 10 → 100(10배)에서 실행 시간 약 7~11배 — 데이터 크기에 거의 비례
- 노드 1 → 4개에서 2.1~3.1배 빨라짐
- 버킷팅으로 Q18의 노드 간 데이터 이동(셔플) 8.8GB → 0.15GB, 노드 메모리를 줄여도 버킷 Q18은 spill 0

자세한 내용과 그래프는 [`docs/TPC-H_실험결과_정리.docx`](docs/TPC-H_실험결과_정리.docx).

## 폴더 구조

```
src/            common.py (스키마·경로·SparkSession), load_tables.py (테이블 등록·변환),
                run_queries.py (쿼리 실행·지표 기록·정답 검증), explain_plans.py (실행 계획 분석)
queries/        q1~q22.sql (qgen -d 검증용 파라미터, Spark SQL 문법)
scripts/        setup.sh, env.sh, gen_data.sh, hdfs.sh, standalone.sh, run_all.sh,
                scale_sweep.sh, experiments.sh, tuning*.sh, v2_all.sh, v2_mem_extra.sh
conf/           hadoop/ (HDFS 설정), log4j2.properties
tools/          report_v2.py, update_overview.py (그래프·문서 생성), requirements.txt
results/
  hdfs_v2/      최종 설계 측정 (timings.csv, plans_v2/, charts/)
  hdfs/         설계 전 측정(v1, 단일 프로세스), 튜닝 비교(tune_*), 22개 쿼리 검증(all22), load_times.csv
  local/, calib/, macbook/   초기 측정 (로컬 디스크 / 맥북)
docs/           M1·M2 보고서, 실험 결과 정리, 시스템 한눈에 보기
```

`timings.csv`의 `tag` 열: `v2`(본 측정) · `exec1/2/4`(노드 수) · `emem<N>g`(노드 메모리) · `all22`(22개 쿼리 검증) · `scale`(v1 본 측정).
각 쿼리는 여러 번 실행하고 1회차(워밍업)를 뺀 중앙값을 사용합니다.

## 실행 방법

macOS(Homebrew) 또는 Ubuntu 기준.

```bash
scripts/setup.sh                  # 최초 1회: JDK 17, venv(PySpark 4.0.1), dbgen 빌드
brew install hadoop               # HDFS (macOS)
source scripts/env.sh             # 터미널마다

scripts/hdfs.sh format            # 최초 1회
scripts/hdfs.sh start             # HDFS 켜기
scripts/standalone.sh start       # Spark 클러스터(마스터 1 + 워커 4) 켜기

scripts/run_all.sh 1              # SF 1: 생성 → HDFS 업로드 → 3가지 저장 방식 적재 → 쿼리 실행
scripts/v2_all.sh                 # 최종 설계 실험 전체 (SF 1~100이 적재돼 있어야 함)

scripts/standalone.sh stop; scripts/hdfs.sh stop
```

개별 실행 예:
```bash
python src/run_queries.py --sf 100 --layout bucketed --queries q1,q5,q18 --runs 5 \
    --master spark://127.0.0.1:7077 --driver-memory 4g \
    --conf spark.executor.cores=4 --conf spark.cores.max=16 --conf spark.executor.memory=8g \
    --conf spark.sql.autoBroadcastJoinThreshold=64MB
```

SF 100은 원본 텍스트 약 107GB + 변환한 테이블 약 67GB의 디스크 공간이 필요합니다.
