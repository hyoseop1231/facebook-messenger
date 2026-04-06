#!/usr/bin/env python3
"""
백업 데이터와 DOM 스크래핑 데이터를 병합
- DYI 백업 (2016~2024.09.28): backup_bomi_all.json
- DOM 스크래핑 (2024.09.28~현재): recent_bomi_latest.json
- 중복 제거 후 시간순 병합
"""

import json
import os
from datetime import datetime

OUTPUT_DIR = "/Users/hyoseop1231/Development/facebook-messenger/output"


def load_json(path):
    if not os.path.exists(path):
        print(f"파일 없음: {path}")
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def normalize_message(msg, source):
    """메시지를 통합 형식으로 변환"""
    entry = {
        "text": msg.get("text", msg.get("content", "")),
        "sender": msg.get("sender", "unknown"),
        "source": source,
    }

    # 타임스탬프 통합
    if msg.get("timestamp_ms"):
        entry["timestamp_ms"] = msg["timestamp_ms"]
        entry["datetime"] = msg.get("datetime") or datetime.fromtimestamp(msg["timestamp_ms"] / 1000).isoformat()
    elif msg.get("datetime"):
        entry["datetime"] = msg["datetime"]
    else:
        entry["datetime"] = None

    # 미디어
    for key in ["photos", "images", "videos", "audio_files", "audios", "gifs", "files", "sticker", "stickers", "share", "reactions", "links"]:
        if msg.get(key):
            entry[key] = msg[key]

    # 기타 필드
    if msg.get("sender_name"):
        entry["sender_name"] = msg["sender_name"]
    if msg.get("call_duration") is not None:
        entry["call_duration"] = msg["call_duration"]
    if msg.get("is_unsent"):
        entry["is_unsent"] = True
    if msg.get("timeText"):
        entry["timeText"] = msg["timeText"]

    return entry


def deduplicate(messages):
    """타임스탬프 + 텍스트 기반 중복 제거"""
    seen = set()
    unique = []
    for m in messages:
        text = (m.get("text") or "")[:200]
        ts = m.get("timestamp_ms") or m.get("datetime") or ""
        key = f"{ts}:{text}"
        if key not in seen:
            seen.add(key)
            unique.append(m)
    return unique


def main():
    print("=" * 60)
    print("메시지 데이터 병합")
    print("=" * 60)

    # 백업 데이터 로드
    backup_path = os.path.join(OUTPUT_DIR, "backup_bomi_all.json")
    backup_data = load_json(backup_path)

    backup_msgs = []
    if backup_data:
        raw_msgs = backup_data.get("messages", [])
        backup_msgs = [normalize_message(m, "dyi_backup") for m in raw_msgs]
        print(f"\n백업 데이터: {len(backup_msgs)}건")
        if backup_msgs:
            first = backup_msgs[0].get("datetime", "?")[:10] if backup_msgs[0].get("datetime") else "?"
            last = backup_msgs[-1].get("datetime", "?")[:10] if backup_msgs[-1].get("datetime") else "?"
            print(f"  기간: {first} ~ {last}")
    else:
        print("\n백업 데이터 없음 (parse_backup.py를 먼저 실행하세요)")

    # DOM 스크래핑 데이터 로드
    recent_path = os.path.join(OUTPUT_DIR, "recent_bomi_latest.json")
    recent_data = load_json(recent_path)

    recent_msgs = []
    if recent_data:
        raw_msgs = recent_data.get("messages", [])
        recent_msgs = [normalize_message(m, "dom_scraping") for m in raw_msgs]
        print(f"\nDOM 스크래핑 데이터: {len(recent_msgs)}건")
    else:
        print("\nDOM 스크래핑 데이터 없음 (extract_recent.py를 먼저 실행하세요)")

    if not backup_msgs and not recent_msgs:
        print("\n병합할 데이터가 없습니다.")
        return

    # 병합
    all_msgs = backup_msgs + recent_msgs
    print(f"\n병합 전 총: {len(all_msgs)}건")

    # 중복 제거
    unique_msgs = deduplicate(all_msgs)
    print(f"중복 제거 후: {len(unique_msgs)}건 (제거: {len(all_msgs) - len(unique_msgs)}건)")

    # 시간순 정렬
    def sort_key(m):
        if m.get("timestamp_ms"):
            return m["timestamp_ms"]
        if m.get("datetime"):
            try:
                return datetime.fromisoformat(m["datetime"]).timestamp() * 1000
            except (ValueError, TypeError):
                pass
        return 0

    unique_msgs.sort(key=sort_key)

    # 통계
    sender_counts = {}
    source_counts = {}
    for m in unique_msgs:
        s = m.get("sender", "unknown")
        sender_counts[s] = sender_counts.get(s, 0) + 1
        src = m.get("source", "unknown")
        source_counts[src] = source_counts.get(src, 0) + 1

    first_date = unique_msgs[0].get("datetime", "?")[:10] if unique_msgs and unique_msgs[0].get("datetime") else "?"
    last_date = unique_msgs[-1].get("datetime", "?")[:10] if unique_msgs and unique_msgs[-1].get("datetime") else "?"

    print(f"\n{'=' * 60}")
    print(f"병합 결과:")
    print(f"  총 메시지: {len(unique_msgs)}건")
    print(f"  기간: {first_date} ~ {last_date}")
    print(f"\n  발신자별:")
    for s, c in sorted(sender_counts.items()):
        print(f"    {s}: {c}건")
    print(f"\n  소스별:")
    for src, c in sorted(source_counts.items()):
        print(f"    {src}: {c}건")

    # 저장
    output = {
        "thread_id": "100001639370838",
        "thread_name": "마눌 (박보미)",
        "participants": ["효섭 (Hyo-Seop Kim)", "마눌 (박보미)"],
        "date_range": {"from": first_date, "to": last_date},
        "total_messages": len(unique_msgs),
        "sender_counts": sender_counts,
        "source_counts": source_counts,
        "merged_at": datetime.now().isoformat(),
        "messages": unique_msgs,
    }

    filepath = os.path.join(OUTPUT_DIR, "merged_bomi_all.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"\n저장: {filepath}")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
