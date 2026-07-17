from __future__ import annotations

from typing import Any


CHANNEL_ID = "UCCHANNEL01"
TARGET_ID = "VIDTARGET01"
RECENT_1 = "VIDRECENT01"
RECENT_2 = "VIDRECENT02"
SHORT_ID = "SHORTVIDEO1"
PLAYLIST_ID = "UUCHANNEL01"


def _video(video_id: str, title: str, published: str, duration: str, views: int) -> dict[str, Any]:
    return {
        "id": video_id,
        "snippet": {"title": title, "channelId": CHANNEL_ID, "channelTitle": "Fixture Channel", "publishedAt": published},
        "contentDetails": {"duration": duration},
        "statistics": {"viewCount": str(views), "likeCount": str(views // 20), "commentCount": str(views // 100)},
    }


VIDEOS = {
    TARGET_ID: _video(TARGET_ID, "Target Opportunity", "2026-07-10T12:00:00Z", "PT12M", 3000),
    RECENT_1: _video(RECENT_1, "Recent One", "2026-07-15T12:00:00Z", "PT10M", 1000),
    RECENT_2: _video(RECENT_2, "Recent Two", "2026-07-12T12:00:00Z", "PT14M", 2000),
    SHORT_ID: _video(SHORT_ID, "Short Clip", "2026-07-16T12:00:00Z", "PT1M", 9000),
}

CHANNEL = {
    "id": CHANNEL_ID,
    "snippet": {"title": "Fixture Channel", "publishedAt": "2020-01-01T00:00:00Z"},
    "contentDetails": {"relatedPlaylists": {"uploads": PLAYLIST_ID}},
    "statistics": {"subscriberCount": "10000", "viewCount": "500000", "videoCount": "100", "hiddenSubscriberCount": False},
}


class FixtureClient:
    def get(self, resource: str, **params: Any) -> dict[str, Any]:
        if resource == "search":
            return {"items": [
                {"id": {"videoId": TARGET_ID}, "snippet": VIDEOS[TARGET_ID]["snippet"]},
                {"id": {"videoId": SHORT_ID}, "snippet": VIDEOS[SHORT_ID]["snippet"]},
            ]}
        if resource == "videos":
            ids = str(params.get("id", "")).split(",")
            return {"items": [VIDEOS[item_id] for item_id in ids if item_id in VIDEOS]}
        if resource == "channels":
            return {"items": [CHANNEL]} if params.get("id") == CHANNEL_ID else {"items": []}
        if resource == "playlistItems":
            ids = [TARGET_ID, RECENT_1, RECENT_2, SHORT_ID]
            return {"items": [{"contentDetails": {"videoId": item_id}, "snippet": {"resourceId": {"videoId": item_id}}} for item_id in ids]}
        raise AssertionError(f"unexpected resource: {resource}")
