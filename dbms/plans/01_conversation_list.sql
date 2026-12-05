-- CP4 plan: fetch the newest active conversations for one user.
-- Run after loading the CP4 fixture with dbms/plans/00_benchmark_fixture.sql.
EXPLAIN (ANALYZE, BUFFERS, VERBOSE, SETTINGS)
SELECT conversation_id, title, model_id, is_archived, created_at, updated_at
FROM conversations
WHERE user_id = '00000000-0000-4000-8000-000000000001'
  AND is_archived = FALSE
ORDER BY updated_at DESC
LIMIT 50;
