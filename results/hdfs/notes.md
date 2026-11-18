# 측정 메모 (HDFS)

- 2026-10-28 15:16 — SF30, text 레이아웃, Q18 run 1에서 `java.lang.OutOfMemoryError: Java heap space`로 실패.
  설정: local[*] (16코어), spark.driver.memory=8g. 직전 Q5(text)는 spill 2.4~2.5GB로 완료.
  로그: logs/sf30_mem8g_oom.log. 이 시점까지의 결과는 timings.csv의 tag=mem8g.
- 이후 본 측정(tag=scale)은 spark.driver.memory=32g로 SF 1/10/30/100 전부 재측정.
