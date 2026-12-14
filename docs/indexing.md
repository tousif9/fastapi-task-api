# Indexing the search query

`GET /tasks?search=word` runs this SQL:

```sql
SELECT id, title, done FROM tasks WHERE title ILIKE '%word%' ORDER BY id;
```

A normal B-tree index cannot help here, because the pattern starts with `%`. Postgres has to read every row. A **trigram index** (`pg_trgm`) splits each title into 3-letter pieces, so Postgres can jump straight to the rows that contain the search word.

## Test setup

- PostgreSQL 16, a copy of the `tasks` table seeded with **200,004 rows** (`generate_series`), then `ANALYZE`
- Query: `title ILIKE '%mpu3312%'` (1 matching row)
- Each query was run once to warm the cache, then measured with `EXPLAIN ANALYZE`

## Before: no index on `title`

```text
                                                        QUERY PLAN                                                         
---------------------------------------------------------------------------------------------------------------------------
 Gather Merge  (cost=3834.84..3836.22 rows=12 width=24) (actual time=44.464..46.487 rows=1 loops=1)
   Workers Planned: 1
   Workers Launched: 1
   ->  Sort  (cost=2834.83..2834.86 rows=12 width=24) (actual time=42.680..42.682 rows=0 loops=2)
         Sort Key: id
         Sort Method: quicksort  Memory: 25kB
         Worker 0:  Sort Method: quicksort  Memory: 25kB
         ->  Parallel Seq Scan on tasks  (cost=0.00..2834.62 rows=12 width=24) (actual time=42.638..42.639 rows=0 loops=2)
               Filter: (title ~~* '%mpu3312%'::text)
               Rows Removed by Filter: 100002
 Planning Time: 0.386 ms
 Execution Time: 46.562 ms
(12 rows)
```

## The index

```sql
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE INDEX idx_tasks_title_trgm ON tasks USING gin (title gin_trgm_ops);
```

## After

```text
                                                             QUERY PLAN                                                              
-------------------------------------------------------------------------------------------------------------------------------------
 Sort  (cost=129.31..129.36 rows=20 width=24) (actual time=0.082..0.083 rows=1 loops=1)
   Sort Key: id
   Sort Method: quicksort  Memory: 25kB
   ->  Bitmap Heap Scan on tasks  (cost=55.89..128.88 rows=20 width=24) (actual time=0.065..0.066 rows=1 loops=1)
         Recheck Cond: (title ~~* '%mpu3312%'::text)
         Heap Blocks: exact=1
         ->  Bitmap Index Scan on idx_tasks_title_trgm  (cost=0.00..55.89 rows=20 width=0) (actual time=0.044..0.044 rows=1 loops=1)
               Index Cond: (title ~~* '%mpu3312%'::text)
 Planning Time: 0.821 ms
 Execution Time: 0.165 ms
(10 rows)
```

## Result

| | Plan | Execution time |
| --- | --- | --- |
| Before | Parallel Seq Scan (read and filtered 200,004 rows) | 46.562 ms |
| After | Bitmap Index Scan on `idx_tasks_title_trgm` | 0.165 ms |

The same query became about **280 times faster**. The trade-off: every insert and update now also updates the index, and the index takes disk space. For a task list that is searched far more often than it is written, that trade is worth it. Both statements are in `db/init.sql`, so every new database gets the index.
