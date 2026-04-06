#!/usr/bin/env python3
"""
마눌(박보미)과의 Messenger 대화 전체 추출
- DOM 스크래핑 방식 (스크롤 → 추출)
- 메시지 발신자 분류 개선
- 미디어 파일 수집
"""

import asyncio
import json
import os
import re
import time
from datetime import datetime

from cdp_client import MessengerCDPClient
from config import OUTPUT_DIR, MEDIA_DIR, BOMI_USER_ID


async def smart_scroll_up(client, max_scrolls=2000):
    """
    위로 스크롤하여 이전 메시지 로드 (개선된 버전)
    Messenger는 스크롤 이벤트로 메시지를 동적 로드함
    """
    print("📜 위로 스크롤하며 메시지 로딩...")
    
    # 스크롤 가능한 컨테이너 찾기
    await client.evaluate("""
        (() => {
            // 스크롤 컨테이너 식별
            window.__scrollContainer = null;
            const main = document.querySelector('[role="main"]');
            if (main) {
                // 스크롤 가능한 자식 찾기
                const find = (el) => {
                    if (el.scrollHeight > el.clientHeight && el.clientHeight > 100) {
                        return el;
                    }
                    for (const child of el.children) {
                        const found = find(child);
                        if (found) return found;
                    }
                    return null;
                };
                window.__scrollContainer = find(main) || main;
            }
        })()
    """)
    
    prev_row_count = 0
    no_change_streak = 0
    total_scrolls = 0
    
    for i in range(max_scrolls):
        result = await client.evaluate("""
            (() => {
                const rows = document.querySelectorAll('[role="row"]');
                const container = window.__scrollContainer;
                
                if (container) {
                    // 위로 스크롤 (여러 방법 시도)
                    container.scrollTo(0, 0);
                    container.scrollTop = 0;
                    
                    // wheel 이벤트 시뮬레이션
                    container.dispatchEvent(new WheelEvent('wheel', {
                        deltaY: -1000,
                        bubbles: true,
                    }));
                }
                
                // 또는 grid 사용
                const grid = document.querySelector('[role="grid"]');
                if (grid) {
                    grid.scrollTop = 0;
                    grid.dispatchEvent(new WheelEvent('wheel', {
                        deltaY: -1000,
                        bubbles: true,
                    }));
                }
                
                return {
                    rowCount: rows.length,
                    scrollTop: container ? container.scrollTop : -1,
                    scrollHeight: container ? container.scrollHeight : -1,
                };
            })()
        """)
        
        current = result.get("rowCount", 0) if result else 0
        total_scrolls += 1
        
        if current == prev_row_count:
            no_change_streak += 1
            if no_change_streak >= 8:
                print(f"  ✅ 더 이상 새 메시지 없음. 총 {current} rows, {total_scrolls} scrolls")
                break
        else:
            no_change_streak = 0
        
        prev_row_count = current
        
        if total_scrolls % 50 == 0:
            print(f"    ... {current} rows ({total_scrolls} scrolls, scrollH={result.get('scrollHeight', '?')})")
        
        await asyncio.sleep(0.3)
    
    return prev_row_count


async def extract_all_messages(client):
    """DOM에서 모든 메시지를 구조화하여 추출"""
    raw = await client.evaluate(r"""
        (async () => {
            const messages = [];
            const rows = document.querySelectorAll('[role="row"]');
            let currentSender = null;
            let currentDate = null;
            
            for (let idx = 0; idx < rows.length; idx++) {
                const row = rows[idx];
                const entry = { idx };
                
                // 전체 텍스트
                const fullText = row.textContent?.trim() || '';
                
                // aria-label로 발신자 판별
                const ariaLabel = row.getAttribute('aria-label') || '';
                
                // 발신자 판별 로직
                if (ariaLabel.includes('마눌') || ariaLabel.includes('보미') || 
                    ariaLabel.includes('Bomi') || ariaLabel.includes('박보미')) {
                    currentSender = '마눌';
                    entry.sender = '마눌';
                } else if (ariaLabel.includes('보낸 메시지') || ariaLabel.includes('You sent') ||
                           ariaLabel.includes('Hyo')) {
                    currentSender = '효섭';
                    entry.sender = '효섭';
                }
                
                // 프로필 이미지의 alt 텍스트로 발신자 확인
                const profileImg = row.querySelector('img[alt]');
                if (profileImg) {
                    const alt = profileImg.alt;
                    if (alt && alt !== '' && !alt.includes('이모티콘') && !alt.includes('sticker')) {
                        if (alt.includes('마눌') || alt.includes('보미') || alt.includes('Bomi')) {
                            entry.sender = '마눌';
                        }
                    }
                }
                
                if (!entry.sender && currentSender) {
                    entry.sender = currentSender;
                }
                
                // 텍스트 메시지
                const textDivs = row.querySelectorAll('div[dir="auto"]');
                const texts = [];
                for (const div of textDivs) {
                    const t = div.textContent?.trim();
                    if (t && t.length > 0) texts.push(t);
                }
                entry.texts = texts;
                
                // 날짜/시간
                const timeEl = row.querySelector('time');
                if (timeEl) {
                    entry.datetime = timeEl.getAttribute('datetime');
                    entry.timeText = timeEl.textContent?.trim();
                }
                
                // 날짜 구분자 체크
                if (texts.length === 1 && /^\d{4}/.test(texts[0]) && texts[0].length < 30) {
                    entry.isDateHeader = true;
                    currentDate = texts[0];
                    entry.dateHeader = texts[0];
                }
                
                // 이미지 (프로필 이미지 제외)
                const images = row.querySelectorAll('img');
                const imgData = [];
                for (const img of images) {
                    const src = img.src || '';
                    const alt = img.alt || '';
                    const w = img.naturalWidth || img.width || 0;
                    const h = img.naturalHeight || img.height || 0;
                    
                    // 프로필 이미지나 아이콘 필터링
                    if (w < 50 && h < 50) continue;
                    if (src.includes('emoji') || src.includes('platform-lookaside')) continue;
                    if (alt && !src.includes('scontent') && !src.includes('fbcdn')) continue;
                    
                    imgData.push({
                        src: src,
                        alt: alt,
                        width: w,
                        height: h,
                    });
                }
                if (imgData.length > 0) entry.images = imgData;
                
                // 비디오
                const videos = row.querySelectorAll('video');
                if (videos.length > 0) {
                    entry.videos = Array.from(videos).map(v => ({
                        src: v.src || v.querySelector('source')?.src || '',
                        poster: v.poster || '',
                    }));
                }
                
                // 오디오
                const audios = row.querySelectorAll('audio');
                if (audios.length > 0) {
                    entry.audios = Array.from(audios).map(a => ({
                        src: a.src || a.querySelector('source')?.src || '',
                    }));
                }
                
                // 링크
                const links = row.querySelectorAll('a[href]:not([href*="messenger.com"])');
                const linkData = [];
                for (const link of links) {
                    const href = link.href;
                    if (href && href.startsWith('http') && !href.includes('messenger.com')) {
                        linkData.push({
                            url: href,
                            text: link.textContent?.trim()?.substring(0, 200) || '',
                        });
                    }
                }
                if (linkData.length > 0) entry.links = linkData;
                
                // 파일 첨부
                const fileLinks = row.querySelectorAll('a[href*="cdn"], a[download]');
                if (fileLinks.length > 0) {
                    entry.files = Array.from(fileLinks).map(f => ({
                        url: f.href,
                        name: f.textContent?.trim() || f.download || 'file',
                    }));
                }
                
                // 리액션
                const reactionEls = row.querySelectorAll('[aria-label*="리액션"], [aria-label*="reaction"]');
                if (reactionEls.length > 0) {
                    entry.reactions = Array.from(reactionEls).map(r => 
                        r.textContent?.trim() || r.getAttribute('aria-label')
                    );
                }
                
                // 스티커
                const stickers = row.querySelectorAll('img[src*="sticker"], [role="img"][aria-label]');
                if (stickers.length > 0) {
                    entry.stickers = Array.from(stickers).map(s => ({
                        src: s.src || '',
                        label: s.getAttribute('aria-label') || s.alt || '',
                    }));
                }
                
                entry.ariaLabel = ariaLabel.substring(0, 300);
                entry.currentDate = currentDate;
                
                messages.push(entry);
            }
            
            return {
                messages,
                totalRows: rows.length,
                url: window.location.href,
                extractedAt: new Date().toISOString(),
            };
        })()
    """)
    
    return raw


async def main():
    print("=" * 60)
    print("🔵 마눌(박보미)과의 Messenger 대화 추출")
    print("=" * 60)
    
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    os.makedirs(MEDIA_DIR, exist_ok=True)
    
    client = MessengerCDPClient()
    await client.connect()
    
    try:
        # 사용자 확인
        user = await client.get_user_info()
        print(f"👤 {user.get('NAME')} (ID: {user.get('USER_ID')})")
        
        # 마눌 대화방으로 이동
        print(f"\n💬 마눌(박보미) 대화방으로 이동 중...")
        await client.navigate(f"https://www.messenger.com/t/{BOMI_USER_ID}")
        await asyncio.sleep(3)
        
        # 현재 상태 확인
        state = await client.evaluate("""
            ({
                url: window.location.href,
                title: document.title,
                rows: document.querySelectorAll('[role="row"]').length,
            })
        """)
        print(f"📍 {state}")
        
        # 스크롤해서 전체 메시지 로드
        total_rows = await smart_scroll_up(client, max_scrolls=2000)
        
        # 메시지 추출
        print("\n📝 메시지 추출 중...")
        result = await extract_all_messages(client)
        
        messages = result.get("messages", [])
        print(f"\n📊 추출 결과:")
        print(f"   총 row: {result.get('totalRows', 0)}")
        print(f"   추출된 메시지: {len(messages)}")
        
        # 발신자별 통계
        sender_counts = {}
        media_counts = {"images": 0, "videos": 0, "audios": 0, "files": 0, "stickers": 0}
        
        for msg in messages:
            sender = msg.get("sender", "unknown")
            sender_counts[sender] = sender_counts.get(sender, 0) + 1
            
            if msg.get("images"):
                media_counts["images"] += len(msg["images"])
            if msg.get("videos"):
                media_counts["videos"] += len(msg["videos"])
            if msg.get("audios"):
                media_counts["audios"] += len(msg["audios"])
            if msg.get("files"):
                media_counts["files"] += len(msg["files"])
            if msg.get("stickers"):
                media_counts["stickers"] += len(msg["stickers"])
        
        print(f"\n   발신자별:")
        for sender, count in sender_counts.items():
            print(f"     {sender}: {count}개")
        
        print(f"\n   미디어:")
        for mtype, count in media_counts.items():
            if count > 0:
                print(f"     {mtype}: {count}개")
        
        # 저장
        filepath = os.path.join(OUTPUT_DIR, f"chat_bomi_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump({
                "user": user,
                "thread_id": BOMI_USER_ID,
                "thread_name": "마눌 (박보미)",
                "total_messages": len(messages),
                "sender_counts": sender_counts,
                "media_counts": media_counts,
                "messages": messages,
                "extracted_at": datetime.now().isoformat(),
            }, f, ensure_ascii=False, indent=2)
        
        print(f"\n💾 저장: {filepath}")
        
        # 미디어 URL 수집 및 다운로드
        all_media_urls = []
        for msg in messages:
            for img in msg.get("images", []):
                if img.get("src"):
                    all_media_urls.append(("image", img["src"]))
            for vid in msg.get("videos", []):
                if vid.get("src"):
                    all_media_urls.append(("video", vid["src"]))
            for aud in msg.get("audios", []):
                if aud.get("src"):
                    all_media_urls.append(("audio", aud["src"]))
        
        if all_media_urls:
            print(f"\n📎 미디어 파일 {len(all_media_urls)}개 발견")
            media_list_path = os.path.join(OUTPUT_DIR, f"media_urls_bomi.json")
            with open(media_list_path, "w", encoding="utf-8") as f:
                json.dump(all_media_urls, f, ensure_ascii=False, indent=2)
            print(f"   미디어 URL 목록: {media_list_path}")
        
        # 최종 요약
        print(f"\n{'=' * 60}")
        print(f"✅ 추출 완료!")
        print(f"   메시지: {len(messages)}개")
        print(f"   미디어: {sum(media_counts.values())}개")
        print(f"   저장: {filepath}")
        print(f"{'=' * 60}")
        
    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
