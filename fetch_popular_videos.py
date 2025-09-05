import os
from googleapiclient.discovery import build
from dotenv import load_dotenv
import pandas as pd
from datetime import datetime, timezone, timedelta

# .env에서 API Key 불러오기
load_dotenv()
API_KEY = os.getenv("YOUTUBE_API_KEY")

if not API_KEY:
    raise ValueError("⚠️ .env 파일에 YOUTUBE_API_KEY가 없습니다!")

youtube = build("youtube", "v3", developerKey=API_KEY)

def fetch_popular_videos(region_code="KR", max_results=20):
    request = youtube.videos().list(
        part="snippet,statistics",
        chart="mostPopular",
        regionCode=region_code,
        maxResults=max_results
    )
    response = request.execute()

    videos = []
    for item in response["items"]:
        snip = item["snippet"]
        stats = item["statistics"]

        # 업로드일을 한국 시간대로 변환
        utc_time = datetime.fromisoformat(snip["publishedAt"].replace("Z", "+00:00"))
        kst_time = utc_time.astimezone(timezone(timedelta(hours=9)))
        published = kst_time.strftime("%Y-%m-%d %H:%M")

        views = int(stats.get("viewCount", 0))
        likes = int(stats.get("likeCount", 0))
        comments = int(stats.get("commentCount", 0))

        # 지표 계산
        like_rate = likes / views if views > 0 else 0
        comment_rate = comments / views if views > 0 else 0
        engagement_rate = (likes + comments) / views if views > 0 else 0

        videos.append({
            "제목": snip["title"],
            "채널명": snip["channelTitle"],
            "업로드일": published,
            "태그": ",".join(snip.get("tags", [])) if snip.get("tags") else "",
            "조회수": views,
            "좋아요": likes,
            "댓글수": comments,
            "좋아요율": round(like_rate, 4),
            "댓글율": round(comment_rate, 4),
            "참여율": round(engagement_rate, 4)
        })

    df = pd.DataFrame(videos)

    # 인기지수 계산 (정규화 후 가중치 합산)
    def minmax(series):
        return (series - series.min()) / (series.max() - series.min()) if series.max() > series.min() else 0

    df["조회수_norm"] = minmax(df["조회수"])
    df["참여율_norm"] = minmax(df["참여율"])
    df["좋아요율_norm"] = minmax(df["좋아요율"])

    df["인기지수"] = (
        0.6 * df["조회수_norm"] +
        0.3 * df["참여율_norm"] +
        0.1 * df["좋아요율_norm"]
    ).round(4)

    return df.drop(columns=["조회수_norm","참여율_norm","좋아요율_norm"])

def save_html_report(df, filename="report.html"):
    html_table = df.to_html(classes="table table-striped", index=False, escape=False)

    with open(filename, "w", encoding="utf-8") as f:
        f.write("""
        <html>
        <head>
            <meta charset="utf-8">
            <title>YouTube 인기 영상 리포트</title>
            <link rel="stylesheet" 
             href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css">
        </head>
        <body class="container mt-4">
            <h1 class="mb-4">YouTube 인기 영상 리포트</h1>
        """)
        f.write(html_table)
        f.write("</body></html>")
    print(f"✅ HTML 리포트 생성 완료: {filename}")

if __name__ == "__main__":
    df = fetch_popular_videos(region_code="KR", max_results=30)
    print(df.head())  # 콘솔에서도 일부 확인
    save_html_report(df)
