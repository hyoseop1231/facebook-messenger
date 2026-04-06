#!/usr/bin/env python3
"""
Facebook Messenger CDP 클라이언트
Chrome DevTools Protocol을 통해 Messenger 탭에 접근
"""

import asyncio
import json
import os
import platform
import subprocess
import aiohttp
import websockets

from config import CHROME_DEBUG_PORT, CHROME_DEBUG_URL, CHROME_MODE, USER_EMAIL, USER_PASSWORD


class MessengerCDPClient:
    """CDP 기반 Messenger 클라이언트"""

    def __init__(self, debug_port=CHROME_DEBUG_PORT):
        self.debug_port = debug_port
        self.debug_url = f"http://localhost:{debug_port}"
        self.ws = None
        self.ws_url = None
        self._msg_id = 0
        self.tab_id = None
        self.process = None

    def launch_browser(self):
        """Chrome 브라우저 실행 (Headless 또는 Headful)"""
        if platform.system() == "Darwin":
            chrome_path = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        else:
            raise RuntimeError("지원하지 않는 OS입니다. (macOS만 지원)")
            
        # 별도의 프로필 디렉토리 사용 (기존 Chrome과 충돌 방지)
        workspace_dir = os.path.expanduser("~/.openclaw/workspace")
        profile_dir = os.path.join(workspace_dir, "chrome-headless-profile")
        
        args = [
            chrome_path,
            f"--remote-debugging-port={self.debug_port}",
            f"--user-data-dir={profile_dir}",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-dev-shm-usage",
            "--disable-software-rasterizer",
            "--disable-extensions",
            "--window-size=1920,1080",
            "--user-agent=Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        ]
        
        # 헤드리스 모드 옵션 추가
        if CHROME_MODE == "headless":
            args.append("--headless=new")
            print(f"🚀 Chrome 브라우저 실행 중 (Headless Mode)...")
        else:
            print(f"🖥️ Chrome 브라우저 실행 중 (Headful Mode - GUI)...")
            print(f"   ℹ️ 브라우저에서 Messenger에 로그인하세요...")
        
        print(f"   Profile Dir: {profile_dir}")
        # subprocess.Popen으로 백그라운드 실행
        self.process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        
        # 프로세스가 실행되었는지 확인
        import time
        time.sleep(3)
        if self.process.poll() is not None:
            stdout, stderr = self.process.communicate()
            print(f"❌ Chrome 실행 실패:")
            print(f"   stdout: {stdout.decode()[:500]}")
            print(f"   stderr: {stderr.decode()[:500]}")
            raise RuntimeError("Chrome 브라우저가 실행되지 않았습니다. 로그를 확인하세요.")

    async def connect(self, ensure_url=True):
        """Messenger 탭에 연결 (없으면 브라우저 실행 후 재시도)"""
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(f"{self.debug_url}/json") as resp:
                    tabs = await resp.json()
        except Exception:
            # 연결 실패 시 브라우저 실행 시도
            print(f"⚠️ Chrome 디버그 포트({self.debug_port})에 연결할 수 없습니다. 브라우저를 실행합니다...")
            self.launch_browser()
            await asyncio.sleep(5)
            
            # 재시도
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(f"{self.debug_url}/json") as resp:
                        tabs = await resp.json()
            except Exception as e:
                raise RuntimeError(f"브라우저 실행 후에도 연결 실패: {e}. 기존 Chrome이 실행 중인지 확인하세요.")

        target_tab = None

        # 0. 기존 탭 ID가 있으면 우선 검색
        if self.tab_id:
            for tab in tabs:
                if tab["id"] == self.tab_id:
                    target_tab = tab
                    break

        # 1. messenger.com 탭 찾기 (ID로 못 찾았을 경우)
        if not target_tab:
            for tab in tabs:
                url = tab.get("url", "")
                if "messenger.com" in url and tab.get("type") == "page":
                    target_tab = tab
                    break
        
        # 2. 없으면 일반 탭(about:blank 등) 찾기
        if not target_tab:
            print(f"DEBUG: 감지된 탭 목록: {json.dumps(tabs, indent=2)}")
            for tab in tabs:
                if tab.get("type") == "page":
                    target_tab = tab
                    print(f"⚠️ Messenger 탭이 없어 '{tab.get('title')}' 탭을 사용합니다.")
                    break

        # 3. 그래도 없으면 새 탭 생성 시도
        if not target_tab:
            print("⚠️ 탭이 하나도 없습니다. 새 탭을 생성을 시도합니다...")
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.put(f"{self.debug_url}/json/new?https://www.messenger.com") as resp:
                        if resp.status == 200:
                            target_tab = await resp.json()
                            print(f"✨ 새 탭 생성 성공: {target_tab.get('id')}")
            except Exception as e:
                print(f"❌ 새 탭 생성 실패: {e}")

        if not target_tab:
            raise RuntimeError("사용 가능한 Chrome 탭을 찾을 수 없습니다.")

        self.tab_id = target_tab["id"]
        self.ws_url = target_tab["webSocketDebuggerUrl"]
        self.ws = await websockets.connect(self.ws_url, max_size=100 * 1024 * 1024)
        print(f"✅ Connected to: {target_tab.get('title')} ({target_tab.get('url')})")
        
        # Messenger 탭이 아니었으면 이동 (ensure_url=True 일 때만)
        if ensure_url:
            if "messenger.com" not in target_tab.get("url", ""):
                print("🚀 Messenger로 이동 중...")
                await self.navigate("https://www.messenger.com/")
            
            # 로그인 시도
            await self.login()
            
        return self

    async def login(self):
        """Messenger 자동 로그인"""
        print("🔑 로그인 상태 확인...")
        
        # 1. 로그인 페이지인지 확인
        is_login_page = await self.evaluate("""
            !!(document.querySelector('#email') || document.querySelector('input[name="email"]'))
        """)
        
        if not is_login_page:
            # 로그인된 상태인지 확인
            is_messenger = await self.evaluate("""
                window.location.href.includes('messenger.com') && 
                !!(document.querySelector('a[href*="/t/"]') || document.querySelector('[role="navigation"]'))
            """)
            if is_messenger:
                print("✅ 이미 로그인되어 있습니다.")
                return
            
            # 다른 페이지일 수 있음
            url = await self.evaluate("window.location.href")
            # print(f"⚠️ 로그인 페이지가 아님: {url}")
            return

        print(f"🔒 로그인 시도: {USER_EMAIL}")
        
        # 2. 이메일 입력
        await self.evaluate(f"""
            (() => {{
                const el = document.querySelector('#email') || document.querySelector('input[name="email"]');
                if (el) {{
                    el.value = '{USER_EMAIL}';
                    el.dispatchEvent(new Event('input', {{ bubbles: true }}));
                    el.dispatchEvent(new Event('change', {{ bubbles: true }}));
                }}
            }})()
        """)
        await asyncio.sleep(0.5)
        
        # 3. 비밀번호 입력
        await self.evaluate(f"""
            (() => {{
                const el = document.querySelector('#pass') || document.querySelector('input[name="pass"]');
                if (el) {{
                    el.value = '{USER_PASSWORD}';
                    el.dispatchEvent(new Event('input', {{ bubbles: true }}));
                    el.dispatchEvent(new Event('change', {{ bubbles: true }}));
                }}
            }})()
        """)
        await asyncio.sleep(0.5)
        
        # 4. 로그인 버튼 클릭
        await self.evaluate("""
            (() => {
                const btn = document.querySelector('#loginbutton') || document.querySelector('button[name="login"]');
                if (btn) btn.click();
            })()
        """)
        
        print("⏳ 로그인 처리 중... (5초 대기)")
        await asyncio.sleep(5)
        
        # 5. 결과 확인 (2FA / 실패)
        await self.wait_for_load()
        
        url = await self.evaluate("window.location.href")
        
        is_challenge = await self.evaluate("""
            document.body.innerText.includes('two-factor') || 
            document.body.innerText.includes('verification code') ||
            window.location.href.includes('checkpoint')
        """)
        
        if is_challenge:
            print("⚠️ 2FA 인증이 필요합니다! 스크린샷을 저장합니다.")
            await self.take_screenshot("login_challenge.png")
            print("⏳ 2FA/보안 체크 대기 중... 브라우저에서 직접 로그인을 완료해주세요.")
            
            # 사용자가 로그인할 때까지 대기 (최대 5분)
            for i in range(60):
                print(f"   로그인 대기 중... ({i*5}/300초)")
                await asyncio.sleep(5)
                
                is_logged_in = await self.evaluate("""
                    !!(document.querySelector('a[href*="/t/"]') || document.querySelector('[role="navigation"]'))
                """)
                if is_logged_in:
                    print("✅ 수동 로그인 감지됨!")
                    break
            else:
                raise RuntimeError("2FA 인증 시간 초과 (5분). 다시 시도해주세요.")
            
        is_logged_in = await self.evaluate("""
            !!(document.querySelector('a[href*="/t/"]') || document.querySelector('[role="navigation"]'))
        """)
        
        if is_logged_in:
            print("✅ 로그인 성공!")
        else:
            print("❌ 로그인 실패 (또는 아직 로딩 중)")
            await self.take_screenshot("login_failed.png")

    async def wait_for_load(self, timeout=10):
        for _ in range(timeout):
            state = await self.evaluate("document.readyState")
            if state == "complete":
                break
            await asyncio.sleep(1)

    async def take_screenshot(self, filename):
        """스크린샷 촬영"""
        try:
            result = await self._send_cdp("Page.captureScreenshot")
            data = result.get("result", {}).get("data")
            if data:
                import base64
                with open(filename, "wb") as f:
                    f.write(base64.b64decode(data))
                print(f"📸 스크린샷 저장: {filename}")
        except Exception as e:
            print(f"⚠️ 스크린샷 실패: {e}")

    async def quit(self):
        """브라우저 종료"""
        try:
            if self.ws:
                await self._send_cdp("Browser.close")
                await self.ws.close()
            
            if self.process:
                print("브라우저 프로세스 종료...")
                self.process.terminate()
                self.process.wait(timeout=5)
        except Exception as e:
            print(f"브라우저 종료 중 오류 (무시됨): {e}")
        finally:
            self.ws = None
            self.process = None

    async def close(self):
        if self.ws:
            await self.ws.close()
            self.ws = None

    async def reconnect(self):
        """탭 재연결 (네비게이션 후)"""
        await self.close()
        await asyncio.sleep(2)
        # 재연결 시에는 URL 확인/이동을 하지 않음 (이미 이동 중이므로)
        await self.connect(ensure_url=False)

    async def _send_cdp(self, method, params=None):
        self._msg_id += 1
        msg_id = self._msg_id
        msg = {"id": msg_id, "method": method}
        if params:
            msg["params"] = params
        await self.ws.send(json.dumps(msg))
        while True:
            response = json.loads(await self.ws.recv())
            if response.get("id") == msg_id:
                return response

    async def evaluate(self, expression, timeout=30):
        """JavaScript 실행"""
        result = await self._send_cdp("Runtime.evaluate", {
            "expression": expression,
            "returnByValue": True,
            "awaitPromise": True,
            "timeout": timeout * 1000,
        })
        if "error" in result:
            raise RuntimeError(f"CDP error: {result['error']}")
        res = result.get("result", {}).get("result", {})
        if res.get("subtype") == "error":
            raise RuntimeError(f"JS error: {res.get('description', 'Unknown')}")
        return res.get("value")

    async def navigate(self, url):
        """페이지 이동"""
        await self.evaluate(f"window.location.href = '{url}'")
        await asyncio.sleep(3)
        await self.reconnect()
        # 페이지 로드 완료 대기
        for _ in range(10):
            state = await self.evaluate("document.readyState")
            if state == "complete":
                break
            await asyncio.sleep(1)

    async def get_dtsg_token(self):
        """fb_dtsg CSRF 토큰"""
        return await self.evaluate("""
            (() => {
                try { return require('DTSGInitData').token; } catch(e) { return null; }
            })()
        """)

    async def get_user_info(self):
        """현재 사용자 정보"""
        return await self.evaluate("""
            (() => {
                try { return require('CurrentUserInitialData'); } catch(e) { return null; }
            })()
        """)

    async def get_cookies(self):
        """브라우저 쿠키"""
        result = await self._send_cdp("Network.getCookies", {
            "urls": ["https://www.messenger.com", "https://www.facebook.com"]
        })
        return result.get("result", {}).get("cookies", [])
