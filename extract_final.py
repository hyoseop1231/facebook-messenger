#!/usr/bin/env python3
"""
Facebook Messenger 메시지 전체 추출 - 최종 버전
- DOM 스크래핑으로 전체 메시지 로드
- 발신자 분석 (회원님이 X에게 보낸 답장 = 나, X님의 답장 = 상대방)
- 미디어 URL 추출
"""

import asyncio
import json
import os
import aiohttp
import websockets
import re
from datetime import datetime
from urllib.parse import urlparse

CHROME_PORT = 18792
OUTPUT = "/Users/hyoseop1231/Development/facebook-messenger/output"
BOMI_ID = "100001639370838"
THREAD_NAME = "마눌 (박보미)"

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
            "timeout": 60000,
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

def parse_sender_from_text(text):
    """
    텍스트에서 발신자 판별:
    - "회원님이 X에게 보낸 답장" -> "나" (보낸 사람)
    - "X님의 답장" -> "X" (보낸 사람)
    - "X님께 보낸 답장" -> "나"
    """
    if not text:
        return None
    
    if "회원님이" in text and "에게 보낸 답장" in text:
        # 회원님이 마눌님에게 보낸 답장 = 나(효섭)가 보낸 것
        return "효섭"
    elif "님의 답장" in text and "보낸 답장" not in text:
        # 마눌님의 답장 = 마눌이 보낸 것
        if "마눌" in text or "보미" in text or "Bomi" in text or "박보미" in text:
            return "마눌"
    elif "마눌" in text and "님께" in text and "보낸 답장" in text:
        # 마눌님께 보낸 답장 = 나가 마눌에게 보낸 것
        return "효섭"
    elif "원본 메시지:" in text:
        # 원본 메시지 뒤의 텍스트는 실제 메시지
        return None  # 발신자는 이전 라인에서 결정
    
    # 기본: "마눌"만 들어있고 "에게 보낸" 없으면 마눌의 메시지
    if "마눌" in text and "에게 보낸" not in text and "원본 메시지" not in text:
        # 하지만 이게 발신자 이름일 수도 있고 수신자일 수도 있음
        # "마눌Enter" 같은 건 그냥 이름 표시
        return None
    
    return "unknown"

async def extract_messages(client, mid_holder):
    """모든 메시지 추출"""
    print("📝 메시지 추출 중...")
    
    data = await evaluate(client, r"""
        (async () => {
            const messages = [];
            const allDivs = document.querySelectorAll('div');
            
            for (const div of allDivs) {
                const text = div.textContent?.trim();
                if (!text || text.length < 2) continue;
                
                // 너무 긴 건너뜀
                if (text.length > 5000) continue;
                
                // 메시지 관련 패턴
                if (text.includes('회원님이') && text.includes('보낸 답장')) {
                    messages.push({ type: 'message', text: text.substring(0, 2000) });
                } else if (text.includes('님의 답장') && !text.includes('원본 메시지')) {
                    messages.push({ type: 'message', text: text.substring(0, 2000) });
                } else if (text.includes('원본 메시지:')) {
                    messages.push({ type: 'original', text: text.substring(0, 2000) });
                }
            }
            
            // 중복 제거
            const seen = new Set();
            const unique = [];
            for (const m of messages) {
                const key = m.text;
                if (!seen.has(key)) {
                    seen.add(key);
                    unique.push(m);
                }
            }
            
            return {
                totalFound: messages.length,
                uniqueMessages: unique,
                totalDivs: allDivs.length,
            };
        })()
    """, mid_holder)
    
    return data

async def extract_detailed_messages(client, mid_holder):
    """상세 메시지 추출 (이미지, 시간 포함)"""
    print("📝 상세 메시지 추출 중...")
    
    data = await evaluate(client, r"""
        (async () => {
            const messages = [];
            
            // 모든 div에서 메시지 패턴 찾기
            const divs = document.querySelectorAll('div');
            const processed = new Set();
            
            for (const div of divs) {
                const text = div.textContent?.trim();
                if (!text || text.length < 3 || text.length > 5000) continue;
                
                // 중복 건너뜀
                if (processed.has(text)) continue;
                processed.add(text);
                
                const msg = {
                    text: text,
                };
                
                // 시간 정보
                const timeEl = div.closest('[role="row"]')?.querySelector('time');
                if (timeEl) {
                    msg.datetime = timeEl.getAttribute('datetime');
                    msg.timeText = timeEl.textContent;
                }
                
                // 이미지
                const images = [];
                for (const img of div.querySelectorAll('img')) {
                    const src = img.src || '';
                    const w = img.naturalWidth || img.width || 0;
                    if ((src.includes('scontent') || src.includes('fbcdn')) && w > 60 && w < 5000) {
                        images.push({
                            src: src,
                            width: w,
                            height: img.naturalHeight || img.height || 0,
                        });
                    }
                }
                if (images.length > 0) msg.images = images;
                
                // 비디오
                const videos = Array.from(div.querySelectorAll('video'))
                    .map(v => v.src || (v.querySelector('source')?.src || ''))
                    .filter(Boolean);
                if (videos.length > 0) msg.videos = videos;
                
                // 링크
                const links = Array.from(div.querySelectorAll('a[href]'))
                    .map(a => ({ url: a.href, text: a.textContent?.trim() }))
                    .filter(l => l.url && !l.url.includes('messenger.com') && l.url.startsWith('http'));
                if (links.length > 0) msg.links = links;
                
                messages.push(msg);
            }
            
            return {
                messages,
                count: messages.length,
            };
        })()
    """, mid_holder)
    
    return data

async def extract_thread_list(client, mid_holder):
    """대화 목록 추출"""
    print("📋 대화 목록 추출 중...")
    
    await evaluate(client, "window.location.href = 'https://www.messenger.com/'", mid_holder)
    await asyncio.sleep(3)
    
    data = await evaluate(client, r"""
        (async () => {
            const threads = [];
            const seen = new Set();
            
            // /t/ 링크 찾기
            const links = document.querySelectorAll('a[href]');
            for (const link of links) {
                const href = link.getAttribute('href') || '';
                const match = href.match(/\/t\/(\d+)/);
                if (!match) continue;
                
                const threadId = match[1];
                if (seen.has(threadId)) continue;
                seen.add(threadId);
                
                // 이름 찾기
                const text = link.textContent?.trim() || '';
                const parent = link.closest('[role="row"]');
                const allText = parent?.textContent?.trim() || '';
                
                threads.push({
                    threadId,
                    name: text.substring(0, 100),
                    preview: allText.substring(0, 200),
                    href: href.substring(0, 200),
                });
                
                if (threads.length >= 100) break;
            }
            
            return threads;
        })()
    """, mid_holder)
    
    return data

async def main():
    os.makedirs(OUTPUT, exist_ok=True)
    mid = [0]
    
    print("=" * 60)
    print("🔵 Facebook Messenger 메시지 추출")
    print("=" * 60)
    
    tab = await find_messenger_tab()
    if not tab:
        print("❌ Messenger 탭 없음")
        return
    
    print(f"✅ 탭: {tab['url']}")
    
    ws = await websockets.connect(tab["webSocketDebuggerUrl"], max_size=200*1024*1024)
    
    # 박보미 대화방으로 이동
    await evaluate(ws, f"window.location.href = 'https://www.messenger.com/t/{BOMI_ID}'", mid)
    await asyncio.sleep(3)
    
    # 스크롤
    print(f"\n📜 스크롤하여 메시지 로드 중...")
    prev_count = 0
    no_change = 0
    scrolls = 0
    
    for i in range(5000):
        result = await evaluate(ws, """
            (() => {
                const rows = document.querySelectorAll('[role="row"]');
                
                const main = document.querySelector('[role="main"]');
                if (main) {
                    const scrollable = main.querySelector('div[style*="overflow"]') || main;
                    scrollable.scrollTop = 0;
                    
                    scrollable.dispatchEvent(new WheelEvent('wheel', { deltaY: -1000, bubbles: true }));
                    main.dispatchEvent(new KeyboardEvent('keydown', { key: 'Home', keyCode: 36, bubbles: true }));
                }
                
                const grid = document.querySelector('[role="grid"]');
                if (grid) grid.scrollTop = 0;
                
                return rows.length;
            })()
        """, mid)
        
        current = result or 0
        scrolls += 1
        
        if current == prev_count:
            no_change += 1
            if no_change >= 15:
                print(f"  ✅ 스크롤 완료: {current} rows, {scrolls} scrolls")
                break
        else:
            no_change = 0
        
        if scrolls % 100 == 0:
            print(f"    ... {current} rows ({scrolls} scrolls)")
        
        prev_count = current
        await asyncio.sleep(0.15)
    
    # 메시지 추출
    data = await extract_detailed_messages(ws, mid)
    
    if data and not data.get("error"):
        msgs = data.get("messages", [])
        print(f"\n📊 추출 결과:")
        print(f"   메시지: {len(msgs)}개")
        
        # 발신자 분석
        parsed_msgs = []
        media_counts = {"images": 0, "videos": 0, "links": 0}
        
        for m in msgs:
            text = m.get("text", "")
            sender = parse_sender_from_text(text)
            
            # "원본 메시지:"가 있으면 앞부분과 병합
            if "원본 메시지:" in text:
                parts = text.split("원본 메시지:", 1)
                original_text = parts[1] if len(parts) > 1 else ""
                # 이전 메시지와 합치기
                if parsed_msgs and "original_text" not in parsed_msgs[-1]:
                    parsed_msgs[-1]["original_text"] = original_text
                continue
            
            parsed_msgs.append({
                "text": text,
                "sender": sender,
                "datetime": m.get("datetime"),
                "timeText": m.get("timeText"),
                "images": m.get("images", []),
                "videos": m.get("videos", []),
                "links": m.get("links", []),
            })
            
            media_counts["images"] += len(m.get("images", []))
            media_counts["videos"] += len(m.get("videos", []))
            media_counts["links"] += len(m.get("links", []))
        
        # 통계
        sender_counts = {}
        for p in parsed_msgs:
            s = p.get("sender") or "unknown"
            sender_counts[s] = sender_counts.get(s, 0) + 1
        
        print(f"\n   발신자별:")
        for s, c in sender_counts.items():
            print(f"     {s}: {c}개")
        print(f"\n   미디어: {media_counts}")
        
        # 저장
        output = {
            "thread_id": BOMI_ID,
            "thread_name": THREAD_NAME,
            "total_messages": len(parsed_msgs),
            "sender_counts": sender_counts,
            "media_counts": media_counts,
            "extracted_at": datetime.now().isoformat(),
            "messages": parsed_msgs,
        }
        
        filepath = os.path.join(OUTPUT, "chat_bomi_complete.json")
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(output, f, ensure_ascii=False, indent=2)
        print(f"\n💾 저장: {filepath}")
        
        # 미디어 URL 목록 저장
        all_media = []
        for m in parsed_msgs:
            for img in m.get("images", []):
                all_media.append({"type": "image", "url": img.get("src")})
            for vid in m.get("videos", []):
                all_media.append({"type": "video", "url": vid})
        
        if all_media:
            media_file = os.path.join(OUTPUT, "media_urls.json")
            with open(media_file, "w", encoding="utf-8") as f:
                json.dump(all_media, f, ensure_ascii=False, indent=2)
            print(f"💾 미디어 URL: {media_file} ({len(all_media)}개)")
        
        # 최근 메시지 출력
        print(f"\n{'─' * 60}")
        print("최근 메시지 (마지막 30개):")
        print(f"{'─' * 60}")
        for p in parsed_msgs[-30:]:
            s = p.get("sender", "?")
            t = p.get("text", "")[:100]
            media = ""
            if p.get("images"): media += f" 📷{len(p['images'])}"
            if p.get("videos"): media += f" 🎥{len(p['videos'])}"
            if p.get("links"): media += f" 🔗{len(p['links'])}"
            dt = p.get("timeText", "")[:20]
            print(f"  [{dt}] [{s}] {t}{media}")
    
    print(f"\n{'=' * 60}")
    print("✅ 완료!")
    print(f"{'=' * 60}")
    
    await ws.close()

if __name__ == "__main__":
    asyncio.run(main())
