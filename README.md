# スパルタ英語学習トレーナー LINE BOT

4月15日の海外出張・英語ミーティング成功に向けた、スパルタ式英語学習サポートLINE BOTです。

## 機能

- **毎朝6時**：その日の学習計画を自動配信
- **毎夜21時**：進捗確認と叱咤激励メッセージを自動配信
- **進捗報告への即時フィードバック**：完了・部分完了・未完了に応じた叱咤激励
- **週次テーマ管理**：7週間のカリキュラムに沿った学習計画

## セットアップ

### 1. 環境変数

以下の環境変数を設定してください：

```
LINE_CHANNEL_ACCESS_TOKEN=your_channel_access_token
LINE_CHANNEL_SECRET=your_channel_secret
PUSH_AUTH_TOKEN=your_custom_auth_token  # 任意の文字列でOK
```

### 2. ローカル実行

```bash
pip install -r requirements.txt
python app.py
```

### 3. Renderへのデプロイ

1. このリポジトリをGitHubにプッシュ
2. [Render](https://render.com)でNew Web Serviceを作成
3. GitHubリポジトリを連携
4. 環境変数を設定
5. デプロイ完了後、WebhookURLをLINE Developersに設定

## エンドポイント

| エンドポイント | メソッド | 説明 |
|---|---|---|
| `/callback` | POST | LINE Webhook受信 |
| `/push/morning` | POST | 朝の一斉配信（スケジューラー用） |
| `/push/evening` | POST | 夜の一斉配信（スケジューラー用） |
| `/health` | GET | ヘルスチェック |

## スケジューラー設定

`/push/morning` と `/push/evening` エンドポイントを、外部スケジューラー（cron-job.orgなど）から定期呼び出しします。

リクエストヘッダーに `X-Auth-Token: {PUSH_AUTH_TOKEN}` を付与してください。
