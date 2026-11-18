-- Analysis only (not a TPC-H query): Q1 with the DECIMAL columns cast to DOUBLE,
-- to measure how much of Q1's time is exact-decimal arithmetic (CPU) rather than reading.
SELECT l_returnflag,
       l_linestatus,
       SUM(CAST(l_quantity AS DOUBLE))                                       AS sum_qty,
       SUM(CAST(l_extendedprice AS DOUBLE))                                  AS sum_base_price,
       SUM(CAST(l_extendedprice AS DOUBLE) * (1 - CAST(l_discount AS DOUBLE)))  AS sum_disc_price,
       SUM(CAST(l_extendedprice AS DOUBLE) * (1 - CAST(l_discount AS DOUBLE))
           * (1 + CAST(l_tax AS DOUBLE)))                                    AS sum_charge,
       AVG(CAST(l_quantity AS DOUBLE))                                       AS avg_qty,
       AVG(CAST(l_extendedprice AS DOUBLE))                                  AS avg_price,
       AVG(CAST(l_discount AS DOUBLE))                                       AS avg_disc,
       COUNT(*)                                                              AS count_order
FROM   lineitem
WHERE  l_shipdate <= DATE '1998-12-01' - INTERVAL '90' DAY
GROUP  BY l_returnflag, l_linestatus
ORDER  BY l_returnflag, l_linestatus
