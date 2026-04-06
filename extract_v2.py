#!/usr/bin/env python3
"""
Facebook Messenger 메시지 추출 - 최종 개선 버전
- 더 정확한 메시지 버블 선택자 사용
- 발신자 개선된 패턴 매칭
- 중복 제거
"""

import asyncio
import json
import os
import aiohttp
import websockets
import re
from datetime import datetime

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

def determine_sender(text, context_text=""):
    """텍스트로 발신자 결정"""
    if not text:
        return None
    
    # 패턴 1: "회원님이 X에게 보낸 답장" = 나(효섭)이 X에게 보낸 것
    if re.search(r'회원님이.*?에게.*?보낸 답장원본 메시지[:]', text):
        # 누구에게 보낸 것인지 확인
        match = re.search(r'회원님이(.+?)에게.*?보낸 답장', text)
        if match:
            recipient = match.group(1).strip()
            if '마눌' in recipient or '보미' in recipient or '박보미' in recipient:
                return '효섭'  # 내가 마눌에게 보낸 것
    
    # 패턴 2: "X님의 답장" (보낸 답장 아님) = X가 보낸 것
    if re.search(r'(마눌|보미|Bomi|박보미)님의 답장', text):
        if '보낸 답장' not in text or '원본 메시지' in text:
            return '마눌'
    
    # 패턴 3: "X님께 보낸 답장" = 나가 X에게 보낸 것
    if re.search(r'마눌님께.*?보낸 답장', text):
        return '효섭'
    
    # 패턴 4: context에 따라 결정
    if context_text:
        if '마눌' in text and '회원님이' in text:
            return '효섭'
        if '마눌' in text and '님의 답장' in context_text and '보낸' not in text:
            return '마눌'
    
    return 'unknown'

async def main():
    os.makedirs(OUTPUT, exist_ok=True)
    mid = [0]
    
    print("=" * 60)
    print("🔵 Facebook Messenger 메시지 추출 v2")
    print("=" * 60)
    
    tab = await find_messenger_tab()
    if not tab:
        print("❌ Messenger 탭 없음")
        return
    
    print(f"✅ 탭: {tab['url']}")
    
    ws = await websockets.connect(tab["webSocketDebuggerUrl"], max_size=200*1024*1024)
    
    # 현재 URL 확인
    url = await evaluate(ws, "window.location.href", mid)
    print(f"📍 현재: {url}")
    
    # 스크롤
    print(f"\n📜 스크롤하여 전체 메시지 로드...")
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
        await asyncio.sleep(0.12)
    
    # 메시지 추출
    print(f"\n📝 메시지 추출 중...")
    data = await evaluate(ws, r"""
        (async () => {
            const messages = [];
            const processed = new Set();
            
            // 모든 [role="row"] 순회
            const rows = document.querySelectorAll('[role="row"]');
            
            for (let i = 0; i < rows.length; i++) {
                const row = rows[i];
                const text = row.textContent?.trim() || '';
                
                // 너무 짧거나 너무 긴 건너뜀
                if (text.length < 3 || text.length > 5000) continue;
                
                // 중복 건너뜀
                const hash = text.substring(0, 500);
                if (processed.has(hash)) continue;
                processed.add(hash);
                
                const msg = { text: text, rowIdx: i };
                
                // 시간
                const timeEl = row.querySelector('time');
                if (timeEl) {
                    msg.datetime = timeEl.getAttribute('datetime');
                    msg.timeText = timeEl.textContent?.trim();
                }
                
                // 이미지
                const images = [];
                for (const img of row.querySelectorAll('img')) {
                    const src = img.src || '';
                    const w = img.naturalWidth || img.width || 0;
                    const h = img.naturalHeight || img.height || 0;
                    
                    if ((src.includes('scontent') || src.includes('fbcdn')) && 
                        w > 60 && w < 5000 && h > 60) {
                        // 크기 기준으로 중복 제거
                        const sizeKey = w + 'x' + h;
                        images.push({ src, width: w, height: h, sizeKey: sizeKey });
                    }
                }
                
                // 이미지 중복 제거 (같은 크기)
                const uniqueImages = [];
                const imgSeen = new Set();
                for (const img of images) {
                    if (!imgSeen.has(img.sizeKey)) {
                        imgSeen.add(img.sizeKey);
                        uniqueImages.push({ src: img.src, width: img.width, height: img.height });
                    }
                }
                if (uniqueImages.length > 0) msg.images = uniqueImages;
                
                // 비디오
                const videos = Array.from(row.querySelectorAll('video'))
                    .map(v => v.src || (v.querySelector('source')?.src || ''))
                    .filter(Boolean);
                if (videos.length > 0) msg.videos = videos;
                
                // 링크 (messenger.com 제외)
                const links = Array.from(row.querySelectorAll('a[href]'))
                    .map(a => ({ url: a.href, text: a.textContent?.trim() }))
                    .filter(l => l.url && !l.url.includes('messenger.com') && 
                                 l.url.startsWith('http') && l.url.length > 20);
                if (links.length > 0) msg.links = links;
                
                messages.push(msg);
            }
            
            return {
                totalRows: rows.length,
                messages,
                extractedCount: messages.length,
            };
        })()
    """, mid)
    
    if data and not data.get("error"):
        msgs = data.get("messages", [])
        print(f"\n📊 추출 결과:")
        print(f"   총 rows: {data.get('totalRows')}")
        print(f"   추출된 메시지: {data.get('extractedCount')}")
        
        # 발신자 분석 및 정리
        clean_msgs = []
        media_counts = {"images": 0, "videos": 0, "links": 0}
        all_media_urls = []
        
        for m in msgs:
            text = m.get("text", "")
            if not text: continue
            
            # 날짜 헤더 건너뜀
            if re.match(r'^20\d{2}년', text) and len(text) < 30:
                continue
            
            sender = determine_sender(text)
            
            # "원본 메시지:" 뒤의 텍지만 사용
            if "원본 메시지:" in text:
                parts = text.split("원본 메시지:", 1)
                clean_text = parts[1] if len(parts) > 1 else text
            else:
                clean_text = text
            
            # 회원님이... 보낸 답장 앞부분 제거
            clean_text = re.sub(r'회원님이.+?보낸 답장원본 메시지[:]', '', clean_text)
            clean_text = clean_text.strip()
            
            if not clean_text:
                continue
            
            images = m.get("images", [])
            videos = m.get("videos", [])
            links = m.get("links", [])
            
            # 미디어 카운트
            if images:
                media_counts["images"] += len(images)
                all_media_urls.extend([{"type": "image", "url": img["src"]} for img in images])
            if videos:
                media_counts["videos"] += len(videos)
                all_media_urls.extend([{"type": "video", "url": v} for v in videos])
            if links:
                media_counts["links"] += len(links)
            
            clean_msgs.append({
                "text": clean_text,
                "sender": sender,
                "datetime": m.get("datetime"),
                "timeText": m.get("timeText"),
                "images": images,
                "videos": videos,
                "links": links,
                "hasMedia": bool(images or videos or links),
            })
        
        # 통계
        sender_counts = {}
        for m in clean_msgs:
            s = m.get("sender") or "unknown"
            sender_counts[s] = sender_counts.get(s, 0) + 1
        
        print(f"\n   발신자별:")
        for s, c in sender_counts.items():
            print(f"     {s}: {c}개")
        print(f"\n   미디어: {media_counts}")
        
        # 저장
        output = {
            "thread_id": BOMI_ID,
            "thread_name": THREAD_NAME,
            "total_messages": len(clean_msgs),
            "sender_counts": sender_counts,
            "media_counts": media_counts,
            "extracted_at": datetime.now().isoformat(),
            "messages": clean_msgs,
        }
        
        filepath = os.path.join(OUTPUT, "messenger_bomi.json")
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(output, f, ensure_ascii=False, indent=2)
        print(f"\n💾 저장: {filepath}")
        
        # 미디어 URL 저장
        if all_media_urls:
            # URL 중복 제거
            seen_urls = set()
            unique_media = []
            for m in all_media_urls:
                url = m["url"]
                if url not in seen_urls:
                    seen_urls.add(url)
                    unique_media.append(m)
            
            media_file = os.path.join(OUTPUT, "media_urls.json")
            with open(media_file, "w", encoding="utf-8") as f:
                json.dump(unique_media, f, ensure_ascii=False, indent=2)
            print(f"💾 미디어 URL: {media_file} ({len(unique_media)}개)")
        
        # 메시지 출력
        print(f"\n{'─' * 70}")
        print("전체 메시지 (최신순):")
        print(f"{'─' * 70}")
        
        # 발신자별 그룹화
        for sender in ["효섭", "마눌", "unknown"]:
            msgs_by_sender = [m for m in clean_msgs if m.get("sender") == sender]
            if not msgs_by_sender: continue
            
            print(f"\n[{sender}] ({len(msgs_by_sender)}개):")
            for m in msgs_by_sender:
                text = m.get("text", "")[:120]
                media = ""
                if m.get("images"): media += f" 📷{len(m['images'])}"
                if m.get("videos"): media += f" 🎥{len(m['videos'])}"
                if m.get("links"): media += f" 🔗{len(m['links'])}"
                dt = (m.get("timeText") or "")[:25]
                print(f"  {dt} {text}{media}")
    
    print(f"\n{'=' * 60}")
    print("✅ 완료!")
    print(f"{'=' * 60}")
    
    await ws.close()

if __name__ == "__main__":
    asyncio.run(main())
