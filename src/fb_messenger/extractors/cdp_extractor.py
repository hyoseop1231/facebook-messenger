"""CDP-based message extractor for live Messenger DOM scraping.

Consolidates the extraction logic from extract_recent.py and update.py
into a single class that supports full, incremental, and recent extraction
modes via Chrome DevTools Protocol.

Migrated from:
    - extract_recent.py: Full extraction with scroll-and-scrape
    - update.py: Incremental extraction with timestamp filtering
"""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

import aiohttp
import websockets
import websockets.asyncio.client

from fb_messenger.cdp.evaluator import evaluate
from fb_messenger.extractors.base import ExtractionMode, ExtractResult
from fb_messenger.logging_config import get_logger
from fb_messenger.models.thread import ThreadData
from fb_messenger.processing.normalizer import MessageNormalizer, parse_dom_timestamp

if TYPE_CHECKING:
    from fb_messenger.settings import Settings

logger = get_logger(__name__)

# Maximum WebSocket frame size: 200 MB (matches original scripts)
_MAX_WS_SIZE: int = 200 * 1024 * 1024

# Default thread name used in output metadata
_DEFAULT_THREAD_NAME: str = "\ub9c8\ub20c (\ubc15\ubcf4\ubbf8)"
_LOGIN_MARKERS: tuple[str, ...] = (
    "login.php",
    "/login/",
    "/login?",
    "checkpoint_interstitial",
    "login/checkpoint",
    "checkpoint/start",
    "/checkpoint/",
)
_SCROLLABLE_PICKER_JS = r"""
(() => {
    const candidates = Array.from(document.querySelectorAll('*'))
        .filter(el => {
            const cs = getComputedStyle(el);
            const overflowY = cs.overflowY || cs.overflow || '';
            return (overflowY.includes('auto') || overflowY.includes('scroll')) &&
                el.clientHeight > 0 &&
                (el.scrollHeight - el.clientHeight) > 40;
        })
        .sort((a, b) => (b.scrollHeight - b.clientHeight) - (a.scrollHeight - a.clientHeight));
    return candidates[0] || null;
})()
"""


class CDPExtractor:
    """Extract messages from a live Messenger tab via Chrome DevTools Protocol.

    Supports three extraction modes:
    - FULL: Scroll through the entire conversation and extract all messages.
    - INCREMENTAL: Extract only messages newer than a given timestamp.
    - RECENT: Extract messages since the backup last timestamp (post-E2E).

    Usage::

        extractor = CDPExtractor(settings)
        result = await extractor.extract(ExtractionMode.FULL)
        result = await extractor.extract(ExtractionMode.INCREMENTAL, last_ts=1727502081898)
    """

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._debug_port: int = settings.chrome.debug_port
        self._debug_url: str = settings.chrome.debug_url
        self._bomi_id: str = settings.messenger.bomi_user_id
        self._thread_url: str = settings.messenger.preferred_thread_url
        self._backup_last_ts: int = settings.backup.last_timestamp_ms
        self._normalizer = MessageNormalizer()
        self._ws: websockets.asyncio.client.ClientConnection | None = None
        self._mid: list[int] = [0]

    async def extract(
        self,
        mode: ExtractionMode = ExtractionMode.FULL,
        since_timestamp_ms: int | None = None,
    ) -> ExtractResult:
        """Main entry point -- routes to the appropriate extraction strategy.

        Args:
            mode: Extraction scope (full, incremental, or recent).
            since_timestamp_ms: For INCREMENTAL mode, the timestamp in
                milliseconds after which to extract messages. Ignored
                for FULL and RECENT modes.

        Returns:
            An ExtractResult containing extracted thread data.
        """
        logger.info(
            "cdp_extract_start",
            mode=mode.value,
            since_timestamp_ms=since_timestamp_ms,
        )

        try:
            await self._connect()
            if not await self._navigate_to_thread():
                logger.error("cdp_thread_navigation_failed")
                return ExtractResult(
                    data=ThreadData(source="dom_scraping"),
                    source="dom_scraping",
                    message_count=0,
                    metadata={"error": "Thread navigation failed"},
                )

            if mode == ExtractionMode.FULL:
                raw_messages = await self._extract_full()
            elif mode == ExtractionMode.INCREMENTAL:
                last_ts = since_timestamp_ms or 0
                raw_messages = await self._extract_incremental(last_ts)
            elif mode == ExtractionMode.RECENT:
                raw_messages = await self._extract_recent()
            else:
                raw_messages = await self._extract_full()

            return self._build_result(raw_messages)
        finally:
            await self._disconnect()

    async def _extract_full(self) -> list[dict[str, Any]]:
        """Full extraction -- scroll all messages and extract all.

        Scrolls to the top of the conversation to load all messages,
        then extracts everything visible in the DOM.

        Returns:
            List of raw message dicts from DOM extraction.
        """
        logger.info("cdp_full_extraction_start")
        await self._scroll_to_load()
        data = await self._extract_messages()

        if not data or (isinstance(data, dict) and data.get("error")):
            logger.error("cdp_full_extraction_failed", data=data)
            return []

        messages: list[dict[str, Any]] = data.get("messages", [])
        logger.info(
            "cdp_full_extraction_complete",
            total_rows=data.get("totalRows"),
            extracted_count=len(messages),
        )
        return messages

    async def _extract_incremental(self, last_ts: int) -> list[dict[str, Any]]:
        """Incremental extraction -- only messages after last_ts.

        Scrolls upward until reaching messages older than last_ts,
        collecting only new messages along the way.

        Args:
            last_ts: Timestamp in milliseconds; only extract messages
                newer than this value.

        Returns:
            List of raw message dicts newer than last_ts.
        """
        logger.info(
            "cdp_incremental_extraction_start",
            last_ts=last_ts,
            last_date=datetime.fromtimestamp(last_ts / 1000, tz=UTC).isoformat() if last_ts > 0 else "N/A",
        )
        await self._scroll_to_latest()
        scraped, reached_existing = await self._incremental_scrape(last_ts)
        logger.info(
            "cdp_incremental_extraction_complete",
            scraped_count=len(scraped),
            reached_existing=reached_existing,
        )
        return scraped

    async def _extract_recent(self) -> list[dict[str, Any]]:
        """Recent extraction -- messages since the backup last timestamp.

        Uses the backup_last_ts from settings as the cutoff for
        incremental extraction.

        Returns:
            List of raw message dicts since backup last timestamp.
        """
        logger.info(
            "cdp_recent_extraction_start",
            backup_last_ts=self._backup_last_ts,
        )
        return await self._extract_incremental(self._backup_last_ts)

    # ------------------------------------------------------------------
    # Connection management
    # ------------------------------------------------------------------

    async def _connect(self) -> None:
        """Connect to the Messenger tab via raw WebSocket.

        Queries Chrome's debug JSON endpoint for available tabs,
        finds the Messenger tab, and opens a WebSocket connection.

        Raises:
            RuntimeError: If no Messenger tab is found or Chrome is
                not reachable.
        """
        logger.info("cdp_connecting", debug_url=self._debug_url)

        try:
            async with aiohttp.ClientSession() as session, session.get(f"{self._debug_url}/json") as resp:
                tabs: list[dict[str, Any]] = await resp.json()
        except Exception as exc:
            msg = f"Cannot reach Chrome debug endpoint at {self._debug_url}: {exc}"
            logger.error("cdp_connect_failed", error=str(exc))
            raise RuntimeError(msg) from exc

        target_tab: dict[str, Any] | None = None
        for tab in tabs:
            url = tab.get("url", "")
            if "messenger.com" in url and tab.get("type") == "page":
                target_tab = tab
                break

        if not target_tab:
            msg = (
                f"No Messenger tab found. Open messenger.com in Chrome with --remote-debugging-port={self._debug_port}."
            )
            logger.error("cdp_no_messenger_tab")
            raise RuntimeError(msg)

        ws_url: str = target_tab.get("webSocketDebuggerUrl", "")
        if not ws_url:
            raise RuntimeError("Messenger tab has no webSocketDebuggerUrl.")

        self._ws = await websockets.connect(ws_url, max_size=_MAX_WS_SIZE)
        self._mid = [0]

        logger.info(
            "cdp_connected",
            title=target_tab.get("title", ""),
            url=target_tab.get("url", ""),
        )

    async def _disconnect(self) -> None:
        """Close the WebSocket connection if open."""
        if self._ws:
            try:
                await self._ws.close()
            except Exception as exc:
                logger.warning("cdp_disconnect_error", error=str(exc))
            finally:
                self._ws = None

    async def _evaluate(self, expression: str, timeout: int = 120) -> Any:
        """Evaluate a JavaScript expression via the raw CDP WebSocket.

        Args:
            expression: JavaScript code to evaluate.
            timeout: Maximum wait time in seconds.

        Returns:
            The deserialized JavaScript return value.

        Raises:
            RuntimeError: If WebSocket is not connected.
        """
        if not self._ws:
            raise RuntimeError("WebSocket is not connected. Call _connect() first.")
        return await evaluate(self._ws, expression, self._mid, timeout=timeout)

    async def _send_cdp(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        """Send a raw CDP command over the current websocket."""
        if not self._ws:
            raise RuntimeError("WebSocket is not connected. Call _connect() first.")
        self._mid[0] += 1
        mid = self._mid[0]
        await self._ws.send(json.dumps({"id": mid, "method": method, "params": params}))
        while True:
            raw: str | bytes = await self._ws.recv()
            resp: dict[str, Any] = json.loads(raw)
            if resp.get("id") == mid:
                return resp

    # ------------------------------------------------------------------
    # Navigation
    # ------------------------------------------------------------------

    @staticmethod
    def _is_login_required_url(url: str | None) -> bool:
        lowered = str(url or "").lower()
        return any(marker in lowered for marker in _LOGIN_MARKERS)

    def _is_target_thread_url(self, url: str | None) -> bool:
        current = str(url or "").split("?", 1)[0].rstrip("/")
        target = str(self._thread_url or "").split("?", 1)[0].rstrip("/")
        if not target:
            return False
        return current == target

    async def _scroll_to_latest(self) -> None:
        """Move the viewport to the latest visible messages."""
        await self._evaluate(
            """
        (() => {
            const scrollable = """
            + _SCROLLABLE_PICKER_JS
            + """;
            if (!scrollable) return false;
            scrollable.scrollTop = scrollable.scrollHeight;
            scrollable.dispatchEvent(new WheelEvent('wheel', {deltaY: 4000, bubbles: true}));
            return true;
        })()
        """
        )
        await asyncio.sleep(1.0)

    async def _get_scrollable_center(self) -> dict[str, Any] | None:
        """Get the center point of the active scrollable message pane."""
        return await self._evaluate(
            """
        (() => {
            const candidates = Array.from(document.querySelectorAll('*'))
                .filter(el => {
                    const cs = getComputedStyle(el);
                    const ov = cs.overflowY || cs.overflow || '';
                    return (ov.includes('auto') || ov.includes('scroll')) &&
                        el.clientHeight > 0 &&
                        (el.scrollHeight - el.clientHeight) > 40;
                })
                .sort((a, b) => (b.scrollHeight - b.clientHeight) - (a.scrollHeight - a.clientHeight));
            const scrollable = candidates[0];
            if (!scrollable) return null;
            const rect = scrollable.getBoundingClientRect();
            return {
                x: rect.left + rect.width / 2,
                y: rect.top + rect.height / 2,
                scrollTop: scrollable.scrollTop,
                scrollHeight: scrollable.scrollHeight,
                clientHeight: scrollable.clientHeight,
            };
        })()
        """
        )

    async def _wheel_scroll(self, delta_y: float, repeats: int = 1, pause: float = 0.2) -> None:
        """Scroll the active pane using real mouse wheel CDP input."""
        center = await self._get_scrollable_center()
        if not center:
            return
        for _ in range(repeats):
            await self._send_cdp(
                "Input.dispatchMouseEvent",
                {
                    "type": "mouseWheel",
                    "x": center["x"],
                    "y": center["y"],
                    "deltaX": 0,
                    "deltaY": delta_y,
                    "pointerType": "mouse",
                },
            )
            await asyncio.sleep(pause)

    async def _navigate_to_thread(self) -> bool:
        """Navigate to the target conversation thread.

        Navigates to the Bomi conversation URL and waits for the page
        to load with message rows visible.

        Returns:
            True if navigation succeeded and messages are visible.
        """
        if not self._ws:
            return False

        current_url = await self._evaluate("window.location.href")
        if self._is_login_required_url(current_url):
            logger.error("cdp_login_required", url=current_url)
            return False
        if not self._is_target_thread_url(current_url):
            logger.info("cdp_navigating_to_thread", url=self._thread_url)
            await self._evaluate(f"window.location.href = '{self._thread_url}'")
            await asyncio.sleep(3)

        for attempt in range(30):
            ready = await self._evaluate("document.readyState")
            current_url = await self._evaluate("window.location.href")
            if self._is_login_required_url(current_url):
                logger.error("cdp_login_required", url=current_url)
                return False
            rows = await self._evaluate("document.querySelectorAll('[role=\"row\"]').length")
            if ready == "complete" and rows and rows > 0:
                logger.info("cdp_thread_loaded", rows=rows, attempts=attempt + 1)
                return True
            await asyncio.sleep(0.5)

        logger.warning("cdp_thread_load_timeout")
        return False

    # ------------------------------------------------------------------
    # Scrolling
    # ------------------------------------------------------------------

    async def _scroll_to_load(self, max_scrolls: int = 3000) -> int:
        """Scroll upward to load all messages in the conversation.

        Args:
            max_scrolls: Maximum number of scroll iterations.

        Returns:
            The final count of row elements in the DOM.
        """
        logger.info("cdp_scroll_start", max_scrolls=max_scrolls)
        prev_count: int = 0
        no_change: int = 0

        for i in range(max_scrolls):
            result = await self._evaluate(
                """
            (() => {
                const rows = document.querySelectorAll('[role="row"]');
                const scrollable = """
                + _SCROLLABLE_PICKER_JS
                + """;
                if (scrollable) {
                    scrollable.scrollTop = 0;
                    scrollable.dispatchEvent(new WheelEvent('wheel', {deltaY: -2000, bubbles: true}));
                }
                return rows.length;
            })()
            """
            )

            current: int = result or 0
            if current == prev_count:
                no_change += 1
                if no_change >= 20:
                    logger.info(
                        "cdp_scroll_complete",
                        rows=current,
                        scrolls=i + 1,
                    )
                    break
            else:
                no_change = 0

            if (i + 1) % 200 == 0:
                logger.debug("cdp_scroll_progress", rows=current, scrolls=i + 1)

            prev_count = current
            await asyncio.sleep(0.1)

        return prev_count

    # ------------------------------------------------------------------
    # Message extraction (full -- from extract_recent.py)
    # ------------------------------------------------------------------

    async def _extract_messages(self) -> dict[str, Any] | None:
        """Extract all messages from the DOM using the full extraction JS.

        This JavaScript block is preserved exactly from extract_recent.py
        lines 118-289 (the main extraction r-string).

        Returns:
            A dict with keys: totalRows, extractedCount, messages, url.
            Or None if evaluation failed.
        """
        data = await self._evaluate(r"""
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

                const files = Array.from(row.querySelectorAll('a[href]'))
                    .map(a => ({
                        url: a.href || '',
                        name: (a.getAttribute('download') || a.textContent || a.getAttribute('aria-label') || '').trim()
                    }))
                    .filter(item => {
                        if (!item.url) return false;
                        const label = `${item.name} ${item.url}`.toLowerCase();
                        return !!(item.name ||
                            item.url.includes('attachment') ||
                            /\.(pdf|docx?|xlsx?|pptx?|hwpx?|hwp|zip|jpg|jpeg|png|gif|mp4|mov|m4a|txt|csv)(\?|$)/i.test(label));
                    });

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
                if (files.length > 0) msg.files = files;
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
        """)

        result: dict[str, Any] | None = data
        return result

    # ------------------------------------------------------------------
    # Visible message extraction (from update.py)
    # ------------------------------------------------------------------

    async def _extract_visible_messages(self) -> list[dict[str, Any]]:
        """Extract currently visible messages from the DOM.

        This JavaScript block is preserved exactly from update.py
        lines 100-206 (the visible message extraction).

        Returns:
            List of raw message dicts from visible DOM rows.
        """
        data = await self._evaluate(r"""
        (() => {
            const messages = [];
            const rows = document.querySelectorAll('[role="row"]');
            const processed = new Set();
            let lastSender = null;
            let lastDateHeader = null;
            let lastTimestampLabel = null;
            const cleanText = (value) => (value || '').replace(/\u00a0/g, ' ').replace(/\s+/g, ' ').trim();
            const spanTexts = (row) => Array.from(row.querySelectorAll('span')).map(el => cleanText(el.textContent)).filter(Boolean);
            const isTimestampRow = (label) => /^(오늘|어제)\s+(오전|오후)\s+\d{1,2}:\d{2}$/.test(label) ||
                /^\d{4}년\s*\d{1,2}월\s*\d{1,2}일(\s+(오전|오후)\s+\d{1,2}:\d{2})?$/.test(label) ||
                /^\d{2}\.\s*\d{1,2}\.\s*\d{1,2}\.\s*(오전|오후)\s*\d{1,2}:\d{2}$/.test(label) ||
                /^\d{1,2}분 전$/.test(label) ||
                /^\d{1,2}시간 전$/.test(label);

            for (let i = 0; i < rows.length; i++) {
                const row = rows[i];
                const ariaLabel = row.getAttribute('aria-label') || '';
                const textContent = row.textContent?.trim() || '';
                const spans = spanTexts(row);
                const primarySpan = spans.find(s => s !== '·' && s !== 'Enter') || '';

                // 날짜 구분자
                const dateMatch = textContent.match(/^(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일$/);
                if (dateMatch) {
                    lastDateHeader = `${dateMatch[1]}-${String(dateMatch[2]).padStart(2,'0')}-${String(dateMatch[3]).padStart(2,'0')}`;
                    continue;
                }

                if (primarySpan && isTimestampRow(primarySpan) && !row.querySelector('div[dir="auto"]')) {
                    lastTimestampLabel = primarySpan;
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

                // 발신자 감지
                let sender = null;
                if (ariaLabel) {
                    if (ariaLabel.includes('보낸 메시지') || ariaLabel.includes('You sent')) sender = '효섭';
                    else if (ariaLabel.includes('마눌') || ariaLabel.includes('보미') || ariaLabel.includes('Bomi')) sender = '마눌';
                }
                if (!sender) {
                    if (spans.includes('보낸 메시지')) sender = '효섭';
                    else if (spans.includes('박보미') || spans.includes('마눌') || spans.includes('보미') || spans.includes('Bomi')) sender = '마눌';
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
                const links = Array.from(row.querySelectorAll('a[href]'))
                    .map(a => ({url: a.href, text: a.textContent?.trim()?.substring(0, 200)}))
                    .filter(l => l.url && l.url.startsWith('http') &&
                                 !l.url.includes('messenger.com') &&
                                 !l.url.includes('facebook.com/100'));
                const stickers = Array.from(row.querySelectorAll('img[src*="sticker"], [role="img"][aria-label*="스티커"]'))
                    .map(s => ({src: s.src || '', label: s.getAttribute('aria-label') || s.alt || ''}))
                    .filter(s => s.src || s.label);
                const files = Array.from(row.querySelectorAll('a[href]'))
                    .map(a => ({
                        url: a.href || '',
                        name: (a.getAttribute('download') || a.textContent || a.getAttribute('aria-label') || '').trim()
                    }))
                    .filter(item => {
                        if (!item.url) return false;
                        const label = `${item.name} ${item.url}`.toLowerCase();
                        return !!(item.name ||
                            item.url.includes('attachment') ||
                            /\.(pdf|docx?|xlsx?|pptx?|hwpx?|hwp|zip|jpg|jpeg|png|gif|mp4|mov|m4a|txt|csv)(\?|$)/i.test(label));
                    });

                const hasMedia = images.length > 0 || videos.length > 0 || audios.length > 0 ||
                    links.length > 0 || stickers.length > 0 || files.length > 0;
                if (texts.length === 0 && !hasMedia) continue;

                const msgText = texts.join('|') || `${sender}|media:${images.length}:${videos.length}:${files.length}`;
                const hash = msgText.substring(0, 300);
                if (processed.has(hash)) continue;
                processed.add(hash);

                const msg = {
                    text: texts.join('\n'),
                    sender: sender,
                    datetime: timestamp,
                    timeText: timeText,
                    dateHeader: lastDateHeader,
                    timestampLabel: lastTimestampLabel,
                };
                if (images.length > 0) msg.images = images;
                if (videos.length > 0) msg.videos = videos;
                if (audios.length > 0) msg.audios = audios;
                if (links.length > 0) msg.links = links;
                if (stickers.length > 0) msg.stickers = stickers;
                if (files.length > 0) msg.files = files;

                messages.push(msg);
            }
            return messages;
        })()
        """)
        return data or []

    # ------------------------------------------------------------------
    # Incremental scraping (from update.py)
    # ------------------------------------------------------------------

    async def _incremental_scrape(
        self,
        last_ts: int,
        max_scrolls: int = 120,
    ) -> tuple[list[dict[str, Any]], bool]:
        """Incrementally scrape messages newer than last_ts.

        Scrolls upward from the most recent messages, collecting only
        those with timestamps after last_ts. Stops when it encounters
        enough existing (older) messages.

        Args:
            last_ts: Timestamp threshold in milliseconds.
            max_scrolls: Maximum scroll iterations.

        Returns:
            A tuple of (new_messages, reached_existing) where
            reached_existing indicates whether older messages were found.
        """
        logger.info(
            "cdp_incremental_scrape_start",
            last_ts=last_ts,
            max_scrolls=max_scrolls,
        )

        all_new: list[dict[str, Any]] = []
        no_change_count: int = 0
        prev_marker: str | None = None
        reached_existing: bool = False

        for scroll_i in range(max_scrolls):
            # Extract currently visible messages
            visible: list[dict[str, Any]] = await self._extract_visible_messages()
            marker_parts = []
            for sample in (visible[:3] + visible[-3:]):
                marker_parts.append(
                    f"{sample.get('timestampLabel') or sample.get('datetime') or ''}|{(sample.get('text') or '')[:80]}"
                )
            current_marker = "||".join(marker_parts)

            # Filter new messages (timestamp exists and after last_ts)
            new_msgs: list[dict[str, Any]] = []
            old_count: int = 0
            for m in visible:
                ts = parse_dom_timestamp(m)
                if ts and ts > last_ts:
                    new_msgs.append(m)
                elif ts and ts <= last_ts:
                    old_count += 1

            # Stop if we've reached existing messages
            if old_count > 3:
                reached_existing = True
                logger.info(
                    "cdp_reached_existing_messages",
                    old_count=old_count,
                )
                # Include last batch of new messages
                for m in new_msgs:
                    text_key = (m.get("text") or "")[:100]
                    ts = parse_dom_timestamp(m)
                    key = f"{ts}:{text_key}"
                    if not any(f"{parse_dom_timestamp(e)}:{(e.get('text') or '')[:100]}" == key for e in all_new):
                        all_new.append(m)
                break

            # Collect new messages (deduplicate)
            for m in new_msgs:
                text_key = (m.get("text") or "")[:100]
                ts = parse_dom_timestamp(m)
                key = f"{ts}:{text_key}"
                if not any(f"{parse_dom_timestamp(e)}:{(e.get('text') or '')[:100]}" == key for e in all_new):
                    all_new.append(m)

            # Scroll up
            await self._wheel_scroll(-700, repeats=2, pause=0.2)

            if current_marker == prev_marker:
                no_change_count += 1
                if no_change_count >= 15:
                    logger.info("cdp_no_more_messages_to_load")
                    break
            else:
                no_change_count = 0

            prev_marker = current_marker

            if (scroll_i + 1) % 10 == 0:
                logger.debug(
                    "cdp_incremental_progress",
                    collected=len(all_new),
                    scrolls=scroll_i + 1,
                )

            await asyncio.sleep(0.15)

        return all_new, reached_existing

    # ------------------------------------------------------------------
    # Full scraping with scroll (from update.py full_scrape)
    # ------------------------------------------------------------------

    async def _full_scrape(self, max_scrolls: int = 300) -> list[dict[str, Any]]:
        """Full scrape -- scroll to top then extract all visible messages.

        Used when no master data exists. Scrolls through the entire
        conversation, then extracts all visible messages.

        Args:
            max_scrolls: Maximum scroll iterations.

        Returns:
            List of all raw message dicts from the conversation.
        """
        logger.info("cdp_full_scrape_start", max_scrolls=max_scrolls)
        prev_marker: str | None = None
        no_change: int = 0

        for i in range(max_scrolls):
            await self._wheel_scroll(-700, repeats=2, pause=0.2)

            visible: list[dict[str, Any]] = await self._extract_visible_messages()
            marker_parts = []
            for sample in (visible[:3] + visible[-3:]):
                marker_parts.append(
                    f"{sample.get('timestampLabel') or sample.get('datetime') or ''}|{(sample.get('text') or '')[:80]}"
                )
            current_marker = "||".join(marker_parts)

            if current_marker == prev_marker:
                no_change += 1
                if no_change >= 20:
                    logger.info(
                        "cdp_full_scrape_scroll_complete",
                        rows=len(visible),
                        scrolls=i + 1,
                    )
                    break
            else:
                no_change = 0

            if (i + 1) % 200 == 0:
                logger.debug("cdp_full_scrape_progress", rows=current, scrolls=i + 1)

            prev_marker = current_marker
            await asyncio.sleep(0.1)

        messages: list[dict[str, Any]] = await self._extract_visible_messages()
        return messages

    # ------------------------------------------------------------------
    # Result building
    # ------------------------------------------------------------------

    def _build_result(self, raw_messages: list[dict[str, Any]]) -> ExtractResult:
        """Build an ExtractResult from raw extracted message dicts.

        Normalizes each raw message using MessageNormalizer and computes
        sender/media statistics for the thread data.

        Args:
            raw_messages: List of raw message dicts from DOM extraction.

        Returns:
            A complete ExtractResult with thread data and metadata.
        """
        normalized = [self._normalizer.normalize_scraped_message(m) for m in raw_messages]

        # Compute statistics
        sender_counts: dict[str, int] = {}
        media_counts: dict[str, int] = {
            "images": 0,
            "videos": 0,
            "audios": 0,
            "files": 0,
            "links": 0,
            "stickers": 0,
        }
        for m in raw_messages:
            s = m.get("sender", "unknown")
            sender_counts[s] = sender_counts.get(s, 0) + 1
            if m.get("images"):
                media_counts["images"] += len(m["images"])
            if m.get("videos"):
                media_counts["videos"] += len(m["videos"])
            if m.get("audios"):
                media_counts["audios"] += len(m["audios"])
            if m.get("files"):
                media_counts["files"] += len(m["files"])
            if m.get("links"):
                media_counts["links"] += len(m["links"])
            if m.get("stickers"):
                media_counts["stickers"] += len(m["stickers"])

        now = datetime.now(tz=UTC).isoformat()

        thread_data = ThreadData(
            source="dom_scraping",
            thread_id=self._bomi_id,
            thread_name=_DEFAULT_THREAD_NAME,
            total_messages=len(normalized),
            sender_counts=sender_counts,
            media_counts=media_counts,
            extracted_at=now,
            messages=normalized,
        )

        return ExtractResult(
            data=thread_data,
            source="dom_scraping",
            message_count=len(normalized),
            metadata={
                "raw_message_count": len(raw_messages),
                "extracted_at": now,
            },
        )
