#!/usr/bin/env python3
"""
Facebook 백업 데이터 통합 파싱
- DYI ZIP 파일 (pre-E2E, ~2024-09-28 이전)
- E2E Secure Storage ZIP (2024-09-29~ 이후)
- Latin-1/UTF-8 인코딩 보정
- 미디어 파일 경로 수집
- 통합 JSON 출력
"""

import json
import os
import zipfile
from datetime import datetime

BACKUP_DIR = "/Users/hyoseop1231/Development/facebook-messenger/messenger_backup"
OUTPUT_DIR = "/Users/hyoseop1231/Development/facebook-messenger/output"
BOMI_THREAD = "e2ee_cutover/bagbominim_10205198166633889"
E2E_ZIP_NAME = "messages.zip"


def fix_encoding(text):
    """Facebook DYI의 Latin-1 인코딩된 UTF-8 문자열을 복원"""
    if not text:
        return text
    try:
        return text.encode("latin-1").decode("utf-8")
    except (UnicodeDecodeError, UnicodeEncodeError):
        return text


def normalize_sender(name):
    """발신자 이름을 통일된 레이블로 변환"""
    if "보미" in name or "박보미" in name:
        return "마눌"
    elif "Hyo" in name or "Kim" in name or "효섭" in name:
        return "효섭"
    return name


def parse_dyi_message(msg):
    """DYI 포맷 메시지를 정규화된 형태로 변환"""
    sender_raw = msg.get("sender_name", "")
    sender = fix_encoding(sender_raw)
    sender_label = normalize_sender(sender)

    ts_ms = msg.get("timestamp_ms", 0)
    dt = datetime.fromtimestamp(ts_ms / 1000).isoformat() if ts_ms else None

    content = fix_encoding(msg.get("content", ""))

    entry = {
        "sender": sender_label,
        "sender_name": sender,
        "timestamp_ms": ts_ms,
        "datetime": dt,
        "text": content,
        "source": "dyi",
    }

    photos = msg.get("photos", [])
    if photos:
        entry["photos"] = [
            {"uri": p.get("uri", ""), "creation_timestamp": p.get("creation_timestamp")}
            for p in photos
        ]

    videos = msg.get("videos", [])
    if videos:
        entry["videos"] = [
            {"uri": v.get("uri", ""), "creation_timestamp": v.get("creation_timestamp")}
            for v in videos
        ]

    audio_files = msg.get("audio_files", [])
    if audio_files:
        entry["audio_files"] = [
            {"uri": a.get("uri", ""), "creation_timestamp": a.get("creation_timestamp")}
            for a in audio_files
        ]

    gifs = msg.get("gifs", [])
    if gifs:
        entry["gifs"] = [{"uri": g.get("uri", "")} for g in gifs]

    files = msg.get("files", [])
    if files:
        entry["files"] = [
            {"uri": f.get("uri", ""), "name": fix_encoding(f.get("name", ""))}
            for f in files
        ]

    sticker = msg.get("sticker")
    if sticker:
        entry["sticker"] = {"uri": sticker.get("uri", "")}

    share = msg.get("share")
    if share:
        entry["share"] = {
            "link": share.get("link", ""),
            "text": fix_encoding(share.get("share_text", "")),
        }

    reactions = msg.get("reactions", [])
    if reactions:
        entry["reactions"] = [
            {
                "reaction": fix_encoding(r.get("reaction", "")),
                "actor": fix_encoding(r.get("actor", "")),
            }
            for r in reactions
        ]

    if msg.get("call_duration") is not None:
        entry["call_duration"] = msg["call_duration"]

    if msg.get("is_unsent"):
        entry["is_unsent"] = True

    return entry


def parse_e2e_message(msg):
    """E2E Secure Storage 포맷 메시지를 정규화된 형태로 변환"""
    sender_raw = msg.get("senderName", "")
    sender_label = normalize_sender(sender_raw)

    ts_ms = msg.get("timestamp", 0)
    dt = datetime.fromtimestamp(ts_ms / 1000).isoformat() if ts_ms else None

    text = msg.get("text", "")
    msg_type = msg.get("type", "text")

    entry = {
        "sender": sender_label,
        "sender_name": sender_raw,
        "timestamp_ms": ts_ms,
        "datetime": dt,
        "text": text,
        "source": "e2e",
    }

    if msg_type != "text":
        entry["msg_type"] = msg_type

    media = msg.get("media", [])
    if media:
        entry["media"] = [{"uri": m.get("uri", "")} for m in media]

    reactions = msg.get("reactions", [])
    if reactions:
        entry["reactions"] = [
            {"reaction": r.get("reaction", ""), "actor": r.get("actor", "")}
            for r in reactions
        ]

    if msg.get("isUnsent"):
        entry["is_unsent"] = True

    return entry


def find_message_files(zip_path):
    """ZIP 파일에서 보미 대화의 message_*.json 파일 경로를 찾기"""
    paths = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        for name in zf.namelist():
            if BOMI_THREAD in name and name.endswith(".json") and "/message_" in name:
                paths.append(name)
    return sorted(paths)


def collect_media_paths(zip_path):
    """ZIP에서 보미 대화의 미디어 파일 경로 수집"""
    media = {"photos": [], "videos": [], "audio": [], "gifs": [], "files": []}
    with zipfile.ZipFile(zip_path, "r") as zf:
        for name in zf.namelist():
            if BOMI_THREAD not in name:
                continue
            if "/photos/" in name:
                media["photos"].append(name)
            elif "/videos/" in name:
                media["videos"].append(name)
            elif "/audio/" in name:
                media["audio"].append(name)
            elif "/gifs/" in name:
                media["gifs"].append(name)
            elif "/files/" in name:
                media["files"].append(name)
    return media


def collect_e2e_media_paths(zip_path):
    """E2E ZIP에서 미디어 파일 경로 수집"""
    media_files = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        for name in zf.namelist():
            if name.startswith("media/") and not name.endswith("/"):
                media_files.append(name)
    return media_files


def parse_dyi_zips(zip_files):
    """DYI ZIP 파일들에서 메시지 파싱"""
    messages = []
    for zip_path in zip_files:
        basename = os.path.basename(zip_path)
        msg_files = find_message_files(zip_path)
        if msg_files:
            print(f"\n  [{basename}] 메시지 파일 {len(msg_files)}개:")
            with zipfile.ZipFile(zip_path, "r") as zf:
                for mf in msg_files:
                    raw = zf.read(mf)
                    data = json.loads(raw)
                    msgs = data.get("messages", [])
                    parsed = [parse_dyi_message(m) for m in msgs]
                    messages.extend(parsed)
                    if parsed:
                        first_dt = parsed[0]["datetime"][:10] if parsed[0]["datetime"] else "?"
                        last_dt = parsed[-1]["datetime"][:10] if parsed[-1]["datetime"] else "?"
                        print(f"    {os.path.basename(mf)}: {len(parsed)}건 ({last_dt} ~ {first_dt})")
    return messages


def parse_e2e_zip(zip_path):
    """E2E Secure Storage ZIP에서 메시지 파싱"""
    messages = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        json_files = [f for f in zf.namelist() if f.endswith(".json")]
        print(f"\n  [messages.zip] JSON 파일 {len(json_files)}개:")
        for jf in json_files:
            raw = zf.read(jf)
            data = json.loads(raw)
            msgs = data.get("messages", [])
            parsed = [parse_e2e_message(m) for m in msgs]
            messages.extend(parsed)
            if parsed:
                sorted_p = sorted(parsed, key=lambda x: x["timestamp_ms"])
                first_dt = sorted_p[0]["datetime"][:10] if sorted_p[0]["datetime"] else "?"
                last_dt = sorted_p[-1]["datetime"][:10] if sorted_p[-1]["datetime"] else "?"
                print(f"    {jf}: {len(parsed)}건 ({first_dt} ~ {last_dt})")
    return messages


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    print("=" * 60)
    print("Facebook 백업 데이터 통합 파싱 (DYI + E2E)")
    print("=" * 60)

    # DYI ZIP 파일 (messages.zip 제외)
    dyi_zips = sorted([
        os.path.join(BACKUP_DIR, f)
        for f in os.listdir(BACKUP_DIR)
        if f.endswith(".zip") and f != E2E_ZIP_NAME
    ])
    e2e_zip = os.path.join(BACKUP_DIR, E2E_ZIP_NAME)
    has_e2e = os.path.exists(e2e_zip)

    print(f"\nDYI ZIP 파일: {len(dyi_zips)}개")
    if has_e2e:
        size_mb = os.path.getsize(e2e_zip) / (1024 * 1024)
        print(f"E2E ZIP 파일: messages.zip ({size_mb:.0f}MB)")
    else:
        print("E2E ZIP 파일: 없음")

    # DYI 파싱
    all_messages = []
    print("\n--- DYI 백업 (pre-E2E) ---")
    dyi_messages = parse_dyi_zips(dyi_zips)
    all_messages.extend(dyi_messages)
    print(f"  DYI 소계: {len(dyi_messages)}건")

    # E2E 파싱
    e2e_messages = []
    if has_e2e:
        print("\n--- E2E Secure Storage ---")
        e2e_messages = parse_e2e_zip(e2e_zip)
        all_messages.extend(e2e_messages)
        print(f"  E2E 소계: {len(e2e_messages)}건")

    # 시간순 정렬
    all_messages.sort(key=lambda m: m.get("timestamp_ms", 0))

    # 미디어 수집
    print("\n미디어 파일 수집 중...")
    all_media = {"photos": [], "videos": [], "audio": [], "gifs": [], "files": []}
    for zip_path in dyi_zips:
        media = collect_media_paths(zip_path)
        for k in all_media:
            all_media[k].extend(media[k])

    e2e_media = []
    if has_e2e:
        e2e_media = collect_e2e_media_paths(e2e_zip)

    # 통계
    sender_counts = {}
    source_counts = {"dyi": 0, "e2e": 0}
    media_msg_counts = {"photos": 0, "videos": 0, "audio_files": 0, "sticker": 0, "share": 0, "gifs": 0, "media": 0}
    for m in all_messages:
        s = m.get("sender", "unknown")
        sender_counts[s] = sender_counts.get(s, 0) + 1
        source_counts[m.get("source", "unknown")] = source_counts.get(m.get("source", "unknown"), 0) + 1
        for k in ["photos", "videos", "audio_files", "gifs"]:
            if m.get(k):
                media_msg_counts[k] += len(m[k])
        if m.get("sticker"):
            media_msg_counts["sticker"] += 1
        if m.get("share"):
            media_msg_counts["share"] += 1
        if m.get("media"):
            media_msg_counts["media"] += len(m["media"])

    first_date = all_messages[0]["datetime"][:10] if all_messages else "?"
    last_date = all_messages[-1]["datetime"][:10] if all_messages else "?"

    print(f"\n{'=' * 60}")
    print(f"총 메시지: {len(all_messages)}건 (DYI: {source_counts.get('dyi', 0)} + E2E: {source_counts.get('e2e', 0)})")
    print(f"기간: {first_date} ~ {last_date}")
    print(f"\n발신자별:")
    for s, c in sorted(sender_counts.items()):
        print(f"  {s}: {c}건")
    print(f"\n미디어:")
    for k, c in media_msg_counts.items():
        if c > 0:
            print(f"  {k}: {c}건")
    print(f"\n미디어 파일 (DYI ZIP 내):")
    for k, paths in all_media.items():
        if paths:
            print(f"  {k}: {len(paths)}개")
    if e2e_media:
        print(f"  E2E media: {len(e2e_media)}개")
    print(f"{'=' * 60}")

    # JSON 출력
    output = {
        "source": "facebook_backup_merged",
        "sources": {
            "dyi": {"count": source_counts.get("dyi", 0), "description": "DYI backup (pre-E2E)"},
            "e2e": {"count": source_counts.get("e2e", 0), "description": "E2E Secure Storage"},
        },
        "thread_id": "100001639370838",
        "thread_name": "마눌 (박보미)",
        "participants": ["효섭 (Hyo-Seop Kim)", "마눌 (박보미)"],
        "date_range": {"from": first_date, "to": last_date},
        "total_messages": len(all_messages),
        "sender_counts": sender_counts,
        "media_counts": media_msg_counts,
        "parsed_at": datetime.now().isoformat(),
        "messages": all_messages,
    }

    filepath = os.path.join(OUTPUT_DIR, "backup_bomi_all.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    size_mb = os.path.getsize(filepath) / (1024 * 1024)
    print(f"\n저장: {filepath} ({size_mb:.1f}MB)")

    media_index = {
        "dyi_media": all_media,
        "e2e_media": e2e_media,
    }
    media_index_path = os.path.join(OUTPUT_DIR, "backup_media_index.json")
    with open(media_index_path, "w", encoding="utf-8") as f:
        json.dump(media_index, f, ensure_ascii=False, indent=2)
    print(f"미디어 인덱스: {media_index_path}")


if __name__ == "__main__":
    main()
