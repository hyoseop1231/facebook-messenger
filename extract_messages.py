#!/usr/bin/env python3
"""
Facebook Messenger 메시지 추출기
CDP를 통해 DOM 스크래핑으로 대화 내용 추출

방식: 
1. Messenger 탭에서 대화 목록 가져오기
2. 각 대화방으로 이동
3. 스크롤해서 전체 메시지 로드
4. DOM에서 메시지 텍스트, 발신자, 시간, 미디어 추출
5. JSON으로 저장
"""

import asyncio
import json
import os
import re
import time
from datetime import datetime
import traceback

from cdp_client import MessengerCDPClient
from config import OUTPUT_DIR, MEDIA_DIR, USER_ID, BOMI_USER_ID


async def get_thread_list(client):
    """대화방 목록 가져오기 (DOM에서)"""
    # 메인 페이지로 이동
    await client.navigate("https://www.messenger.com/")
    await asyncio.sleep(2)
    
    threads = await client.evaluate("""
        (async () => {
            const threads = [];
            
            // 대화 목록 항목 찾기
            const items = document.querySelectorAll('a[href*="/t/"]');
            const seen = new Set();
            
            for (const item of items) {
                const href = item.getAttribute('href');
                const match = href.match(/\\/t\\/(\\d+)/);
                if (!match) continue;
                
                const threadId = match[1];
                if (seen.has(threadId)) continue;
                seen.add(threadId);
                
                // 대화 이름과 미리보기 추출
                const nameEl = item.querySelector('span[dir="auto"]');
                const name = nameEl ? nameEl.textContent.trim() : 'Unknown';
                
                // 마지막 메시지 미리보기
                const allSpans = item.querySelectorAll('span');
                let preview = '';
                for (const s of allSpans) {
                    const t = s.textContent.trim();
                    if (t && t !== name && t.length > 5) {
                        preview = t;
                    }
                }
                
                threads.push({
                    threadId,
                    name,
                    preview: preview.substring(0, 200),
                    href,
                });
            }
            
            return threads;
        })()
    """)
    
    return threads or []


async def get_archived_threads(client):
    """보관된 대화방 목록"""
    await client.navigate("https://www.messenger.com/archived/")
    await asyncio.sleep(2)
    
    threads = await client.evaluate("""
        (async () => {
            const threads = [];
            const items = document.querySelectorAll('a[href*="/t/"]');
            const seen = new Set();
            
            for (const item of items) {
                const href = item.getAttribute('href');
                const match = href.match(/\\/t\\/(\\d+)/);
                if (!match) continue;
                
                const threadId = match[1];
                if (seen.has(threadId)) continue;
                seen.add(threadId);
                
                const nameEl = item.querySelector('span[dir="auto"]');
                const name = nameEl ? nameEl.textContent.trim() : 'Unknown';
                
                threads.push({
                    threadId,
                    name,
                    href,
                    archived: true,
                });
            }
            return threads;
        })()
    """)
    
    return threads or []


async def scroll_to_load_all(client, max_scrolls=500, min_wait=0.5):
    """
    대화방에서 위로 스크롤해서 전체 메시지 로드
    Returns: 로드된 메시지 수
    """
    print("  📜 스크롤하여 메시지 로딩 중...")
    
    prev_count = 0
    no_change_count = 0
    total_scrolls = 0
    
    for i in range(max_scrolls):
        # 현재 메시지 수 확인 & 스크롤
        result = await client.evaluate("""
            (() => {
                const grid = document.querySelector('[role="grid"]');
                const rows = document.querySelectorAll('[role="row"]');
                
                if (grid) {
                    grid.scrollTop = 0; // 맨 위로 스크롤
                }
                
                // 또는 역방향 스크롤 (Messenger는 역순 로드)
                const scrollable = document.querySelector('[role="main"]');
                if (scrollable) {
                    const inner = scrollable.querySelector('[data-testid]') || scrollable.firstElementChild;
                    if (inner) inner.scrollTop = 0;
                }
                
                return {
                    rowCount: rows.length,
                    hasGrid: !!grid,
                };
            })()
        """)
        
        current_count = result.get("rowCount", 0) if result else 0
        total_scrolls += 1
        
        if current_count == prev_count:
            no_change_count += 1
            if no_change_count >= 5:
                print(f"  ✅ 스크롤 완료 (총 {current_count}개 row, {total_scrolls}번 스크롤)")
                break
        else:
            no_change_count = 0
            if total_scrolls % 20 == 0:
                print(f"    ... {current_count} rows loaded ({total_scrolls} scrolls)")
        
        prev_count = current_count
        await asyncio.sleep(min_wait)
    
    return prev_count


async def extract_messages_from_dom(client):
    """현재 대화방의 DOM에서 메시지 추출"""
    messages = await client.evaluate(r"""
        (async () => {
            const messages = [];
            const rows = document.querySelectorAll('[role="row"]');
            
            for (const row of rows) {
                const msg = {};
                
                // 발신자 (aria-label 또는 텍스트에서)
                const ariaLabel = row.getAttribute('aria-label') || '';
                
                // 텍스트 내용
                const textDivs = row.querySelectorAll('div[dir="auto"]');
                const texts = [];
                for (const div of textDivs) {
                    const t = div.textContent?.trim();
                    if (t) texts.push(t);
                }
                
                // 이미지
                const images = row.querySelectorAll('img');
                const imgUrls = [];
                for (const img of images) {
                    const src = img.src || img.getAttribute('data-src');
                    if (src && !src.includes('emoji') && !src.includes('avatar') && 
                        !src.includes('profile') && src.length > 50) {
                        imgUrls.push(src);
                    }
                }
                
                // 프로필 이미지 (발신자 구분용)
                const profileImg = row.querySelector('img[alt]');
                const senderFromImg = profileImg ? profileImg.alt : null;
                
                // 링크
                const links = row.querySelectorAll('a[href]');
                const linkUrls = [];
                for (const link of links) {
                    const href = link.href;
                    if (href && !href.includes('messenger.com') && href.startsWith('http')) {
                        linkUrls.push(href);
                    }
                }
                
                // 비디오
                const videos = row.querySelectorAll('video');
                const videoUrls = [];
                for (const v of videos) {
                    const src = v.src || v.querySelector('source')?.src;
                    if (src) videoUrls.push(src);
                }
                
                // 오디오 메시지
                const audios = row.querySelectorAll('audio');
                const audioUrls = [];
                for (const a of audios) {
                    const src = a.src || a.querySelector('source')?.src;
                    if (src) audioUrls.push(src);
                }
                
                // 시간 정보 - tooltip 또는 time 엘리먼트
                const timeEl = row.querySelector('time');
                const timestamp = timeEl ? timeEl.getAttribute('datetime') : null;
                const timeText = timeEl ? timeEl.textContent?.trim() : null;
                
                // 스티커
                const sticker = row.querySelector('img[src*="sticker"], img[src*="scontent"]');
                const stickerUrl = sticker ? sticker.src : null;
                
                // 반응 (emoji reactions)
                const reactions = [];
                const reactionEls = row.querySelectorAll('[aria-label*="reaction"], [aria-label*="리액션"]');
                for (const r of reactionEls) {
                    reactions.push(r.getAttribute('aria-label') || r.textContent);
                }
                
                // 날짜 구분자인지 확인
                const isDateSeparator = texts.length === 1 && 
                    (texts[0].match(/^\d{4}년/) || texts[0].match(/^\d{4}\.\s*\d/) || texts[0].match(/^20\d\d/));
                
                if (texts.length > 0 || imgUrls.length > 0 || videoUrls.length > 0 || 
                    audioUrls.length > 0 || stickerUrl) {
                    msg.texts = texts;
                    msg.sender = senderFromImg || (ariaLabel.includes('마눌') || ariaLabel.includes('보미') ? '마눌' : null);
                    msg.ariaLabel = ariaLabel.substring(0, 200);
                    msg.timestamp = timestamp;
                    msg.timeText = timeText;
                    msg.images = imgUrls;
                    msg.videos = videoUrls;
                    msg.audios = audioUrls;
                    msg.links = linkUrls;
                    msg.sticker = stickerUrl;
                    msg.reactions = reactions;
                    msg.isDateSeparator = isDateSeparator;
                    messages.push(msg);
                }
            }
            
            return {
                messages: messages,
                totalRows: rows.length,
                pageUrl: window.location.href,
                pageTitle: document.title,
            };
        })()
    """)
    
    return messages


async def extract_thread_messages(client, thread_id, thread_name, max_scrolls=500):
    """특정 대화방의 전체 메시지 추출"""
    print(f"\n💬 대화방: {thread_name} (ID: {thread_id})")
    
    # 대화방으로 이동
    await client.navigate(f"https://www.messenger.com/t/{thread_id}")
    await asyncio.sleep(3)
    
    # 스크롤하여 전체 메시지 로드
    row_count = await scroll_to_load_all(client, max_scrolls=max_scrolls)
    
    # DOM에서 메시지 추출
    print("  📝 메시지 추출 중...")
    result = await extract_messages_from_dom(client)
    
    if result:
        msg_count = len(result.get("messages", []))
        print(f"  ✅ {msg_count}개 메시지 추출 완료")
        return result
    
    return {"messages": [], "totalRows": 0}


async def extract_media_urls(client):
    """현재 대화방의 미디어 파일 URL 추출 (미디어 패널 열기)"""
    # 미디어/파일 패널 열기
    await client.evaluate("""
        (() => {
            // "미디어, 파일 및 링크" 패널 열기 시도
            const buttons = document.querySelectorAll('[aria-label*="미디어"], [aria-label*="Media"]');
            if (buttons.length > 0) buttons[0].click();
            
            // 또는 대화 정보 패널의 미디어 섹션
            const infoBtn = document.querySelector('[aria-label*="대화 정보"], [aria-label*="Conversation information"]');
            if (infoBtn) infoBtn.click();
        })()
    """)
    await asyncio.sleep(2)
    
    media = await client.evaluate("""
        (async () => {
            const media = { images: [], videos: [], files: [], audio: [] };
            
            // 이미지
            const imgs = document.querySelectorAll('img[src*="scontent"], img[src*="fbcdn"]');
            for (const img of imgs) {
                if (img.src && img.naturalWidth > 100) {
                    media.images.push(img.src);
                }
            }
            
            // 비디오
            const vids = document.querySelectorAll('video source, video[src]');
            for (const v of vids) {
                const src = v.src || v.getAttribute('src');
                if (src) media.videos.push(src);
            }
            
            // 파일 다운로드 링크
            const fileLinks = document.querySelectorAll('a[href*="download"], a[href*="attachment"]');
            for (const f of fileLinks) {
                media.files.push({
                    url: f.href,
                    name: f.textContent?.trim() || 'unknown',
                });
            }
            
            return media;
        })()
    """)
    
    return media


async def save_results(data, filename):
    """결과를 JSON 파일로 저장"""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    filepath = os.path.join(OUTPUT_DIR, filename)
    
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    
    print(f"💾 저장: {filepath}")
    return filepath


async def download_media(client, media_urls, thread_id):
    """미디어 파일 다운로드"""
    media_dir = os.path.join(MEDIA_DIR, thread_id)
    os.makedirs(media_dir, exist_ok=True)
    
    downloaded = []
    
    for i, url in enumerate(media_urls):
        try:
            # 브라우저를 통해 다운로드 (쿠키 포함)
            result = await client.evaluate(f"""
                (async () => {{
                    try {{
                        const resp = await fetch('{url}', {{ credentials: 'include' }});
                        const blob = await resp.blob();
                        const reader = new FileReader();
                        
                        return new Promise((resolve) => {{
                            reader.onloadend = () => {{
                                resolve({{
                                    data: reader.result,
                                    type: blob.type,
                                    size: blob.size,
                                }});
                            }};
                            reader.readAsDataURL(blob);
                        }});
                    }} catch(e) {{
                        return {{ error: e.toString() }};
                    }}
                }})()
            """)
            
            if result and not result.get("error"):
                ext = result["type"].split("/")[-1].split(";")[0] or "bin"
                filename = f"media_{i:04d}.{ext}"
                filepath = os.path.join(media_dir, filename)
                
                # data URL에서 바이너리 추출
                import base64
                data_part = result["data"].split(",", 1)[1] if "," in result["data"] else result["data"]
                with open(filepath, "wb") as f:
                    f.write(base64.b64decode(data_part))
                
                downloaded.append({
                    "filename": filename,
                    "type": result["type"],
                    "size": result["size"],
                    "original_url": url[:200],
                })
                print(f"    📥 {filename} ({result['size']} bytes)")
                
        except Exception as e:
            print(f"    ⚠️ 다운로드 실패: {str(e)[:100]}")
    
    return downloaded


async def main():
    """메인 추출 프로세스"""
    print("=" * 60)
    print("🔵 Facebook Messenger 메시지 추출기")
    print("=" * 60)
    
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    os.makedirs(MEDIA_DIR, exist_ok=True)
    
    client = MessengerCDPClient()
    
    try:
        await client.connect()
        
        # 페이지 로딩 대기
        print("⏳ 페이지 로딩 대기 중...")
        await asyncio.sleep(5)
        
        # 로그인 확인 및 사용자 정보 가져오기
        user = None
        for _ in range(5):
            user = await client.get_user_info()
            if user:
                break
            print("  ... 사용자 정보 대기 중 (로그인 필요?)")
            await asyncio.sleep(3)
            
        if not user:
            print("\n❌ 사용자 정보를 찾을 수 없습니다. Messenger에 로그인되어 있나요?")
            print("   브라우저 창에서 로그인을 확인해주세요.")
            # 로그인을 위해 잠시 대기할 수도 있음
            # await asyncio.sleep(60) 
            # return # 또는 종료
            user = {"NAME": "Unknown", "USER_ID": "Unknown"} # 더미 데이터로 계속 진행 시도

        print(f"\n👤 사용자: {user.get('NAME')} (ID: {user.get('USER_ID')})")
        
        # 1. 대화방 목록 가져오기
        print("\n📋 대화방 목록 가져오기...")
        threads = await get_thread_list(client)
        print(f"   일반 대화방: {len(threads)}개")
        
        # 보관된 대화방도
        archived = await get_archived_threads(client)
        print(f"   보관된 대화방: {len(archived)}개")
        
        all_threads = threads + archived
        
        # 대화방 목록 저장
        await save_results({
            "user": user,
            "threads": all_threads,
            "extracted_at": datetime.now().isoformat(),
        }, "thread_list.json")
        
        # 대화방 목록 출력
        print(f"\n{'─' * 50}")
        for i, t in enumerate(all_threads):
            archived_mark = " [보관됨]" if t.get("archived") else ""
            print(f"  {i+1}. {t['name']} (ID: {t['threadId']}){archived_mark}")
        
        # 2. 각 대화방 메시지 추출
        all_results = {}
        
        for i, thread in enumerate(all_threads):
            if i >= 1: 
                print("⚠️ 테스트 모드: 첫 번째 대화방만 추출하고 종료합니다.")
                break
            
            tid = thread["threadId"]
            tname = thread["name"]
            
            try:
                result = await extract_thread_messages(
                    client, tid, tname,
                    max_scrolls=1000  # 충분히 많이 스크롤
                )
                
                result["thread_info"] = thread
                result["extracted_at"] = datetime.now().isoformat()
                all_results[tid] = result
                
                # 개별 대화방 저장
                safe_name = re.sub(r'[^\w\-_]', '_', tname)
                await save_results(result, f"thread_{tid}_{safe_name}.json")
                
                # 미디어 URL 수집
                media_urls = []
                for msg in result.get("messages", []):
                    media_urls.extend(msg.get("images", []))
                    media_urls.extend(msg.get("videos", []))
                    media_urls.extend(msg.get("audios", []))
                    if msg.get("sticker"):
                        media_urls.append(msg["sticker"])
                
                if media_urls:
                    print(f"  📎 미디어 파일: {len(media_urls)}개")
                    # 미디어 다운로드
                    downloaded = await download_media(client, media_urls[:100], tid)  # 최대 100개
                    result["downloaded_media"] = downloaded
                
            except Exception as e:
                print(f"  ❌ 오류: {str(e)[:200]}")
                all_results[tid] = {"error": str(e), "thread_info": thread}
        
        # 3. 전체 결과 저장
        summary = {
            "user": user,
            "total_threads": len(all_threads),
            "extracted_at": datetime.now().isoformat(),
            "threads_summary": [],
        }
        
        for tid, result in all_results.items():
            msg_count = len(result.get("messages", []))
            summary["threads_summary"].append({
                "threadId": tid,
                "name": result.get("thread_info", {}).get("name", "Unknown"),
                "message_count": msg_count,
                "has_error": "error" in result,
            })
        
        await save_results(summary, "extraction_summary.json")
        
        # 최종 요약
        print(f"\n{'=' * 60}")
        print(f"✅ 추출 완료!")
        total_msgs = sum(len(r.get("messages", [])) for r in all_results.values())
        print(f"   총 대화방: {len(all_threads)}개")
        print(f"   총 메시지: {total_msgs}개")
        print(f"   저장 위치: {OUTPUT_DIR}")
        print(f"{'=' * 60}")

    except Exception as e:
        print(f"\n❌ 실행 중 치명적 오류 발생: {e}")
        import traceback
        traceback.print_exc()
        
    finally:
        print("\n🔒 브라우저 및 연결 종료...")
        await client.quit()


if __name__ == "__main__":
    asyncio.run(main())
