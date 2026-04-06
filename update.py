#!/usr/bin/env python3
"""
Facebook Messenger 증분 업데이트
- 기존 데이터(backup_bomi_all.json)의 마지막 시점 이후 메시지만 추출
- Chrome CDP를 통한 DOM 스크래핑
- 자동 병합 및 중복 제거
- 실행: python3 update.py
"""

import asyncio
import json
import os
from datetime import datetime

import aiohttp
import websockets

CHROME_PORT = 18792
BASE_DIR = "/Users/hyoseop1231/Development/facebook-messenger"
OUTPUT_DIR = os.path.join(BASE_DIR, "output")
MASTER_FILE = os.path.join(OUTPUT_DIR, "backup_bomi_all.json")
BOMI_ID = "100001639370838"


def load_master():
    """마스터 데이터 로드, 마지막 타임스탬프 반환"""
    if not os.path.exists(MASTER_FILE):
        return None, 0
    with open(MASTER_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    messages = data.get("messages", [])
    if not messages:
        return data, 0
    last_ts = max(m.get("timestamp_ms", 0) for m in messages)
    return data, last_ts


def build_existing_keys(messages):
    """기존 메시지의 중복 체크용 키 셋 생성"""
    keys = set()
    for m in messages:
        ts = m.get("timestamp_ms", 0)
        text = (m.get("text") or "")[:100]
        keys.add(f"{ts}:{text}")
    return keys


async def find_messenger_tab():
    async with aiohttp.ClientSession() as s:
        async with s.get(f"http://localhost:{CHROME_PORT}/json") as r:
            tabs = await r.json()
    for t in tabs:
        if "messenger.com" in t.get("url", "") and t.get("type") == "page":
            return t
    return None


async def cdp_eval(ws, expression, mid_holder):
    mid_holder[0] += 1
    mid = mid_holder[0]
    await ws.send(json.dumps({
        "id": mid,
        "method": "Runtime.evaluate",
        "params": {
            "expression": expression,
            "returnByValue": True,
            "awaitPromise": True,
            "timeout": 120000,
        }
    }))
    while True:
        raw = await ws.recv()
        resp = json.loads(raw)
        if resp.get("id") == mid:
            res = resp.get("result", {}).get("result", {})
            if res.get("subtype") == "error":
                return {"error": res.get("description", "")}
            return res.get("value")


async def navigate_to_thread(ws, mid):
    """보미 대화방으로 이동하고 로드 대기"""
    current_url = await cdp_eval(ws, "window.location.href", mid)
    target = f"messenger.com/t/{BOMI_ID}"
    if target not in (current_url or ""):
        await cdp_eval(ws, f"window.location.href = 'https://www.messenger.com/t/{BOMI_ID}'", mid)
        await asyncio.sleep(3)

    for _ in range(30):
        ready = await cdp_eval(ws, "document.readyState", mid)
        rows = await cdp_eval(ws, "document.querySelectorAll('[role=\"row\"]').length", mid)
        if ready == "complete" and rows and rows > 0:
            return True
        await asyncio.sleep(0.5)
    return False


async def extract_visible_messages(ws, mid):
    """현재 DOM에 보이는 메시지를 모두 추출"""
    data = await cdp_eval(ws, r"""
        (() => {
            const messages = [];
            const rows = document.querySelectorAll('[role="row"]');
            const processed = new Set();
            let lastSender = null;
            let lastDateHeader = null;

            for (let i = 0; i < rows.length; i++) {
                const row = rows[i];
                const ariaLabel = row.getAttribute('aria-label') || '';
                const textContent = row.textContent?.trim() || '';

                // 날짜 구분자
                const dateMatch = textContent.match(/^(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일$/);
                if (dateMatch) {
                    lastDateHeader = `${dateMatch[1]}-${String(dateMatch[2]).padStart(2,'0')}-${String(dateMatch[3]).padStart(2,'0')}`;
                    continue;
                }

                // 텍스트 추출
                const textDivs = row.querySelectorAll('div[dir="auto"]');
                const texts = [];
                for (const div of textDivs) {
                    const t = div.textContent?.trim();
                    if (t && t.length > 0 && t.length < 5000) {
                        if (['Enter','계속','보낸 메시지','읽어들이는 중...','Marketplace','요청','보관'].includes(t) ||
                            t.startsWith('채팅') || t.match(/^읽지 않은/) ||
                            t.match(/^Hyo-Seop/) || t.match(/^hyoseop/)) continue;
                        texts.push(t);
                    }
                }
                if (texts.length === 0) continue;

                const msgText = texts.join('|');
                const hash = msgText.substring(0, 300);
                if (processed.has(hash)) continue;
                processed.add(hash);

                // 발신자 감지
                let sender = null;
                if (ariaLabel) {
                    if (ariaLabel.includes('보낸 메시지') || ariaLabel.includes('You sent')) sender = '효섭';
                    else if (ariaLabel.includes('마눌') || ariaLabel.includes('보미') || ariaLabel.includes('Bomi')) sender = '마눌';
                }
                if (!sender) {
                    const rect = row.getBoundingClientRect();
                    const main = document.querySelector('[role="main"]');
                    if (main) {
                        const mainRect = main.getBoundingClientRect();
                        const mainCenter = mainRect.left + mainRect.width / 2;
                        const bubble = row.querySelector('div[class*="message"], div[style*="background"]');
                        if (bubble) {
                            const bubbleRect = bubble.getBoundingClientRect();
                            const bubbleCenter = bubbleRect.left + bubbleRect.width / 2;
                            if (bubbleCenter > mainCenter + 50) sender = '효섭';
                            else if (bubbleCenter < mainCenter - 50) sender = '마눌';
                        }
                    }
                }
                if (!sender) {
                    const profileImg = row.querySelector('img[alt*="마눌"], img[alt*="보미"], img[alt*="Bomi"], img[alt*="박보미"]');
                    if (profileImg) sender = '마눌';
                }
                if (!sender) sender = lastSender || 'unknown';
                lastSender = sender;

                // 타임스탬프
                const timeEl = row.querySelector('time');
                let timestamp = null;
                let timeText = null;
                if (timeEl) {
                    timestamp = timeEl.getAttribute('datetime');
                    timeText = timeEl.textContent?.trim();
                }

                // 미디어
                const images = [];
                for (const img of row.querySelectorAll('img')) {
                    const src = img.src || '';
                    const w = img.naturalWidth || img.width || 0;
                    const h = img.naturalHeight || img.height || 0;
                    if ((src.includes('scontent') || src.includes('fbcdn')) && w > 100 && h > 100 && !(w === 200 && h === 200)) {
                        images.push({src, width: w, height: h});
                    }
                }
                const videos = Array.from(row.querySelectorAll('video'))
                    .map(v => ({src: v.src || (v.querySelector('source')?.src || '')})).filter(v => v.src);
                const audios = Array.from(row.querySelectorAll('audio'))
                    .map(a => ({src: a.src || (a.querySelector('source')?.src || '')})).filter(a => a.src);

                const msg = {
                    text: texts.join('\n'),
                    sender: sender,
                    datetime: timestamp,
                    timeText: timeText,
                    dateHeader: lastDateHeader,
                };
                if (images.length > 0) msg.images = images;
                if (videos.length > 0) msg.videos = videos;
                if (audios.length > 0) msg.audios = audios;

                messages.push(msg);
            }
            return messages;
        })()
    """, mid)
    return data or []


def parse_dom_timestamp(msg):
    """DOM 메시지의 datetime을 timestamp_ms로 변환"""
    dt_str = msg.get("datetime")
    if dt_str:
        try:
            dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
            return int(dt.timestamp() * 1000)
        except (ValueError, TypeError):
            pass
    return None


def normalize_scraped_message(msg):
    """스크래핑된 메시지를 마스터 데이터 형식으로 변환"""
    ts_ms = parse_dom_timestamp(msg)
    dt = datetime.fromtimestamp(ts_ms / 1000).isoformat() if ts_ms else msg.get("datetime")

    entry = {
        "sender": msg.get("sender", "unknown"),
        "sender_name": "박보미" if msg.get("sender") == "마눌" else "Hyo-Seop Kim",
        "timestamp_ms": ts_ms or 0,
        "datetime": dt,
        "text": msg.get("text", ""),
        "source": "dom_scraping",
    }

    if msg.get("images"):
        entry["media"] = [{"uri": img["src"]} for img in msg["images"]]
    if msg.get("videos"):
        entry["media"] = entry.get("media", []) + [{"uri": v["src"]} for v in msg["videos"]]
    if msg.get("audios"):
        entry["media"] = entry.get("media", []) + [{"uri": a["src"]} for a in msg["audios"]]

    return entry


async def incremental_scrape(ws, mid, last_ts):
    """마지막 타임스탬프 이후의 메시지만 수집하도록 증분 스크래핑"""
    print(f"마지막 기록: {datetime.fromtimestamp(last_ts / 1000).strftime('%Y-%m-%d %H:%M')}")
    print("새 메시지 스크래핑 중...")

    all_new = []
    no_change_count = 0
    prev_count = 0
    reached_existing = False

    for scroll_i in range(500):
        # 현재 보이는 메시지 추출
        visible = await extract_visible_messages(ws, mid)
        current_count = len(visible)

        # 새 메시지 필터링 (타임스탬프가 있고 마지막 기록 이후인 것)
        new_msgs = []
        old_count = 0
        for m in visible:
            ts = parse_dom_timestamp(m)
            if ts and ts > last_ts:
                new_msgs.append(m)
            elif ts and ts <= last_ts:
                old_count += 1

        # 이미 존재하는 메시지에 도달하면 중단
        if old_count > 3:
            reached_existing = True
            print(f"  기존 메시지 도달 ({old_count}건). 스크롤 중단.")
            # 마지막으로 추출한 새 메시지 포함
            for m in new_msgs:
                text_key = (m.get("text") or "")[:100]
                ts = parse_dom_timestamp(m)
                key = f"{ts}:{text_key}"
                if not any(f"{parse_dom_timestamp(e)}:{(e.get('text') or '')[:100]}" == key for e in all_new):
                    all_new.append(m)
            break

        # 새 메시지 수집 (중복 제거)
        for m in new_msgs:
            text_key = (m.get("text") or "")[:100]
            ts = parse_dom_timestamp(m)
            key = f"{ts}:{text_key}"
            if not any(f"{parse_dom_timestamp(e)}:{(e.get('text') or '')[:100]}" == key for e in all_new):
                all_new.append(m)

        # 스크롤
        await cdp_eval(ws, """
            (() => {
                const main = document.querySelector('[role="main"]');
                if (main) {
                    const scrollable = main.querySelector('div[style*="overflow"]') || main;
                    scrollable.scrollTop = 0;
                    scrollable.dispatchEvent(new WheelEvent('wheel', {deltaY: -2000, bubbles: true}));
                }
                const grid = document.querySelector('[role="grid"]');
                if (grid) grid.scrollTop = 0;
            })()
        """, mid)

        if current_count == prev_count:
            no_change_count += 1
            if no_change_count >= 15:
                print(f"  더 이상 로드할 메시지 없음. 스크롤 중단.")
                break
        else:
            no_change_count = 0

        prev_count = current_count

        if (scroll_i + 1) % 50 == 0:
            print(f"  ... {len(all_new)}건 수집 ({scroll_i + 1} scrolls)")

        await asyncio.sleep(0.15)

    return all_new, reached_existing


async def full_scrape(ws, mid, max_scrolls=3000):
    """전체 스크래핑 (마스터 데이터가 없을 때)"""
    print("전체 메시지 스크래핑 중...")
    prev_count = 0
    no_change = 0

    for i in range(max_scrolls):
        await cdp_eval(ws, """
            (() => {
                const main = document.querySelector('[role="main"]');
                if (main) {
                    const scrollable = main.querySelector('div[style*="overflow"]') || main;
                    scrollable.scrollTop = 0;
                    scrollable.dispatchEvent(new WheelEvent('wheel', {deltaY: -2000, bubbles: true}));
                }
                const grid = document.querySelector('[role="grid"]');
                if (grid) grid.scrollTop = 0;
            })()
        """, mid)

        current = await cdp_eval(ws, "document.querySelectorAll('[role=\"row\"]').length", mid) or 0

        if current == prev_count:
            no_change += 1
            if no_change >= 20:
                print(f"  스크롤 완료: {current} rows ({i+1} scrolls)")
                break
        else:
            no_change = 0

        if (i + 1) % 200 == 0:
            print(f"  ... {current} rows ({i+1} scrolls)")

        prev_count = current
        await asyncio.sleep(0.1)

    messages = await extract_visible_messages(ws, mid)
    return messages


async def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    mid = [0]

    print("=" * 60)
    print("Facebook Messenger 증분 업데이트")
    print("=" * 60)

    # 1. 마스터 데이터 로드
    master_data, last_ts = load_master()
    existing_msgs = master_data.get("messages", []) if master_data else []
    existing_keys = build_existing_keys(existing_msgs)

    if last_ts > 0:
        print(f"\n기존 데이터: {len(existing_msgs)}건")
        print(f"마지막 메시지: {datetime.fromtimestamp(last_ts / 1000).strftime('%Y-%m-%d %H:%M')}")
        mode = "incremental"
    else:
        print("\n기존 데이터 없음 - 전체 스크래핑 모드")
        mode = "full"

    # 2. Chrome CDP 연결
    tab = await find_messenger_tab()
    if not tab:
        print("\nMessenger 탭을 찾을 수 없습니다.")
        print(f"Chrome을 --remote-debugging-port={CHROME_PORT} 로 시작하고")
        print("messenger.com에 로그인한 후 다시 시도하세요.")
        print(f"\n예시: open -a 'Google Chrome' --args --remote-debugging-port={CHROME_PORT}")
        return

    print(f"\n탭 연결: {tab['url'][:60]}...")
    ws = await websockets.connect(tab["webSocketDebuggerUrl"], max_size=200 * 1024 * 1024)

    # 3. 대화방 이동
    if not await navigate_to_thread(ws, mid):
        print("대화방 로드 실패")
        await ws.close()
        return

    # 4. 스크래핑
    if mode == "incremental":
        scraped, reached_existing = await incremental_scrape(ws, mid, last_ts)
    else:
        scraped = await full_scrape(ws, mid)
        reached_existing = False

    await ws.close()

    if not scraped:
        print("\n새로운 메시지가 없습니다.")
        return

    # 5. 새 메시지 정규화 및 필터링
    new_messages = []
    for m in scraped:
        normalized = normalize_scraped_message(m)
        ts = normalized.get("timestamp_ms", 0)
        text = (normalized.get("text") or "")[:100]
        key = f"{ts}:{text}"

        # 기존 데이터와 중복 체크
        if key not in existing_keys and ts > 0:
            new_messages.append(normalized)
            existing_keys.add(key)

    print(f"\n스크래핑: {len(scraped)}건")
    print(f"신규 (중복 제거 후): {len(new_messages)}건")

    if not new_messages:
        print("추가할 새 메시지가 없습니다.")
        return

    # 6. 마스터 데이터에 병합
    all_messages = existing_msgs + new_messages
    all_messages.sort(key=lambda m: m.get("timestamp_ms", 0))

    # 통계
    sender_counts = {}
    source_counts = {}
    for m in all_messages:
        s = m.get("sender", "unknown")
        sender_counts[s] = sender_counts.get(s, 0) + 1
        src = m.get("source", "unknown")
        source_counts[src] = source_counts.get(src, 0) + 1

    first_date = all_messages[0]["datetime"][:10] if all_messages and all_messages[0].get("datetime") else "?"
    last_date = all_messages[-1]["datetime"][:10] if all_messages and all_messages[-1].get("datetime") else "?"

    print(f"\n{'=' * 60}")
    print(f"업데이트 결과:")
    print(f"  기존: {len(existing_msgs)}건")
    print(f"  추가: {len(new_messages)}건")
    print(f"  합계: {len(all_messages)}건")
    print(f"  기간: {first_date} ~ {last_date}")
    print(f"\n  발신자별:")
    for s, c in sorted(sender_counts.items()):
        print(f"    {s}: {c}건")
    print(f"\n  소스별:")
    for src, c in sorted(source_counts.items()):
        print(f"    {src}: {c}건")

    # 7. 저장
    output = {
        "source": "facebook_backup_merged",
        "sources": source_counts,
        "thread_id": BOMI_ID,
        "thread_name": "마눌 (박보미)",
        "participants": ["효섭 (Hyo-Seop Kim)", "마눌 (박보미)"],
        "date_range": {"from": first_date, "to": last_date},
        "total_messages": len(all_messages),
        "sender_counts": sender_counts,
        "updated_at": datetime.now().isoformat(),
        "messages": all_messages,
    }

    # 백업 (기존 파일)
    if os.path.exists(MASTER_FILE):
        backup_name = f"backup_bomi_all.{datetime.now().strftime('%Y%m%d_%H%M%S')}.bak.json"
        backup_path = os.path.join(OUTPUT_DIR, backup_name)
        os.rename(MASTER_FILE, backup_path)
        print(f"\n  기존 파일 백업: {backup_name}")

    with open(MASTER_FILE, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    size_mb = os.path.getsize(MASTER_FILE) / (1024 * 1024)
    print(f"  저장: {MASTER_FILE} ({size_mb:.1f}MB)")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    asyncio.run(main())
