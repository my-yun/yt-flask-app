import os
from flask import Flask, render_template, request
from googleapiclient.discovery import build
from dotenv import load_dotenv
import pandas as pd
from datetime import datetime, timedelta

# 환경 변수 로드
load_dotenv()
API_KEY = os.getenv("YOUTUBE_API_KEY")
youtube = build("youtube", "v3", developerKey=API_KEY)

app = Flask(__name__)

def fetch_keyword(keyword, start_date=None, end_date=None, max_results=20):
    # YouTube API 검색
    search_req = youtube.search().list(
        part="snippet",
        q=keyword,
        type="video",
        maxResults=max_results,
        publishedAfter=start_date if start_date else None,
        publishedBefore=end_date if end_date else None
    )
    search_resp = search_req.execute()
    video_ids = [item["id"]["videoId"] for item in search_resp.get("items", [])]

    if not video_ids:
        return pd.DataFrame()

    # 영상 상세 데이터 조회
    video_req = youtube.videos().list(
        part="snippet,statistics",
        id=",".join(video_ids)
    )
    video_resp = video_req.execute()

    rows = []
    for v in video_resp.get("items", []):
        snip = v["snippet"]
        stats = v["statistics"]

        views = int(stats.get("viewCount", 0))
        likes = int(stats.get("likeCount", 0))
        comments = int(stats.get("commentCount", 0))
        engagement = (likes + comments) / views if views > 0 else 0

        rows.append({
            "video_id": v["id"],
            "channel_id": snip["channelId"],
            "제목": snip["title"],
            "채널": snip["channelTitle"],
            "업로드일": snip["publishedAt"].replace("T", " ").replace("Z", ""),
            "조회수": views,
            "좋아요": likes,
            "댓글수": comments,
            "참여율": round(engagement, 4)
        })

    df = pd.DataFrame(rows)

    # 정규화 기반 인기지수 계산
    def minmax(series):
        return (series - series.min()) / (series.max() - series.min()) if series.max() > series.min() else 0

    df["조회수_norm"] = minmax(df["조회수"])
    df["참여율_norm"] = minmax(df["참여율"])
    df["좋아요율_norm"] = minmax(df["좋아요"] / df["조회수"])

    df["인기지수"] = (
        0.6 * df["조회수_norm"] +
        0.3 * df["참여율_norm"] +
        0.1 * df["좋아요율_norm"]
    ).round(4)

    # ✅ 인기지수 높은 순 정렬
    df = df.sort_values("인기지수", ascending=False).reset_index(drop=True)

    return df.drop(columns=["조회수_norm", "참여율_norm", "좋아요율_norm"])


def to_iso8601_kst(dt_str):
    """datetime-local 입력값(KST)을 UTC ISO8601로 변환"""
    if not dt_str:
        return None
    kst = datetime.strptime(dt_str, "%Y-%m-%dT%H:%M")
    utc = kst - timedelta(hours=9)  # KST → UTC
    return utc.strftime("%Y-%m-%dT%H:%M:%SZ")


@app.route("/", methods=["GET", "POST"])
def index():
    results = None
    keyword, start_datetime, end_datetime = "", "", ""

    # 기본값: 최근 24시간
    now = datetime.now()
    default_start = (now - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
    default_end = now.strftime("%Y-%m-%dT%H:%M")

    if request.method == "POST":
        keyword = request.form.get("keyword")
        start_datetime = request.form.get("start_datetime") or default_start
        end_datetime = request.form.get("end_datetime") or default_end

        start_iso = to_iso8601_kst(start_datetime)
        end_iso = to_iso8601_kst(end_datetime)

        df = fetch_keyword(keyword, start_date=start_iso, end_date=end_iso, max_results=20)
        results = df.to_dict(orient="records") if not df.empty else []

    else:
        # GET 요청일 때 기본값 셋팅
        start_datetime = default_start
        end_datetime = default_end

    return render_template(
        "index.html",
        results=results,
        keyword=keyword,
        start_datetime=start_datetime,
        end_datetime=end_datetime
    )


if __name__ == "__main__":
    app.run(debug=True)
