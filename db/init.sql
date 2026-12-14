-- Task API schema for PostgreSQL.
-- Safe to run more than once: Docker runs it when the volume is first created,
-- and the app runs it again on every start-up. Nothing is duplicated or lost.

CREATE TABLE IF NOT EXISTS tasks (
    id    INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,  -- the database hands out ids
    title TEXT    NOT NULL CHECK (length(trim(title)) > 0),  -- the rule is enforced here too, not only in Python
    done  BOOLEAN NOT NULL DEFAULT FALSE                     -- a real boolean, unlike SQLite's 0 / 1
);

CREATE INDEX IF NOT EXISTS idx_tasks_done ON tasks (done);   -- the ?done= filter and /stats

-- ?search= runs "title ILIKE '%word%'". A normal index cannot help with a leading %,
-- but a trigram index can (see docs/indexing.md for EXPLAIN ANALYZE before and after)
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE INDEX IF NOT EXISTS idx_tasks_title_trgm ON tasks USING gin (title gin_trgm_ops);

-- Seed the 3 example tasks only when the table is empty
INSERT INTO tasks (title, done)
SELECT title, done
FROM (VALUES
    ('Buy milk', FALSE),
    ('Finish BE-01 assignment', FALSE),
    ('Read about HTTP status codes', TRUE)
) AS examples (title, done)
WHERE NOT EXISTS (SELECT 1 FROM tasks);
