-- C3 SQLite migration 009: agent_outcomes テーブルの撤去（tier-routing 撤去）。
--
-- 変更内容:
--   - agent_outcomes テーブルを DROP
--   - idx_agent_outcomes_cell / idx_agent_outcomes_session インデックスを DROP
--
-- 背景: tier-routing（agent_outcomes を書き読みする Tier 自動ルーティング）を
--   C3 から撤去した。書き手・読み手とも存在しなくなったため、テーブルも撤去する。
-- 後方互換: agent_outcomes に残っていた学習履歴は失われる（参照する機能が無い）。
--   agent_cost_runs（コスト集計）は影響を受けない。

BEGIN;

DROP TABLE IF EXISTS agent_outcomes;
DROP INDEX IF EXISTS idx_agent_outcomes_cell;
DROP INDEX IF EXISTS idx_agent_outcomes_session;

INSERT OR IGNORE INTO schema_migrations (version) VALUES ('009');

COMMIT;
