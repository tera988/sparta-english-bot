import os
import json
import logging
import threading
from datetime import datetime, timezone, timedelta
from flask import Flask, request, abort
from linebot.v3 import WebhookHandler
from linebot.v3.exceptions import InvalidSignatureError
from linebot.v3.messaging import (
    Configuration,
    ApiClient,
    MessagingApi,
    ReplyMessageRequest,
    PushMessageRequest,
    TextMessage,
)
from linebot.v3.webhooks import MessageEvent, TextMessageContent, FollowEvent

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 環境変数から取得
CHANNEL_ACCESS_TOKEN = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN", "")
CHANNEL_SECRET = os.environ.get("LINE_CHANNEL_SECRET", "")

configuration = Configuration(access_token=CHANNEL_ACCESS_TOKEN)
handler = WebhookHandler(CHANNEL_SECRET)

# ユーザーIDを保存するファイル
USER_DATA_FILE = "user_data.json"

JST = timezone(timedelta(hours=9))

# ========== 学習計画データ ==========

# 開始日: 2026-02-23, 終了日: 2026-04-14
START_DATE = datetime(2026, 2, 23, tzinfo=JST)
END_DATE = datetime(2026, 4, 14, 23, 59, 59, tzinfo=JST)

# 週ごとのフォーカステーマ
WEEKLY_THEMES = {
    1: "基礎固め：ビジネス英語の土台を作る",
    2: "セキュリティ専門用語と表現の習得",
    3: "営業・マーケティング英語の強化",
    4: "顧客サポート英語とリスニング強化",
    5: "ミーティング実践：意見表明と質問力",
    6: "総合実践：ロールプレイと弱点克服",
    7: "仕上げ：本番シミュレーションと最終調整",
}

# 平日メニュー（1日2時間）
WEEKDAY_MENU = """📚 【平日メニュー（目標：1.5〜2時間）】

① ビジネス特化の語彙・表現インプット（30分）
　→ Business Vocabulary in Use を1ユニット
　→ セキュリティ/営業/マーケ関連の章を重点的に

② 瞬間英作文（30分）
　→「どんどん話すための瞬間英作文トレーニング」
　→ スラスラ言えるまで繰り返す

③ 専門分野シャドーイング（30分）
　→ シャドプラスでビジネス/セキュリティ系教材を選択
　→ Darknet Diaries / Marketing Over Coffee も活用

④ 一人壁打ち練習（30分）
　→ スピークで「ビジネスミーティングのロールプレイ」を設定
　→ 今日学んだ語彙・フレーズを必ず使うこと
　→ 録音して聞き返し、改善点を探す"""

# 休日メニュー（4時間）
WEEKEND_MENU = """📚 【休日メニュー（目標：4時間）】

① 平日の復習（1時間）
　→ 今週学んだ単語・フレーズの総復習
　→ 瞬間英作文の弱点部分を重点的に

② オンライン英会話（2時間）
　→ Cambly または DMM英会話を2コマ予約
　→「セキュリティ業界の営業/マーケ会議のロールプレイ」をリクエスト
　→ 不明点を聞くフレーズ（Could you elaborate on that? など）を積極的に使う

③ ミーティングシミュレーション（1時間）
　→ 英語の資料を見ながら内容を要約・意見を述べる練習
　→ 声に出して行うこと（黙読は不可）"""

# 進捗確認メッセージ（夜）
EVENING_CHECK = """🌙 【夜の進捗確認】

今日の学習は完了しましたか？

✅ 完了した項目を教えてください
（例：「①②③完了、④未完了」）

未完了の項目がある場合は、今夜中に必ず終わらせてください。
今日やらなかったことは、今日の自分への裏切りです。
明日の自分を楽にするのは、今夜の頑張りだけです。

報告をお待ちしています。"""

# 叱咤激励メッセージ
ENCOURAGEMENT_MESSAGES = {
    "completed": [
        "素晴らしい！完璧です！その調子で明日も続けましょう！4月15日の会議室で、自信に満ちたあなたの姿が目に浮かびます。",
        "完璧な達成です！この積み重ねが本番で必ず活きます。明日も手を抜かずに！",
        "今日も全力で取り組みましたね。この習慣が英語力を確実に押し上げています。明日も同じ熱量で！",
    ],
    "partial": [
        "未完了の項目があります。今夜中に必ず終わらせてください。4月15日まで時間は限られています。言い訳は不要です、今すぐ取り掛かってください！",
        "まだ終わっていない項目があります。今日やるべきことは今日中に。翌日への持ち越しは原則禁止です。残りを今夜中に完遂してください！",
        "惜しい！あと少しです。今夜中に残りを終わらせれば、今日は合格です。諦めずに最後まで！",
    ],
    "not_completed": [
        "今日の学習が未達成です。これは非常に深刻です。4月15日まで残り日数は限られています。今すぐ学習を開始してください。サボった1日は取り返せません！",
        "学習ゼロは絶対に許容できません！今からでも遅くありません。今夜中に最低限①と②だけでも完了させてください。今日の怠惰が本番の失敗に直結します！",
        "今日は何もできていないようです。厳しいことを言いますが、この調子では4月15日の会議で恥をかくことになります。今すぐ教材を開いてください！",
    ],
}

# ========== ユーザーデータ管理 ==========

def load_user_data():
    if os.path.exists(USER_DATA_FILE):
        with open(USER_DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"users": [], "progress": {}}

def save_user_data(data):
    with open(USER_DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def add_user(user_id):
    data = load_user_data()
    if user_id not in data["users"]:
        data["users"].append(user_id)
        save_user_data(data)
        logger.info(f"New user added: {user_id}")

def get_all_users():
    # 環境変数のLINE_USER_IDを優先、なければファイルから取得
    env_user_id = os.environ.get("LINE_USER_ID", "")
    data = load_user_data()
    users = list(data.get("users", []))
    if env_user_id and env_user_id not in users:
        users.append(env_user_id)
    return users

# ========== 学習計画ロジック ==========

def get_week_number():
    """現在が何週目かを返す（1始まり）"""
    now = datetime.now(JST)
    delta = now - START_DATE
    week = delta.days // 7 + 1
    return max(1, min(7, week))

def is_weekday():
    """今日が平日かどうか"""
    now = datetime.now(JST)
    return now.weekday() < 5  # 0=月曜, 4=金曜

def get_morning_message():
    """朝6時のメッセージを生成"""
    now = datetime.now(JST)
    week = get_week_number()
    theme = WEEKLY_THEMES.get(week, "総仕上げ")
    weekday_name = ["月", "火", "水", "木", "金", "土", "日"][now.weekday()]
    is_wd = is_weekday()

    days_left = (END_DATE - now).days
    menu = WEEKDAY_MENU if is_wd else WEEKEND_MENU
    day_type = "平日" if is_wd else "休日"

    msg = f"""🌅 おはようございます！スパルタ英語トレーナーです。

📅 {now.strftime('%Y年%m月%d日')}（{weekday_name}）｜第{week}週 {day_type}
⏰ 4月15日の出張まで残り {days_left} 日

🎯 今週のテーマ：{theme}

{menu}

━━━━━━━━━━━━━━━
💬 昨日の学習はどうでしたか？
完了した項目を教えてください。
未達成があれば今日中に取り戻しましょう！

今日も全力で取り組んでください！
言い訳は不要です。やるだけです。💪"""
    return msg

def get_evening_message():
    """夜21時のメッセージを生成"""
    now = datetime.now(JST)
    week = get_week_number()
    is_wd = is_weekday()
    day_type = "平日" if is_wd else "休日"
    target_hours = "1.5〜2時間" if is_wd else "4時間"

    msg = f"""🌙 夜の進捗確認です。

📅 {now.strftime('%Y年%m月%d日')}｜第{week}週 {day_type}
🎯 本日の目標：{target_hours}の学習

今日の学習状況を報告してください：

【報告フォーマット】
①語彙インプット：完了 or 未完了（〇分）
②瞬間英作文：完了 or 未完了（〇分）
③シャドーイング：完了 or 未完了（〇分）
④壁打ち練習：完了 or 未完了（〇分）
{'⑤オンライン英会話：完了 or 未完了' if not is_wd else ''}

━━━━━━━━━━━━━━━
未完了の項目がある場合、今夜中に必ず終わらせること。
翌日への持ち越しは原則禁止です。
4月15日まで、1日たりとも無駄にできません。"""
    return msg

def analyze_progress_and_respond(user_message: str) -> str:
    """ユーザーの進捗報告を分析してレスポンスを返す"""
    import random
    msg_lower = user_message.lower()

    # 全完了パターン
    all_complete_keywords = ["全部完了", "全完了", "全て完了", "すべて完了", "4つ完了", "4項目完了",
                              "①②③④", "完璧", "全部できた", "全部やった", "完了しました"]
    # 部分完了パターン
    partial_keywords = ["未完了", "できなかった", "できてない", "まだ", "途中", "一部"]
    # 未実施パターン
    not_done_keywords = ["何もできなかった", "ゼロ", "できなかった", "やってない", "0分", "していない"]

    for kw in not_done_keywords:
        if kw in msg_lower or kw in user_message:
            return random.choice(ENCOURAGEMENT_MESSAGES["not_completed"])

    for kw in all_complete_keywords:
        if kw in msg_lower or kw in user_message:
            return random.choice(ENCOURAGEMENT_MESSAGES["completed"])

    for kw in partial_keywords:
        if kw in msg_lower or kw in user_message:
            return random.choice(ENCOURAGEMENT_MESSAGES["partial"])

    # 数字から判断
    if "完了" in user_message:
        incomplete_count = user_message.count("未完了")
        complete_count = user_message.count("完了") - incomplete_count
        if incomplete_count == 0 and complete_count >= 3:
            return random.choice(ENCOURAGEMENT_MESSAGES["completed"])
        elif incomplete_count > 0:
            return random.choice(ENCOURAGEMENT_MESSAGES["partial"])

    # デフォルト：詳細を聞く
    return """報告ありがとうございます。

もう少し詳しく教えてください。
今日完了した項目と、未完了の項目を教えていただけますか？

例：「①②③完了、④未完了（30分しかできなかった）」

未完了がある場合は、今夜中に終わらせましょう！"""

def send_push_message(user_id: str, text: str):
    """push_messageでユーザーにメッセージを送る（非同期用）"""
    try:
        with ApiClient(configuration) as api_client:
            line_bot_api = MessagingApi(api_client)
            line_bot_api.push_message_with_http_info(
                PushMessageRequest(
                    to=user_id,
                    messages=[TextMessage(text=text)],
                )
            )
        logger.info(f"Push message sent to {user_id}")
    except Exception as e:
        logger.error(f"Failed to push message to {user_id}: {e}")

# ========== Webhook エンドポイント ==========

@app.route("/callback", methods=["POST"])
def callback():
    signature = request.headers.get("X-Line-Signature", "")
    body = request.get_data(as_text=True)
    logger.info(f"Request body: {body}")

    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        logger.error("Invalid signature.")
        abort(400)

    return "OK"

@handler.add(FollowEvent)
def handle_follow(event):
    """友達追加イベント"""
    user_id = event.source.user_id
    add_user(user_id)

    welcome_msg = """🎉 スパルタ英語学習トレーナーBOTへようこそ！

4月15日の海外出張・英語ミーティング成功に向けて、私があなたを徹底的にサポートします。

【このBOTでできること】
✅ 毎朝6時：その日の学習計画を配信
✅ 毎夜21時：進捗確認と叱咤激励
✅ 学習報告への即時フィードバック

【ルール】
❌ 翌日への持ち越し原則禁止
❌ 言い訳は受け付けません
✅ その日のタスクはその日のうちに完遂

さあ、覚悟はよろしいですか？
今日から7週間、本気で取り組みましょう！💪

まず「スタート」と送信してください。"""

    with ApiClient(configuration) as api_client:
        line_bot_api = MessagingApi(api_client)
        line_bot_api.reply_message_with_http_info(
            ReplyMessageRequest(
                reply_token=event.reply_token,
                messages=[TextMessage(text=welcome_msg)],
            )
        )

@handler.add(MessageEvent, message=TextMessageContent)
def handle_message(event):
    """メッセージ受信イベント"""
    user_id = event.source.user_id
    user_message = event.message.text.strip()
    add_user(user_id)

    logger.info(f"Message from {user_id}: {user_message}")

    # コマンド処理
    if user_message in ["スタート", "start", "Start", "START"]:
        reply = get_morning_message()
    elif user_message in ["今日の計画", "計画", "メニュー", "plan"]:
        reply = get_morning_message()
    elif user_message in ["夜の確認", "進捗", "報告"]:
        reply = get_evening_message()
    elif user_message in ["ヘルプ", "help", "Help", "HELP", "使い方"]:
        reply = """📖 【使い方ガイド】

【コマンド一覧】
・「スタート」→ 今日の学習計画を表示
・「計画」「メニュー」→ 今日の学習計画を表示
・「進捗」「報告」→ 夜の進捗確認フォームを表示
・「ヘルプ」→ この使い方ガイドを表示

【自動配信】
・毎朝6時：今日の学習計画
・毎夜21時：進捗確認

【進捗報告の仕方】
「①②③完了、④未完了（20分しかできなかった）」
のように報告してください。
完了・未完了に応じてフィードバックします。"""
    else:
        # 進捗報告として解析
        reply = analyze_progress_and_respond(user_message)

    # まずreply_messageで即時返信（LINEのタイムアウト対策）
    try:
        with ApiClient(configuration) as api_client:
            line_bot_api = MessagingApi(api_client)
            line_bot_api.reply_message_with_http_info(
                ReplyMessageRequest(
                    reply_token=event.reply_token,
                    messages=[TextMessage(text=reply)],
                )
            )
    except Exception as e:
        logger.error(f"reply_message failed: {e}")
        # reply_messageが失敗した場合（タイムアウト等）はpush_messageで送る
        threading.Thread(
            target=send_push_message,
            args=(user_id, reply),
            daemon=True
        ).start()

# ========== プッシュ通知エンドポイント（スケジューラー用） ==========

@app.route("/push/morning", methods=["POST"])
def push_morning():
    """朝6時の一斉配信エンドポイント"""
    # 簡易認証
    auth_token = request.headers.get("X-Auth-Token", "")
    if auth_token != os.environ.get("PUSH_AUTH_TOKEN", ""):
        abort(401)

    users = get_all_users()
    if not users:
        return {"status": "no users", "count": 0}

    message = get_morning_message()
    success_count = 0

    with ApiClient(configuration) as api_client:
        line_bot_api = MessagingApi(api_client)
        for user_id in users:
            try:
                line_bot_api.push_message_with_http_info(
                    PushMessageRequest(
                        to=user_id,
                        messages=[TextMessage(text=message)],
                    )
                )
                success_count += 1
            except Exception as e:
                logger.error(f"Failed to push to {user_id}: {e}")

    return {"status": "ok", "count": success_count}

@app.route("/push/evening", methods=["POST"])
def push_evening():
    """夜21時の一斉配信エンドポイント"""
    auth_token = request.headers.get("X-Auth-Token", "")
    if auth_token != os.environ.get("PUSH_AUTH_TOKEN", ""):
        abort(401)

    users = get_all_users()
    if not users:
        return {"status": "no users", "count": 0}

    message = get_evening_message()
    success_count = 0

    with ApiClient(configuration) as api_client:
        line_bot_api = MessagingApi(api_client)
        for user_id in users:
            try:
                line_bot_api.push_message_with_http_info(
                    PushMessageRequest(
                        to=user_id,
                        messages=[TextMessage(text=message)],
                    )
                )
                success_count += 1
            except Exception as e:
                logger.error(f"Failed to push to {user_id}: {e}")

    return {"status": "ok", "count": success_count}

@app.route("/health", methods=["GET"])
def health():
    return {"status": "ok", "time": datetime.now(JST).isoformat()}

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
