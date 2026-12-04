# C3 仕様目次（2026-08-05 時点のスナップショット）

> # ⛔ この文書群は凍結されている
>
> **2026-08-05 時点の実測記録であり、実装を変更しても更新しない**（2026-08-05 裁定）。
> **現行仕様として読んではならない。** 日付以降の実装変更は反映されていない。
> （注記 2026-08-10: S2 スライスで dev-workflow の E フェーズ構成が変更された——承認ゲートは 9 個・E-1/E-2 は実行ステップ化・E-3 統合裁定が新設。本文書群の E 関連記述はすべて旧構成である。凍結裁定は S2 でも再確認され維持された）
> （注記 2026-08-11: agent 定義 4 本（developer/tester/wt_developer/wt_tester）の Workflow Before 入力源がプロンプト内タスク定義優先へ改訂された（コミット 3e93304・DC-AS-005 是正）。03-agents.md の各「入力」欄は旧記述である）
> （注記 2026-08-13: `report_path_guard.py` の追加と `report_contract_check.py` の検査拡張は 02-hooks.md に未反映である）
> （注記 2026-08-13: tier_autoapply.py のロック機構が非ブロック試行＋ms リトライ（締切 5 秒）へ置換されました。02-hooks.md の tier_autoapply 出力欄と 05-state-db.md §6-11 のロック記述は旧実装（ブロッキング LK_LOCK）を前提としています。plan-report-20260813-104839.md を参照してください）
> （注記 2026-08-14: `.claude/memory/sessions/.gitkeep` と `.claude/tmp/.gitkeep` を新規作成し（既存の `.claude/memory/archive/.gitkeep` は root `.gitignore` 是正により新規に git 追跡対象化）、root `.gitignore` と sdist 設定〔force-include〕を是正したため、06-distribution.md の `[未文書化] #1`・00-index.md の既知問題該当行・05-state-db.md の `.gitkeep` 記述は旧記述である）
> （注記 2026-08-14: permission_handler 一式〔`permission_handler.py` / `permission_handler_toast.py` / `permission_rules.json`〕と `[notify]` extra は v2.72.0 で削除された。02-hooks.md の両 hook の節・登録一覧表の PermissionRequest 行・未検証項目 6/10、06-distribution.md の `.claude/` 直下 6 件の列挙はすべて旧記述である）
> （注記 2026-10-30: v2.83.0 で旧自律機構〔モード行・委任プラン・資源同意・cycles・`mode_line.py`・`session_mode_watch.py`・adapter の `ADAPTER_EXCLUDE_PATTERNS`・`autonomous-mode-onboarding.md`〕を撤去し、自律の opt-in を承認の回答に置き換えた。02-hooks.md の session_mode_watch の節と登録、04-skills.md の autonomous-mode とモード行、05-state-db.md の session.tmp のモード行、06-distribution.md の配布 docs 件数と `ADAPTER_EXCLUDE_PATTERNS` の契約はすべて旧記述である）
> （注記 2026-10-30: `design_review_count_check.py` の追加と `_hook_utils.is_reports_direct_child` の切り出しは 02-hooks.md に未反映である。design-critic の tools への Edit の明示は 03-agents.md に未反映である）
> （注記 2026-12-05: v2.88.0 で recall 自動注入の hook `recall_inject.py`・tier-routing 全体〔`select_tier.py` / `tier_autoapply.py` / `tier_gap_check.py` / `record_agent_outcome.py` / `record-protocol.md`〕・`c3 tier`・`c3 metrics` の差し戻しの傾向と手戻りコストと `--months`・DB テーブル `agent_outcomes`・`C3_TASK_ID` マーカー・セッションファイルの `tier-routing複雑度:` 行を撤去し、`c3 metrics` は事前検出実績と Agent 別コストの 2 セクションになった。01-cli.md の `c3 tier` と `c3 metrics` の節・サブコマンド数、02-hooks.md の `recall_inject` / `select_tier` / `tier_autoapply` / `tier_gap_check` の節と登録、03-agents.md の tier-routing と `C3_TASK_ID` の記述、04-skills.md の tier-routing 記録手順、05-state-db.md の `agent_outcomes` と `tier_selection.json` と `tier_autoapply.jsonl` の記述、06-distribution.md の `tier_selection.json` の記述はすべて旧記述である）
>
> ### なぜ凍結するのか
>
> 1. **維持が目的と逆行する。** 本文書群は 2,528 行あり、維持対象にすると
>    「規約の統廃合＝文書量を減らす」という棚卸しの本題と正面から衝突する
> 2. **目的が本質的に一時点のもの。** これは削除判定の**入力**として作られた
>    （`.dev/pivot-20260805.md` §0-4 の `[済] 仕様の外在化`）。旗 118 件は
>    消費されて作業項目になる性質のもので、消費されたら陳腐化するのが正常
> 3. **「乖離を記録した文書」は乖離が直ると自分が陳腐化する。** 実装を直すたびに
>    本文書を直す連鎖に入り、pivot §1 で打ち切った「是正が是正を呼ぶ」ループを再演する
> 4. **現在の姿は機械生成できる。** `src/c3/refgraph.py`（参照抽出器）と
>    `scripts/refgraph_query.py`（クエリ層）が**常に現在**の関係を出す。
>    生成器があるのに手書きを維持するのは、書き写しを続けるのと同じ
>
> ### 現在の姿を知りたいときは
>
> - **ファイル間の参照関係**: `src/c3/refgraph.py` + `scripts/refgraph_query.py`
>   （契約: `docs/refgraph-contract.md`）
> - **配布境界**: `src/c3/_excludes.py` の `should_skip` を実行する
> - **hook の登録**: `.claude/settings.json` の `hooks` セクションを読む
> - **CLI**: `c3 --help` を実行する
>
> ### 本文書群を編集してよい唯一の場合
>
> **凍結宣言そのものの修正**のみ。内容の更新はしない。
> 更新したくなったら、それは「新しいスナップショットを別途作る」か
> 「機械生成に置き換える」かの判断であって、本文書の改訂ではない。

- **作成日**: 2026-08-05
- **目的**: 「**現行 C3 は何を入力すると何が出るのか**」を実測ベースで全列挙する（**作成時点**）
- **位置づけ**: 配布元専用の内部資料（`docs/` は wheel にも sdist にも収録されない）

## この文書群が何のためにあるか

C3 は場当たり的対応の積み上がりが実測で確認されており、**作り直しも射程に入れた棚卸し**を行っている。
本目次はその第一歩であり、次の 4 つの用途を同時に持つ。

1. **作り直すべきかの判断材料** — 全体像が無ければ「作り直す方が安いか」を判定できない
2. **「何を捨てるか」の決定の入力** — 死んだコード・読まれないデータ・重複の一覧
3. 作り直す場合の**受け入れ基準**
4. 作り直さない場合の**削除の安全網**

> **これは詳細設計書ではない。** 1 項目 1 行の目次であり、各項目には根拠の `file:line` が付く。
> 読み取れなかったものは「未確認」と明記してあり、**推測で埋めていない**。

## 層別ファイル

| # | 層 | ファイル | 対象 |
|---|---|---|---|
| 01 | CLI | [`01-cli.md`](01-cli.md) | `c3` の全サブコマンド（12）＋ sub-subcommand（6） |
| 02 | hook | [`02-hooks.md`](02-hooks.md) | `.claude/hooks/*.py`（24）＋ `.dev/hooks/*.py`（5） |
| 03 | agent | [`03-agents.md`](03-agents.md) | `.claude/agents/*.md`（14） |
| 04 | skill | [`04-skills.md`](04-skills.md) | `.claude/skills/*/`（17） |
| 05 | state / DB | [`05-state-db.md`](05-state-db.md) | `c3.db`（7 テーブル）／`state/`／`memory/`／`agent-memory/`／`migrations/` |
| 06 | 配布境界 | [`06-distribution.md`](06-distribution.md) | wheel / sdist / `_excludes.py` / `c3 init` / `c3 update` / リリース関所 |

---

## 1. 規模の実測（2026-08-05）

| 区分 | 実測 |
|---|---|
| `src/c3/`（配布 Python・`_template` 除く） | 31 ファイル / **9,414 行** |
| `.claude/hooks/` | 24 ファイル / **7,054 行** |
| **実装 計** | 55 ファイル / **16,468 行** |
| `tests/` | 109 ファイル / **59,990 行**（実装の 3.6 倍） |
| `.claude/skills/*/SKILL.md` | 17 / **4,213 行**（うち `dev-workflow` が **1,246 行 = 29.6%**） |
| `.claude/rules/` + `.claude/docs/` | **6,397 行** |
| `.claude/agents/*.md` | 14 |

## 2. 外部契約の実測（作り直しの可否に直結）

**`.claude/` は 1,901 ファイルあるが、配布されるのは 88 のみ**（`_excludes.should_skip` を実行して実測）。

| 対象 | 規模 | 外部契約か |
|---|---|---|
| `src/c3/` の Python パッケージ（CLI 12 サブコマンド） | 9,414 行 | **契約** |
| `.claude/` のうち配布される分 | **88 ファイル** | **契約** |
| `.claude/` の残り | 1,813 ファイル（`reports/archive`・`memory`・`state`・`agent-memory` 等） | 配布元のみ |
| `tests/` | 59,990 行 | 内部（sdist には入るが利用先の実行経路に載らない） |

> **外に約束しているのは CLI 12 本と 88 ファイル。**
> 生の規模（16,468 行＋文書 11,000 行）が示すより、守るべき契約面は小さい。

## 3. 旗の集計（棚卸しの本命）

各層で「**規約にあるが実体がない**」「**実体はあるが誰も使わない／どこにも書かれていない**」を機械的に拾った。

| 層 | 実体なし | 未文書化 | その他 |
|---|---|---|---|
| CLI | 5 | 16 | — |
| hook | 6 | 5 | 未登録 6（**死んだコードは 0**） |
| agent | — | 9 | 起動元なし 4 / **規範衝突 7** |
| skill | 5 | — | 起動元なし 1 / **重複 16** |
| state / DB | — | 6 | 書き手なし 5 / **読み手なし 8** |
| 配布 | — | 7 | **手動のみ 9** / 三重定義 4 |
| **計** | **16** | **43** | **60** |

**旗の総数 119 件。**

### 旗の意味

| 旗 | 定義 |
|---|---|
| `[実体なし]` | ドキュメント・規約に書かれているが実装が存在しない／到達不能 |
| `[未文書化]` | 実装はあるがどのドキュメントにも記載が無い |
| `[未登録]` | hook ファイルが存在するが `settings*.json` に登録が無い |
| `[起動元なし]` | agent / skill の定義があるがどこからも起動されない |
| `[規範衝突]` | agent 定義の禁止事項と、実際に課される作業が矛盾する |
| `[重複]` | 他の skill / rules / docs と同内容が書かれている |
| `[書き手なし]` / `[読み手なし]` | 状態ファイル・テーブルに書く／読むコードが存在しない |
| `[手動のみ]` | 規約上必須の関所だが CI が自動実行していない |
| `[三重定義]` | `.gitignore` / `_excludes.py` / `hatch_build.py` の同期ルールに関わる重複 |

---

## 4. 親 Claude が一次資料で裏取りした項目

サブエージェントの報告を鵜呑みにせず、決定に効くものは実行・`grep` で確認した。**下記はすべて成立**。

| 発見 | 裏取り方法 | 結果 |
|---|---|---|
| **`c3 list-skills` が構造的に 0 件を返す** | コマンド実行 | `(no skills found)` / exit 0（skill は 17 実在）。`cli_list.py:47` が `.claude/skills/*.md` を glob するが実体は `<name>/SKILL.md` |
| **`agent_runs` は死にテーブル** | SQL ＋ grep | **0 行**・production 参照 **0 件**。`ARCHITECTURE.md:159` は書き込み元を `usage_ingester.py` と記載するが同ファイルに文字列が無い |
| **`consolidated_summary.md`（27KB）に読み手なし** | grep | 参照は書き手 `consolidate_memory.py` と配布除外リスト `_excludes.py` のみ |
| **`memory/archive/*.tmp` に読み手なし** | `ls` ＋ grep | **73 ファイル / 959,059 バイト**。`recall_index.py:429-433` が索引化するのは `sessions/` のみ |
| **`design-critic.md` の自己矛盾** | Read | `:20` が MEMORY.md 追記を指示、`:65` が「report 以外の Write 禁止」。**今日 4 回起動し、実際に片方を破っている** |
| **`wt_systematic-debugger`（122 行）に流入経路なし** | grep 27 件を精査 | 全参照が説明文・写像表・README・CHANGELOG。タスクを生成する指示が存在しない |
| **`settings.local.json` が不在ファイル 3 本を許可** | `ls` | `clear_file_history.py` / `enable_sandbox.py` / `validate_skill_change.py` すべて NOT FOUND |
| **`.claude/commands/` が存在しない** | `ls` ＋ grep | `doc-writer.md:32,64` が起動元として名指し。**同じ記述が `_template/` にもあり配布されている** |
| **`.claude/rules/*.md`（トップレベル）が 0 件** | `find` | 実在は `promoted/index.md` 1 本のみ |
| **`tmp/.gitkeep` / `memory/sessions/.gitkeep` が不在** | `ls` | `KEEP_PATTERNS` に載っているが実体なし |
| **リリース関所 11 件中 CI 自動は 2 件** | `test.yml` ＋ `/CLAUDE.md` §6/§7 | 手動のみ **9 件** |
| **`.claude/` 1,901 中 88 が配布対象** | `should_skip` 実行 | — |

### 訂正した項目

| 当初の報告 | 訂正 |
|---|---|
| 「承認ゲート 10 個の定義に対し実装 23 = 定義と実装の乖離」（skill 層） | **誇張**。`dev-workflow:34` が数えるのは**名前付きゲート 10 個**、23 は**それを実現する JSON ブロック数**（C-2 だけで 3択/4択の 2 個）。矛盾ではない |
| 「未登録 hook 6 件＝死んだコード」（仮説） | **外れ**。`session_stop.py` が importlib で 3 本を動的ロードしており、**登録の一段下に隠れ hook 層がある**。死んだコードは 0 件 |

---

## 5. 本目次の限界

1. **粒度は目次であり詳細仕様ではない。** 各項目は 1 行で、分岐やエラー経路は網羅していない
2. **未確認項目が層ごとに残っている**（各ファイル末尾に列挙）。総数は各層 6〜11 件
3. **wheel / sdist の実体一覧は静的読解による**（ビルドを実行していないため）
4. **`memory: project` frontmatter が Edit を自動付与するか**は Claude Code 本体仕様のため未確定。
   これは agent 層の `[規範衝突]` #4 / #5 の実害の有無を左右する
5. **本目次自体はレビューを通していない。** 検算は「文書 vs 実測（`file:line` 裏取り）」で行っており、
   文書 vs 文書の敵対監査はかけていない（**同じ監査ループがテスト 1 ファイルで 6 サイクル爆発した実測があるため**）
