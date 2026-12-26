# 最終課題での取り組み

## PJT04：Slack監視Appの精度向上と多言語対応

既存のSlack投稿違反検知システムについて、Amazon Bedrock（Amazon Nova Lite）を用いた判定方式を追加し、多言語環境における検知精度の改善に取り組んだ。

### 実装内容

- 既存のOpenAI判定方式を維持し、Amazon Nova Liteによる`bedrock`モードを追加
- 運営の具体的な判断方針を組み込んだ改善方式`bedrock_guided`を実装
- リアルタイム検査・バッチ検査の両方にBedrock判定を接続
- 判定結果の妥当性検証、判定失敗の記録、Nova Liteの料金推定を実装
- 354件の多言語評価データに対応したpromptfoo評価・集計基盤を整備
- 既存テスト170件を維持し、直近の確認済みpytest全230件が成功

### 354件の実測評価結果

Amazon Nova Lite（`us-east-1`、`amazon.nova-lite-v1:0`）を使用し、同一の354件の評価データでベースラインと改善方式を比較した。

| 指標 | ベースライン（bedrock） | 改善方式（bedrock_guided） |
|---|---:|---:|
| 正解率 | 51.41% | **93.50%** |
| 見逃し | 28件 | **10件** |
| 誤検知 | **2件** | 13件 |
| 判定失敗 | 142件 | **0件** |
| 再現率（判定失敗を見逃しに含む） | 8.5% | **93.5%** |
| 適合率 | 86.7% | **91.7%** |
| 条文一致 | 8/13件 | **131/143件** |
| 判定時間（中央値） | **0.72秒** | 1.06秒 |
| 推定費用（1投稿） | **$0.000097** | $0.000176 |

改善方式では、運営の判断方針をプロンプトに組み込むことで、判定失敗が142件から0件に減少し、見逃しも28件から10件に減少した。

一方、誤検知は2件から13件に増加し、判定時間と推定費用も増加した。

なお、正解率の改善には判定失敗の減少による効果も含まれる。判定時間と費用は正常判定分の集計値であり、失敗時の再試行に要した時間・費用を含む全体比較ではない。

### 今後の課題

- スワヒリ語の見逃し7件の改善
- 違反報告やルール質問に対する誤検知の削減
- 条文選択の一致率向上
- 未知データによる汎化性能の検証
- 複数回評価による判定安定性の確認

※今回の実測評価は、同一データに対して各方式1回ずつ実施した結果であり、改善効果の再現性や未知データへの汎化性能は未検証である。

### 評価の実行手順

評価環境の構築方法、AWS認証、評価コマンド、集計方法は
[evals/README.md](evals/README.md)を参照。

- `bedrock`：Amazon Nova Liteによるベースライン
- `bedrock_guided`：運営判断方針を組み込んだ改善方式

両方式とも発注者提供の同一354件で評価した。

### 追加評価データ

本評価では、発注者提供の354件の多言語評価データを使用し、
日本語・英語・中国語・アラビア語・フランス語・
スワヒリ語・言語混在の7区分で比較した。

これとは別に、探索的な追加評価として以下を実施した。

- O-1：既存評価の弱点を踏まえた42件の合成ストレステスト
- O-2：O-1の42件を用いた条文選択改善の評価
- O-3：攻撃指示あり・なしの対応する28組の合成投稿による比較

追加評価は限定された合成データを用いた各条件1回の測定であり、
未知データへの汎化性能や改善効果の再現性を証明するものではない。

評価データ本文と評価結果JSONはGit管理対象外としている。
詳細は`evals/O1_RESULTS.md`、`evals/O2_RESULTS.md`、
`evals/O3_RESULTS.md`を参照。

### その他の高度化

- O-4：判定失敗の識別とログ分岐を実装。自動再試行・永続保留・運営通知は未実装。
- O-5：GitHub Actionsにオフライン評価CIを追加し、既存pytest CIとともに成功を確認。

O-5ではAWSを用いたモデル精度評価は自動実行していない。

### 特に評価してほしいポイント

1. 既存OpenAI方式を維持し、Amazon Bedrock対応を追加したこと。
2. 正解率を51.41%から93.50%へ改善したこと。
3. 判定失敗を見逃しと区別し、改善方式では判定失敗0件を達成したこと。
4. リアルタイム検査とバッチ検査の双方に改善方式を反映したこと。
5. 誤検知増加やスワヒリ語の見逃しなど、残課題も明示したこと。

---

## 利用技術・外部ライブラリのライセンス

本開発では、以下の主要な外部ライブラリ・サービスを利用した。

| 区分 | ライブラリ・サービス | ライセンス・利用条件 |
|---|---|---|
| AWS SDK | boto3 / botocore | Apache License 2.0 |
| AWS CDK | aws-cdk-lib / constructs | Apache License 2.0 |
| OpenAI SDK | openai | Apache License 2.0 |
| HTTP通信 | requests | Apache License 2.0 |
| Slack SDK | slack_sdk | MIT License |
| 評価ツール | promptfoo | MIT License |
| テスト | pytest | MIT License |
| LLMサービス | Amazon Bedrock | AWSのサービス利用条件 |
| 既存LLMサービス | OpenAI API | OpenAIのAPI利用条件 |

上記は主要な直接依存関係の整理であり、
すべての間接依存ライブラリの監査完了を意味しない。

Pythonの依存関係は各requirements.txt、
Node.jsの依存関係はevals/package-lock.jsonで管理している。

発注者提供の評価データ354件は、評価目的で利用し、
投稿本文をGitHubリポジトリには登録していない。

追加の合成評価データについても、
投稿本文をGit管理対象外としている。

リポジトリ全体へのApache License 2.0の付与については、
運営への確認が完了するまで保留している。

## ディレクトリ構成

```text
lecture_slack_inspection/
├── .github/ # GitHub Actions ワークフロー
├── contracts/ # API仕様・スキーマ・テストデータ
│   ├── specs/ # Markdown仕様書
│   ├── schemas/ # JSONスキーマ
│   └── fixtures/ # テスト用JSONフィクスチャ
├── evals/ # プロンプト評価（promptfoo）
│   └── promptfoo/ # 評価設定・テストケース
├── infra/ # AWS CDK インフラ定義
│   ├── stacks/ # CDKスタック
│   └── tests/ # インフラテスト
├── lambda/ # Lambda アプリケーション
│   ├── app_alert/ # 警告通知（承認ボタン）
│   ├── app_batch/ # バッチ処理（定期スキャン）
│   ├── app_inspect/ # 投稿検査（Events API）
│   ├── app_oauth/ # OAuth認証
│   ├── app_remind/ # リマインダー通知
│   ├── common/ # 共通モジュール
│   └── Dockerfile # Lambdaコンテナ定義
├── prompt_engineering/ # プロンプトエンジニアリング
├── tests/ # テストコード
│   ├── conftest.py # pytest設定
│   ├── unit/ # ユニットテスト
│   └── integration/ # 統合テスト
├── requirements.txt # 共通依存
└── README.md # 本ファイル
```

---

## Lambda アプリケーション一覧

| Lambda | 役割 | トリガー |
|--------|------|----------|
| `app_inspect` | 投稿検査・違反判定 | Slack Events API |
| `app_alert` | 警告通知（承認ボタン） | Slack Interactive |
| `app_remind` | リマインダー送信 | スケジュール |
| `app_batch` | 一括スキャン処理 | スケジュール |
| `app_oauth` | ワークスペース認証 | Slack OAuth |

---

## 詳細ディレクトリ

### `contracts/`

API仕様・スキーマ・テストデータを管理。

| ディレクトリ | 説明 |
|-------------|------|
| `specs/` | Markdown仕様書（Block Kit、Lambda入力） |
| `schemas/` | JSONスキーマ（データ検証） |
| `fixtures/` | テスト用JSONデータ |

### `evals/`

プロンプト評価・改善。

- `promptfoo/`：評価設定とテストケース
- 評価対象：`lambda/app_inspect/services/data/prompts/`
- 評価方式：`bedrock`（ベースライン）、`bedrock_guided`（改善方式）
- 評価手順：`evals/README.md`

### `infra/`

AWSインフラ（CDK）。

- `stacks/`：API Gateway、Lambda、IAM定義
- `tests/`：CDKユニットテスト

### `lambda/`

アプリケーションコード（Bot本体）。

#### `app_inspect/`：投稿検査

| ファイル | 説明 |
|----------|------|
| `handler.py` | Lambdaエントリーポイント |
| `services/inspection_flow.py` | 検出フロー制御 |
| `services/violation_detector.py` | 違反検出 |
| `services/moderation.py` | モデレーション処理 |
| `services/violation_transition.py` | 状態遷移 |
| `components/slack_builder.py` | Slackメッセージ構築 |
| `components/slack_event_parser.py` | イベント解析 |

#### `app_alert/`：警告通知

| ファイル | 説明 |
|----------|------|
| `handler.py` | Lambdaエントリーポイント |
| `services/actions.py` | ボタンアクション処理 |

#### `app_remind/`：リマインダー

| ファイル | 説明 |
|----------|------|
| `handler.py` | Lambdaエントリーポイント |
| `services/reminder.py` | リマインダーロジック |

#### `app_batch/`：バッチ処理

| ファイル | 説明 |
|----------|------|
| `handler.py` | Lambdaエントリーポイント |
| `services/scanner.py` | スキャンロジック |

#### `app_oauth/`：OAuth認証

| ファイル | 説明 |
|----------|------|
| `handler.py` | Lambdaエントリーポイント |

#### `common/`：共通モジュール

| ファイル | 説明 |
|----------|------|
| `notion_client.py` | Notion APIクライアント |
| `slack_utils.py` | Slackユーティリティ |
| `template_manager.py` | テンプレート管理 |
| `secret_manager.py` | シークレット管理 |
| `observability.py` | ログ・メトリクス |
| `health.py` | ヘルスチェック |

### `tests/`

テストコード。

| ディレクトリ | 説明 |
|-------------|------|
| `conftest.py` | pytest設定・フィクスチャー |
| `unit/` | ユニットテスト |
| `integration/` | 連携テスト・契約検証 |

---

## 開発・検証時の参照先

### プロンプト更新

- 本番：`lambda/app_inspect/services/data/prompts/`
- 評価：`evals/promptfoo/`
- 改善方式：既存の運営判断方針を利用する`bedrock_guided`

### テスト追加

- ユニット：`tests/unit/test_<app>.py`
- 統合：`tests/integration/`
- 契約：`tests/integration/test_a_to_b_flow_contract.py`

### ログ確認

- `lambda/common/observability.py` で構造化ログを出力
- CloudWatch Logsで参照

### 評価結果の取り扱い

- 評価データと評価結果はGit管理対象外とする。
- 投稿本文を含む評価結果はGitHubへ登録しない。
- promptfooの`--share`は使用しない。
- ベースラインと改善方式の評価結果は別ファイルに保存する。
- 評価方法と集計手順は`evals/README.md`を参照する。