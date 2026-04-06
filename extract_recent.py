#!/usr/bin/env python3
"""
Facebook Messenger 최신 메시지 추출 (E2E 암호화 이후)
- 개선된 발신자 감지 (버블 위치 + aria-label + 프로필 이미지)
- 정확한 타임스탬프 파싱
- UI 아티팩트 제거
- 기존 백업과 병합 가능한 출력 형식
"""

import asyncio
import json
import os
import re
from datetime import datetime

import aiohttp
import websockets

CHROME_PORT = 18793
OUTPUT_DIR = "/Users/hyoseop1231/Development/facebook-messenger/output"
BOMI_ID = "100001639370838"
THREAD_NAME = "마눌 (박보미)"

# 백업 데이터의 마지막 타임스탬프 (2024-09-28 14:41:21)
BACKUP_LAST_TS = 1727502081898


async def find_messenger_tab():
    async with aiohttp.ClientSession() as s:
        async with s.get(f"http://localhost:{CHROME_PORT}/json") as r:
            tabs = await r.json()
    for t in tabs:
        if "messenger.com" in t.get("url", "") and t.get("type") == "page":
            return t
    return None


async def evaluate(ws, expression, mid_holder):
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
    """보미 대화방으로 이동"""
    url = f"https://www.messenger.com/t/{BOMI_ID}"
    await evaluate(ws, f"window.location.href = '{url}'", mid)
    await asyncio.sleep(3)
    # 페이지 로드 대기
    for _ in range(30):
        ready = await evaluate(ws, "document.readyState", mid)
        rows = await evaluate(ws, "document.querySelectorAll('[role=\"row\"]').length", mid)
        if ready == "complete" and rows and rows > 0:
            return True
        await asyncio.sleep(0.5)
    return False


async def scroll_to_load(ws, mid, max_scrolls=3000):
    """위로 스크롤하여 메시지 로드"""
    print("스크롤하여 메시지 로드 중...")
    prev_count = 0
    no_change = 0

    for i in range(max_scrolls):
        result = await evaluate(ws, """
            (() => {
                const rows = document.querySelectorAll('[role="row"]');
                const main = document.querySelector('[role="main"]');
                if (main) {
                    const scrollable = main.querySelector('div[style*="overflow"]') || main;
                    scrollable.scrollTop = 0;
                    scrollable.dispatchEvent(new WheelEvent('wheel', {deltaY: -2000, bubbles: true}));
                }
                const grid = document.querySelector('[role="grid"]');
                if (grid) grid.scrollTop = 0;
                return rows.length;
            })()
        """, mid)

        current = result or 0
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

    return prev_count


async def extract_messages(ws, mid):
    """개선된 메시지 추출 - 발신자 감지 및 타임스탬프 정확도 향상"""
    data = await evaluate(ws, r"""
        (async () => {
            const messages = [];
            const rows = document.querySelectorAll('[role="row"]');
            const processed = new Set();
            let lastSender = null;
            let lastDateHeader = null;
            let lastTimestamp = null;

            for (let i = 0; i < rows.length; i++) {
                const row = rows[i];
                const ariaLabel = row.getAttribute('aria-label') || '';

                // 날짜 구분자 감지
                const textContent = row.textContent?.trim() || '';
                const dateMatch = textContent.match(/^(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일$/);
                if (dateMatch) {
                    lastDateHeader = textContent;
                    continue;
                }

                // 텍스트 추출 (div[dir="auto"]에서)
                const textDivs = row.querySelectorAll('div[dir="auto"]');
                const texts = [];
                for (const div of textDivs) {
                    const t = div.textContent?.trim();
                    if (t && t.length > 0 && t.length < 5000) {
                        // UI 아티팩트 필터링
                        if (t === 'Enter' || t === '계속' || t === '보낸 메시지' ||
                            t === '읽어들이는 중...' || t.startsWith('채팅') ||
                            t === 'Marketplace' || t === '요청' || t === '보관' ||
                            t.match(/^읽지 않은 (대화|메시지)/) ||
                            t.match(/^Hyo-Seop/) || t.match(/^hyoseop/)) {
                            continue;
                        }
                        texts.push(t);
                    }
                }

                if (texts.length === 0) continue;

                // 중복 체크
                const msgText = texts.join('|');
                const hash = msgText.substring(0, 300);
                if (processed.has(hash)) continue;
                processed.add(hash);

                // 발신자 감지
                let sender = null;

                // 방법 1: aria-label 기반
                if (ariaLabel) {
                    if (ariaLabel.includes('보낸 메시지') || ariaLabel.includes('You sent')) {
                        sender = '효섭';
                    } else if (ariaLabel.includes('마눌') || ariaLabel.includes('보미') || ariaLabel.includes('Bomi')) {
                        sender = '마눌';
                    }
                }

                // 방법 2: 메시지 버블 위치 (좌측=상대방, 우측=나)
                if (!sender) {
                    const rect = row.getBoundingClientRect();
                    const main = document.querySelector('[role="main"]');
                    if (main) {
                        const mainRect = main.getBoundingClientRect();
                        const mainCenter = mainRect.left + mainRect.width / 2;
                        // 메시지 내 실제 버블 요소 찾기
                        const bubble = row.querySelector('div[class*="message"], div[class*="__26"] , div[style*="background"]');
                        if (bubble) {
                            const bubbleRect = bubble.getBoundingClientRect();
                            const bubbleCenter = bubbleRect.left + bubbleRect.width / 2;
                            if (bubbleCenter > mainCenter + 50) {
                                sender = '효섭';
                            } else if (bubbleCenter < mainCenter - 50) {
                                sender = '마눌';
                            }
                        }
                    }
                }

                // 방법 3: 프로필 이미지 유무 (상대방 메시지에만 프로필 이미지 표시)
                if (!sender) {
                    const profileImg = row.querySelector('img[alt*="마눌"], img[alt*="보미"], img[alt*="Bomi"], img[alt*="박보미"]');
                    if (profileImg) {
                        sender = '마눌';
                    }
                }

                // 방법 4: 이전 발신자 유지
                if (!sender) {
                    sender = lastSender || 'unknown';
                }

                lastSender = sender;

                // 타임스탬프 추출
                const timeEl = row.querySelector('time');
                let timestamp = null;
                let timeText = null;
                if (timeEl) {
                    timestamp = timeEl.getAttribute('datetime');
                    timeText = timeEl.textContent?.trim();
                    lastTimestamp = timestamp;
                }

                // 이미지 (프로필 이미지 200x200 제외, 실제 콘텐츠 이미지만)
                const images = [];
                for (const img of row.querySelectorAll('img')) {
                    const src = img.src || '';
                    const w = img.naturalWidth || img.width || 0;
                    const h = img.naturalHeight || img.height || 0;
                    if ((src.includes('scontent') || src.includes('fbcdn')) &&
                        w > 100 && h > 100 && !(w === 200 && h === 200)) {
                        images.push({src, width: w, height: h});
                    }
                }

                // 비디오
                const videos = Array.from(row.querySelectorAll('video'))
                    .map(v => ({src: v.src || (v.querySelector('source')?.src || ''), poster: v.poster || ''}))
                    .filter(v => v.src);

                // 오디오
                const audios = Array.from(row.querySelectorAll('audio'))
                    .map(a => ({src: a.src || (a.querySelector('source')?.src || '')}))
                    .filter(a => a.src);

                // 링크 (messenger.com, facebook.com 내부 링크 제외)
                const links = Array.from(row.querySelectorAll('a[href]'))
                    .map(a => ({url: a.href, text: a.textContent?.trim()?.substring(0, 200)}))
                    .filter(l => l.url && l.url.startsWith('http') &&
                                 !l.url.includes('messenger.com') &&
                                 !l.url.includes('facebook.com/100'));

                // 리액션
                const reactionEls = row.querySelectorAll('[aria-label*="리액션"], [aria-label*="reaction"]');
                const reactions = Array.from(reactionEls).map(r =>
                    r.textContent?.trim() || r.getAttribute('aria-label') || ''
                ).filter(Boolean);

                // 스티커
                const stickerEls = row.querySelectorAll('img[src*="sticker"], [role="img"][aria-label*="스티커"]');
                const stickers = Array.from(stickerEls).map(s => ({
                    src: s.src || '', label: s.getAttribute('aria-label') || s.alt || ''
                })).filter(s => s.src || s.label);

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
                if (links.length > 0) msg.links = links;
                if (reactions.length > 0) msg.reactions = reactions;
                if (stickers.length > 0) msg.stickers = stickers;

                messages.push(msg);
            }

            return {
                totalRows: rows.length,
                extractedCount: messages.length,
                messages: messages,
                url: window.location.href,
            };
        })()
    """, mid)

    return data


async def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    mid = [0]

    print("=" * 60)
    print("Facebook Messenger 최신 메시지 추출")
    print(f"대상: {THREAD_NAME}")
    print(f"백업 이후: 2024-09-28 ~")
    print("=" * 60)

    tab = await find_messenger_tab()
    if not tab:
        print("Messenger 탭을 찾을 수 없습니다.")
        print("Chrome을 --remote-debugging-port=18793 로 시작하고")
        print("messenger.com에 로그인한 후 다시 시도하세요.")
        return

    print(f"탭 연결: {tab['url'][:60]}...")

    ws = await websockets.connect(tab["webSocketDebuggerUrl"], max_size=200*1024*1024)

    # 대화방으로 이동
    print(f"\n대화방 이동 중...")
    if not await navigate_to_thread(ws, mid):
        print("대화방 로드 실패")
        await ws.close()
        return

    url = await evaluate(ws, "window.location.href", mid)
    print(f"현재: {url}")

    # 스크롤
    total_rows = await scroll_to_load(ws, mid)

    # 메시지 추출
    print(f"\n메시지 추출 중...")
    data = await extract_messages(ws, mid)

    if not data or data.get("error"):
        print(f"추출 실패: {data}")
        await ws.close()
        return

    messages = data.get("messages", [])

    # 통계
    sender_counts = {}
    media_counts = {"images": 0, "videos": 0, "audios": 0, "links": 0, "stickers": 0}
    for m in messages:
        s = m.get("sender", "unknown")
        sender_counts[s] = sender_counts.get(s, 0) + 1
        if m.get("images"): media_counts["images"] += len(m["images"])
        if m.get("videos"): media_counts["videos"] += len(m["videos"])
        if m.get("audios"): media_counts["audios"] += len(m["audios"])
        if m.get("links"): media_counts["links"] += len(m["links"])
        if m.get("stickers"): media_counts["stickers"] += len(m["stickers"])

    print(f"\n{'=' * 60}")
    print(f"추출 결과:")
    print(f"  총 rows: {data.get('totalRows')}")
    print(f"  추출된 메시지: {len(messages)}")
    print(f"\n  발신자별:")
    for s, c in sorted(sender_counts.items()):
        print(f"    {s}: {c}건")
    print(f"\n  미디어:")
    for k, c in media_counts.items():
        if c > 0:
            print(f"    {k}: {c}건")

    # 저장
    output = {
        "source": "dom_scraping",
        "thread_id": BOMI_ID,
        "thread_name": THREAD_NAME,
        "total_messages": len(messages),
        "sender_counts": sender_counts,
        "media_counts": media_counts,
        "extracted_at": datetime.now().isoformat(),
        "messages": messages,
    }

    filepath = os.path.join(OUTPUT_DIR, f"recent_bomi_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"\n저장: {filepath}")

    # 최신 파일에도 고정 이름으로 저장
    latest_path = os.path.join(OUTPUT_DIR, "recent_bomi_latest.json")
    with open(latest_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"최신: {latest_path}")

    print(f"\n{'=' * 60}")
    print("완료!")
    print("=" * 60)

    await ws.close()


if __name__ == "__main__":
    asyncio.run(main())
