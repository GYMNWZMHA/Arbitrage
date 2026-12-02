# -*- coding: utf-8 -*-
"""自动套利核心：买 20 次 → 复制 60 次 → 卖 8 次，循环。

对外接口：
  core.STOP        停止事件，set() 后所有动作在下一步中断
  core.LOG         日志回调，默认 print
  core.Runner      主流程类，run_forever() 一直循环直到 STOP

时序：拖拽移动 0.2 s、复制间隔 0.2 s、售卖间隔 0.2 s；
      刷新后 0.85 s 识别第一次，无结果再等 0.15 s 识别第二次。
"""
import ctypes
import os
import sys
import threading
import time

import cv2
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from probe_capture import capture_printwindow  # noqa: E402
from probe_shop import send_mouse, MOUSEEVENTF_MOVE, MOUSEEVENTF_ABSOLUTE, \
    MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP  # noqa: E402
from probe_cleanup import force_foreground  # noqa: E402
import 识别  # noqa: E402
import 数字工具  # noqa: E402

user32 = ctypes.windll.user32

# ---------- 参数 ----------
SHOP_TOGGLE = (400, 440)
REFRESH = (1446, 850)
PRICE_Y = 560
CARD_X = [(875 + 1195) // 2, (1275 + 1595) // 2, (1680 + 2000) // 2]

BUY_TARGET = 20
COPY_TIMES = 65          # 需求 60 个，多拖 5 次兜底游戏侧偶发不生效
COPY_FROM = (2950, 300)
COPY_TO = (2200, 1100)
SELL_FROM_X = [700, 900, 1100, 1300, 1500, 1700, 1900, 2100, 2300]
SELL_Y = 1600
SELL_TO = (250, 1600)

T_AFTER_CLICK = 0.70
T_SECOND = 0.15
DRAG_DUR = 0.10
COPY_GAP = 0.13
SELL_DRAG_DUR = 0.10
SELL_GAP = 0.18
BUY_GAP = 0.15
PANEL_OPEN_WAIT = 1.00
BANNER_BOX = (1070, 90, 2222, 190)   # 商店横幅，展开后才会出现
BANNER_SCORE_MIN = 0.90
SHOP_CLICK_HOLD = 0.04               # 开商店的点击按住时长，是普通点击的两倍    # 面板张开要等动画
PANEL_CLOSE_WAIT = 0.20   # 面板开始收起就能操作，不用等它完全关闭

COUNT_BOX = (2930, 285, 3075, 370)
GOLD_BOX = (2585, 1600, 2730, 1695)
PANEL = (638, 122, 2674, 972)      # 黑市面板矩形，识别只抓这一块

VK_F8 = 0x77

STOP = threading.Event()
LOG = print
_log_fh = None


def set_log_file(path):
    """把日志同时写进文件。"""
    global _log_fh
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        _log_fh = open(path, "a", encoding="utf-8", buffering=1)
    except Exception:
        _log_fh = None


def log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    try:
        LOG(line)
    except Exception:
        pass
    if _log_fh is not None:
        try:
            _log_fh.write(line + "\n")
        except Exception:
            pass


def grab_screen_region(x, y, w, h):
    """直接从屏幕取一块（要求游戏在前台且这块没被遮挡），比 PrintWindow 快一个数量级。"""
    import ctypes.wintypes as wt
    gdi32 = ctypes.windll.gdi32
    class BH(ctypes.Structure):
        _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
                    ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                    ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG),
                    ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]
    hdc = user32.GetDC(0)
    mdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    gdi32.SelectObject(mdc, bmp)
    gdi32.BitBlt(mdc, 0, 0, w, h, hdc, x, y, 0x00CC0020)
    bi = BH(); bi.biSize = ctypes.sizeof(BH); bi.biWidth = w; bi.biHeight = -h
    bi.biPlanes = 1; bi.biBitCount = 32
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bi), 0)
    arr = np.frombuffer(buf.raw, dtype=np.uint8).reshape(h, w, 4)[:, :, :3].copy()
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mdc)
    user32.ReleaseDC(0, hdc)
    return arr


def stopped():
    return STOP.is_set() or (user32.GetAsyncKeyState(VK_F8) & 0x8000 != 0)


def move_to(x, y):
    send_mouse(MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE, x, y)


def click(x, y, hold=0.02):
    if stopped():
        return False
    move_to(x, y)
    time.sleep(0.03)
    send_mouse(MOUSEEVENTF_LEFTDOWN)
    time.sleep(hold)
    send_mouse(MOUSEEVENTF_LEFTUP)
    return True


TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
PRESS_PAUSE = 0.01       # 按下后在原地停一会儿再开始移动


def drag(x0, y0, x1, y1, dur=DRAG_DUR, steps=8, hold=0.05, press_pause=PRESS_PAUSE):
    """分步拖拽：移到位 → 按下 → 按住 → 原地停 press_pause → 分步移动 → 松开。

    中途收到停止信号会先松开鼠标再返回 False。
    """
    if stopped():
        return False
    move_to(x0, y0)
    time.sleep(0.03)
    send_mouse(MOUSEEVENTF_LEFTDOWN)
    time.sleep(hold)
    time.sleep(press_pause)      # 原地停顿，等游戏确认「抓起来」再移动
    for i in range(1, steps + 1):
        if stopped():
            send_mouse(MOUSEEVENTF_LEFTUP)
            return False
        k = i / steps
        move_to(int(x0 + (x1 - x0) * k), int(y0 + (y1 - y0) * k))
        time.sleep(dur / steps)
    send_mouse(MOUSEEVENTF_LEFTUP)
    return True


def find_game_window():
    """按窗口类 + 标题定位游戏窗口。"""
    import ctypes.wintypes as wt
    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(hwnd, lp):
        if not user32.IsWindowVisible(hwnd):
            return True
        cls = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, cls, 256)
        if cls.value != "UnityWndClass":
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        if "星穹铁道" in buf.value:
            r = wt.RECT()
            user32.GetWindowRect(hwnd, ctypes.byref(r))
            found.append((hwnd, buf.value, r))
        return True

    user32.EnumWindows(cb, 0)
    return found[0] if found else None


class Runner:
    def __init__(self, log_dir=None):
        got = find_game_window()
        if got is None:
            raise RuntimeError("找不到游戏窗口（Unity 类 + 标题含「星穹铁道」）")
        self.hwnd, self.title, self.r = got
        self.w = self.r.right - self.r.left
        self.h = self.r.bottom - self.r.top
        self.tpls = 识别.load_templates()
        self.tpls_num = 数字工具.load_templates()
        self.tpls_gold = 数字工具.load_gold_templates()
        self.out = log_dir or os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "资源", "运行日志")
        os.makedirs(self.out, exist_ok=True)
        set_log_file(os.path.join(self.out, time.strftime("运行-%Y%m%d-%H%M%S.log")))
        self.n_buy = 0
        self.n_copy = 0
        self.n_sell = 0
        self.round = 0
        self.refreshes = 0        # 累计刷新次数
        self.hits = 0             # 累计命中次数
        self.second = 0           # 累计二次识别次数
        self.cap_ms = []          # 抓帧耗时样本
        self.count_box = COUNT_BOX
        self.copy_from = COPY_FROM      # 复制拖拽的起点，校准后改成图标中心
        self.icon_found = False
        self.tpl_icon = 识别.load_icon_template()
        banner_path = os.path.join(识别.TPL_DIR, '横幅_商店.png')
        _b = np.array(Image.open(banner_path).convert('RGB'))
        self.tpl_banner = cv2.cvtColor(_b, cv2.COLOR_RGB2GRAY).astype(np.float32)
        self.last_frame = None        # 等待期间顺手抓的帧
        self.last_frame_t = 0.0
        self.fresh_calibrated = False   # 售卖阶段是否已顺带校准过
        self.last_panel_close_t = 0.0
        self.sell_stock = None
        self.count_probe = None
        self.count_csv = ''
        self.stock_model = None   # 纯算术推出来的库存
        self.gold_csv = os.path.join(self.out, "金币曲线.csv")
        self.count_csv = os.path.join(self.out, "库存曲线.csv")
        self.probe = None
        self.gold_start = None
        self.base_stock = None        # 程序启动时读到的库存，作为购买目标的基准

    # ---------- 启动校准 ----------
    def calibrate(self):
        """截整帧找完美投影仪图标，据此确定数量框；同时记下初始金币。

        库存为 0 时这个道具会从道具栏消失，此时 icon_found=False，
        数量读不出来，后续流程要先补货再复制。
        """
        arr = None
        x = y = None
        s = 0.0
        rounds = []
        for attempt in range(3):
            arr = self.grab()
            peaks = 识别.icon_peaks(arr, self.tpl_icon)
            rounds.append(peaks)
            if peaks and peaks[0][2] >= 0.80:
                x, y, s = peaks[0]
                break
            time.sleep(0.15)
        if x is None and len(rounds) == 3:
            # 兜底：三次都只有唯一一个 0.4~0.8 的候选、其余都低于 0.4，就认定它
            def single_mid(ps):
                mid = [p for p in ps if 0.40 <= p[2] < 0.80]
                rest = [p for p in ps if p[2] >= 0.80]
                return len(mid) == 1 and not rest and all(p[2] < 0.40 for p in ps if p not in mid)
            if all(single_mid(ps) for ps in rounds):
                mid = [p for p in rounds[-1] if 0.40 <= p[2] < 0.80][0]
                x, y, s = mid
                log(f"三次都没有 ≥0.80 的匹配，采用唯一候选 ({x},{y}) 分数 {s:.3f}")
        if x is None:
            self.icon_found = False
            log(f"！未找到完美投影仪图标（最高分 {s:.3f}），判定库存为 0")
        else:
            self.icon_found = True
            self.count_box = 识别.count_box_from_icon(x, y)
            self.copy_from = (x + 50, y + 50)
            log(f"完美投影仪图标左上角 ({x},{y})，分数 {s:.3f}，"
                f"数量框 {self.count_box}，拖拽起点 {self.copy_from}")
        self.gold_start = self.read_gold(arr)
        log(f"初始金币 = {self.gold_start}")
        return self.gold_start

    # ---------- 金币采样子进程 ----------
    def start_count_probe(self):
        import subprocess
        exe = sys.executable
        if getattr(sys, "frozen", False):
            cmd = [exe, "--count-probe", self.count_csv]
        else:
            cmd = [exe, os.path.abspath(__file__), "--count-probe", self.count_csv]
        try:
            flags = 0x08000000 if os.name == "nt" else 0
            self.count_probe = subprocess.Popen(cmd, creationflags=flags)
            log(f"库存采样子进程已启动 pid={self.count_probe.pid}，每 2 秒取一次")
        except Exception as e:
            log(f"库存采样子进程启动失败：{e}")

    def probe_count(self):
        """读子进程写的最新数量，不截屏、不阻塞。"""
        try:
            with open(self.count_csv, "r", encoding="utf-8") as f:
                lines = [l.strip() for l in f if l.strip()]
            if len(lines) >= 2:
                return int(lines[-1].split(",")[1])
        except Exception:
            pass
        return None

    def start_gold_probe(self):
        import subprocess
        exe = sys.executable
        if getattr(sys, "frozen", False):
            cmd = [exe, "--gold-probe", self.gold_csv]
        else:
            cmd = [exe, os.path.abspath(__file__), "--gold-probe", self.gold_csv]
        try:
            flags = 0x08000000 if os.name == "nt" else 0
            self.probe = subprocess.Popen(cmd, creationflags=flags)
            log(f"金币采样子进程已启动 pid={self.probe.pid}，每 60 秒取一次")
        except Exception as e:
            log(f"金币采样子进程启动失败：{e}")

    def stop_count_probe(self):
        p = getattr(self, 'count_probe', None)
        if p is not None:
            try:
                p.terminate()
            except Exception:
                pass
            self.count_probe = None

    def stop_gold_probe(self):
        if self.probe is not None and self.probe.poll() is None:
            try:
                self.probe.terminate()
                log("金币采样子进程已停止")
            except Exception:
                pass

    # ---------- 基础 ----------
    def grab(self):
        _, arr = capture_printwindow(self.hwnd, self.w, self.h)
        return arr

    def grab_panel(self):
        """识别用的面板截图。游戏在前台时走桌面 BitBlt（约 10 ms），否则退回 PrintWindow。"""
        x0, y0, x1, y1 = PANEL
        t0 = time.perf_counter()
        if self.front():
            arr = grab_screen_region(x0, y0, x1 - x0, y1 - y0)
        else:
            arr = self.grab()[y0:y1, x0:x1].copy()
        self.cap_ms.append((time.perf_counter() - t0) * 1000)
        return arr

    def cap_avg(self, n=50):
        s = self.cap_ms[-n:]
        return sum(s) / len(s) if s else 0.0

    def front(self):
        return user32.GetForegroundWindow() == self.hwnd

    def ensure_front(self):
        if not self.front():
            force_foreground(self.hwnd)
            time.sleep(0.35)
        return self.front()

    def sleep_wait(self, seconds, cache=True):
        """等待的同时抓一帧，供后续读数复用，利用原本空转的时间。"""
        if seconds >= 0.4:
            time.sleep(seconds / 2)
            try:
                if cache:
                    self.last_frame = self.grab()
                    self.last_frame_t = time.time()
            except Exception:
                pass
            time.sleep(seconds / 2)
        else:
            time.sleep(seconds)

    def fresh_frame(self, max_age=1.2):
        if self.last_frame is not None and time.time() - self.last_frame_t <= max_age:
            return self.last_frame
        return None

    def ocr_count(self, patch):
        """用 Tesseract 识别数量框。只在模板匹配失败时调用。"""
        try:
            import pytesseract
            from PIL import Image
            pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
            im = Image.fromarray(patch).resize(
                (patch.shape[1] * 6, patch.shape[0] * 6), Image.LANCZOS)
            txt = pytesseract.image_to_string(
                im, config="--psm 7 -c tessedit_char_whitelist=0123456789").strip()
            if txt.isdigit():
                log(f"  模板匹配失败，OCR 读出 {txt}")
                return int(txt)
            log(f"  OCR 也没读出数字（返回 [{txt}]）")
        except Exception as e:
            log(f"  OCR 异常：{e}")
        return None

    def panel_expanded(self, arr=None):
        """商店是否完全展开：横幅模板匹配分。"""
        if arr is None:
            arr = self.fresh_frame()
        if arr is None:
            arr = self.grab()
        x0, y0, x1, y1 = BANNER_BOX
        g = cv2.cvtColor(arr[y0:y1, x0:x1], cv2.COLOR_RGB2GRAY).astype(np.float32)
        res = cv2.matchTemplate(g, self.tpl_banner, cv2.TM_CCOEFF_NORMED)
        return float(res.max())

    def open_panel(self, note=''):
        """点开商店并校验横幅；连续三次失败就停程序。"""
        for attempt in range(1, 4):
            click(*SHOP_TOGGLE, hold=SHOP_CLICK_HOLD)
            self.sleep_wait(PANEL_OPEN_WAIT, cache=False)
            s = self.panel_expanded(self.grab())   # 必须用新帧，缓存帧可能是半开状态
            if s >= BANNER_SCORE_MIN:
                self.last_frame = None
                log(f"商店已展开（横幅分数 {s:.3f}）{note}")
                return True
            log(f"  商店未展开（第 {attempt} 次，横幅分数 {s:.3f}），再点一次")
        log("连续 3 次无法展开商店，停止程序")
        STOP.set()
        return False

    def panel_open(self):
        """名称带里白色像素够多就认为黑市面板已展开。"""
        arr = self.grab_panel()
        bx0, by0 = 860 - PANEL[0], 630 - PANEL[1]
        bx1, by1 = 2010 - PANEL[0], 706 - PANEL[1]
        return int((arr[by0:by1, bx0:bx1].min(axis=2) > 190).sum()) > 500

    def read_count(self, arr=None, retry=3):
        """读完美投影仪数量。图标没定位到说明库存为 0，直接返回 0。"""
        if not self.icon_found:
            return 0
        x0, y0, x1, y1 = self.count_box
        base = arr if arr is not None else self.fresh_frame()
        for _ in range(retry):
            a = base if base is not None else self.grab()
            v, det = 数字工具.read_number(a[y0:y1, x0:x1], self.tpls_num)
            if v is not None:
                weak = [d for d in det if d[1] < 0.80]
                if not weak:
                    return v
                # 有低位数字，交给 OCR 复核
                patch = a[y0:y1, x0:x1]
                ocr = self.ocr_count(patch)
                avg = sum(d[1] for d in det) / len(det)
                if ocr is None:
                    return v
                if ocr == v:
                    log(f"  模板 {v} 与 OCR {ocr} 一致（模板均分 {avg:.3f}）")
                    return v
                log(f"  ！读数不一致：模板 {v}（均分 {avg:.3f}） vs OCR {ocr}，采用 "
                    f"{v if avg >= 0.90 else ocr}")
                return v if avg >= 0.90 else ocr
            base = None
            arr = None
            time.sleep(0.15)
        # 模板匹配完全读不出来时，用 OCR 再试一次
        return self.ocr_count(a[y0:y1, x0:x1])

    def read_gold(self, arr=None):
        if arr is None:
            arr = self.fresh_frame() or self.grab()
        x0, y0, x1, y1 = GOLD_BOX
        patch = arr[y0:y1, x0:x1]
        # 金币有两套渲染：备战界面是浅底深字，其它界面是深底浅字。模板只覆盖前者。
        if float(patch.mean()) < 110:
            return None
        v, _ = 数字工具.read_gold(patch, self.tpls_gold)
        return v

    # ---------- 阶段 1：购买 ----------
    def plan_groups(self):
        """固定买 21 组（63 个），比每轮消耗的 61 个多 2 个，净增长不为负。"""
        groups = BUY_TARGET + 1
        self.log_buy_plan = f"买 {groups} 组（+{groups * 3} 个）"
        return groups

    def phase_buy(self, already_open=False, groups=None):
        if groups is None:
            groups = self.plan_groups()
        if already_open:
            log(f"面板已开，{self.log_buy_plan}，开始购买")
        else:
            log(f"开面板，{self.log_buy_plan}，开始购买")
            if not self.open_panel():
                return 0
        bought = 0
        refreshes = 0
        while bought < groups:
            if stopped():
                log(f"收到停止，已购 {bought}")
                break
            if not self.ensure_front():
                log("游戏不在前台，中止购买")
                break
            arr = self.grab_panel()
            c, s, scores = 识别.find_target(arr, self.tpls, origin=(PANEL[0], PANEL[1]))
            tops = [d[识别.TARGET] for d in scores]

            def suspicious(d):
                """目标分落在模糊带，且不是明确的员工投影仪。"""
                return 0.66 <= d[识别.TARGET] < 识别.SCORE_MIN and d[识别.DECOY] < 0.90

            hit_cnt = sum(1 for v in tops if v >= 识别.SCORE_MIN)
            suspect = c is None and any(suspicious(d) for d in scores)
            multi = hit_cnt >= 2                            # 多张都像目标
            if suspect or multi:
                time.sleep(T_SECOND)
                arr2 = self.grab_panel()
                c2, s2, scores2 = 识别.find_target(arr2, self.tpls, origin=(PANEL[0], PANEL[1]))
                tops2 = [d[识别.TARGET] for d in scores2]
                hit2 = sum(1 for v in tops2 if v >= 识别.SCORE_MIN)
                still_multi = hit2 >= 2
                still_suspect = c2 is None and any(suspicious(d) for d in scores2)
                log(f"  二次识别（{'多目标' if multi else '可疑分'}）："
                    f"目标 {['%.4f' % v for v in tops]} / 员工 {['%.4f' % d[识别.DECOY] for d in scores]}"
                    f" -> 目标 {['%.4f' % v for v in tops2]} / 员工 {['%.4f' % d[识别.DECOY] for d in scores2]}")
                self.second += 1
                if still_multi or still_suspect:
                    log(f"  二次仍不确定（多目标={still_multi} 可疑={still_suspect}），"
                        f"本次不买，直接刷新")
                    c = None
                else:
                    c, s, scores = c2, s2, scores2
            self.refreshes += 1
            refreshes += 1
            if c is not None:
                self.hits += 1
                click(CARD_X[c], PRICE_Y)
                bought += 1
                self.n_buy += 1
                log(f"  购买 卡{c + 1} 分数 {s:.4f}（第 {bought}/{groups} 次，第 {refreshes} 次刷新）")
                time.sleep(BUY_GAP)
                if bought == groups:
                    break
            click(*REFRESH)
            self.sleep_wait(T_AFTER_CLICK, cache=False)
            if refreshes % 20 == 0:
                log(f"  刷新 {refreshes} 次，已购 {bought}/{groups}，"
                    f"当前命中率 {self.hits}/{self.refreshes}")
        click(*SHOP_TOGGLE)
        time.sleep(PANEL_CLOSE_WAIT)
        self.last_panel_close_t = time.time()
        rate = self.hits / self.refreshes * 100 if self.refreshes else 0
        log(f"关面板，本轮购买 {bought} 次，刷新 {refreshes} 次，"
            f"命中率 {rate:.1f}%，二次识别 {self.second} 次，平均抓帧 {self.cap_avg():.1f} ms")
        return bought

    # ---------- 阶段 2：复制 ----------
    def copy_once(self):
        """发一次复制拖拽。返回是否发出去（不代表游戏接受了）。"""
        if stopped() or not self.ensure_front():
            return False
        return drag(*self.copy_from, *COPY_TO)

    def phase_copy(self, times=COPY_TIMES):
        # 坐标只在启动时定位一次，之后一直沿用，避免二次识别认错道具
        if not self.icon_found:
            log("没有完美投影仪，跳过复制")
            return 0
        # 售卖结束时已经读过一次，这里直接复用，不重复抓帧
        have = self.sell_stock if self.sell_stock is not None else self.read_count()
        self.sell_stock = None
        self.stock_model = None   # 纯算术推出来的库存
        log(f"复制前库存 = {have}")
        if have is not None and have < times:
            # 库存不够时收窄拖拽次数，避免拖空后抓到格子里别的道具
            log(f"库存只有 {have} 个，本次只拖 {have} 次（原定 {times} 次）")
            times = max(0, have)
        if times <= 0:
            return 0
        log(f"开始复制 {times} 次")
        done = 0
        for i in range(1, times + 1):
            if stopped():
                log(f"收到停止，已复制 {done}")
                break
            if not self.ensure_front():
                log("游戏不在前台，中止复制")
                break
            if not drag(*self.copy_from, *COPY_TO):
                break
            done += 1
            self.n_copy += 1
            time.sleep(COPY_GAP)
            if i % 20 == 0:
                log(f"  复制 {i}/{times}")
        log(f"本轮复制 {done} 次")
        return done

    # ---------- 阶段 3：售卖 ----------
    def phase_sell(self, sweeps=1):
        """从左到右扫一遍。间隔 0.15 秒，让前一个位置的动画走完再拖下一个。"""
        # 购买刚结束，面板还在收起，此时拖拽会被游戏忽略，先等它收干净
        gap = time.time() - self.last_panel_close_t
        if gap < 0.60:
            time.sleep(0.60 - gap)
        log(f"开始售卖 {len(SELL_FROM_X)} 个位置（扫 {sweeps} 遍）")
        done = 0
        for s in range(sweeps):
            if stopped():
                break
            for x in SELL_FROM_X:
                if stopped():
                    log(f"收到停止，已拖 {done}")
                    break
                if not self.ensure_front():
                    log("游戏不在前台，中止售卖")
                    break
                if not drag(x, SELL_Y, *SELL_TO, dur=SELL_DRAG_DUR):
                    break
                done += 1
                self.n_sell += 1
                if done == 1:
                    # 第一次卖出后游戏有短暂输入锁定，多等一会儿再拖第二个
                    time.sleep(0.20)
                    # 一边拖动售卖，一边读右上角库存，并行不阻塞
                    real = self.probe_count()
                    self.sell_stock = real
                    calc = self.stock_model
                    if real is not None and calc is not None:
                        log(f"  核对：计算值 {calc}，实读 {real}，差 {real - calc}")
                    time.sleep(max(0.0, SELL_GAP - 0.12))
                else:
                    time.sleep(SELL_GAP)
        # 拖完以后再读库存，只试一次，读不到就算了，不打断售卖节奏
        self.sell_stock = self.probe_count()   # 取子进程最新值，不再截屏
        log(f"本轮售卖 {done} 次拖拽，库存 {self.sell_stock}")
        return done

    # ---------- 主循环 ----------
    def run_forever(self):
        log("开始运行：先校准道具栏，第一轮独立购买，之后循环 复制→购买→售卖")
        if not self.ensure_front():
            log("警告：游戏未取得前台，可能点不到游戏")
        try:
            if self.panel_expanded() >= BANNER_SCORE_MIN:
                log("启动时商店处于展开状态，先关闭再定位道具栏")
                click(*SHOP_TOGGLE, hold=SHOP_CLICK_HOLD)
                time.sleep(PANEL_CLOSE_WAIT + 0.4)
                self.last_frame = None
            self.calibrate()
        except Exception as e:
            log(f"校准失败：{e}")
        self.start_gold_probe()
        self.start_count_probe()
        t_all = time.time()
        g_first = None

        # 第一轮：库存够就直接进循环，不够才先独立购买
        self.round += 1
        g_first = self.read_gold()
        c0 = self.read_count()
        self.stock_model = c0
        log(f"启动库存 = {c0}，金币 = {g_first}")
        if c0 is not None and c0 > 61:
            log(f"库存 {c0} 个已超过 61，跳过首轮购买，直接进入 复制→购买→售卖 循环")
        else:
            log(f"===== 第 {self.round} 轮：独立购买 =====")
            self.phase_buy()
            if stopped():
                self.stop_gold_probe()
                self.stop_count_probe()
                return
        if stopped():
            self.stop_gold_probe()
            self.stop_count_probe()
            return

        while not stopped():
            self.round += 1
            t_round = time.time()
            g0 = None
            log(f"===== 第 {self.round} 轮 =====")
            # 轮前的库存和金币只用于日志，抓帧会阻塞流程，跳过

            n_copy = self.phase_copy()
            if self.stock_model is not None and n_copy:
                self.stock_model -= n_copy
            if stopped():
                break
            # 复制后不读库存：只用于日志，读一次要 0.1~0.6 秒

            n_buy = self.phase_buy()
            if self.stock_model is not None and n_buy:
                self.stock_model += n_buy * 3
            if stopped():
                break
            # 购买后面板刚关，道具栏可能还被遮着，这里不读库存

            self.phase_sell()
            if stopped():
                break
            c3 = None
            g3 = None   # 金币由独立进程采样

            used = time.time() - t_round
            net = None
            total = None if (g_first is None or g3 is None) else g3 - g_first
            per_min = None if (net is None or used <= 0) else net / (used / 60)
            log(f"第 {self.round} 轮结束：耗时 {used:.1f} 秒")
            log(f"  累计 买 {self.n_buy} / 复制 {self.n_copy} / 卖 {self.n_sell}，"
                f"刷新 {self.refreshes} 次命中 {self.hits} 次")
        el = (time.time() - t_all) / 60
        self.stop_gold_probe()
        self.stop_count_probe()
        log(f"已停止。总耗时 {el:.1f} 分钟，累计 买 {self.n_buy} / 复制 {self.n_copy} / 卖 {self.n_sell}")
        if self.refreshes:
            log(f"整体命中率 {self.hits}/{self.refreshes} = {self.hits / self.refreshes * 100:.1f}%，"
                f"平均抓帧 {self.cap_avg(200):.1f} ms")


def count_probe_main(csv_path, interval=2.0):
    """独立进程：每 2 秒截一帧读完美投影仪数量，追加到 csv。"""
    got = find_game_window()
    if got is None:
        return 1
    hwnd, title, r = got
    w, h = r.right - r.left, r.bottom - r.top
    tpl_icon = 识别.load_icon_template()
    tpls_num = 数字工具.load_templates()
    os.makedirs(os.path.dirname(csv_path) or ".", exist_ok=True)
    box = None
    with open(csv_path, "w", encoding="utf-8") as f:
        f.write("unix,count\n")
        f.flush()
        deadline = time.time() + 24 * 3600 * 30
        while time.time() < deadline:
            try:
                _, arr = capture_printwindow(hwnd, w, h)
                x, y, sc = 识别.find_item_icon(arr, tpl_icon)
                if x is not None:
                    box = 识别.count_box_from_icon(x, y)
                if box is not None:
                    x0, y0, x1, y1 = box
                    v, _ = 数字工具.read_number(arr[y0:y1, x0:x1], tpls_num)
                    if v is None:
                        try:
                            import pytesseract
                            from PIL import Image
                            pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
                            im = Image.fromarray(arr[y0:y1, x0:x1]).resize(
                                ((x1 - x0) * 6, (y1 - y0) * 6), Image.LANCZOS)
                            txt = pytesseract.image_to_string(
                                im, config="--psm 7 -c tessedit_char_whitelist=0123456789").strip()
                            v = int(txt) if txt.isdigit() else None
                        except Exception:
                            v = None
                    if v is not None:
                        f.write(f"{int(time.time())},{v}\n")
                        f.flush()
            except Exception:
                pass
            time.sleep(interval)
    return 0


def gold_probe_main(csv_path):
    """独立进程：每 60 秒截一帧、读金币，追加到 csv。与主流程互不影响。"""
    got = find_game_window()
    if got is None:
        return 1
    hwnd, title, r = got
    w, h = r.right - r.left, r.bottom - r.top
    tpls = 数字工具.load_gold_templates()
    os.makedirs(os.path.dirname(csv_path) or ".", exist_ok=True)
    with open(csv_path, "w", encoding="utf-8") as f:
        f.write("unix,gold\n")
        f.flush()
        t_next = time.time()
        deadline = t_next + 24 * 3600 * 30
        while time.time() < deadline:
            try:
                _, arr = capture_printwindow(hwnd, w, h)
                patch = arr[GOLD_BOX[1]:GOLD_BOX[3], GOLD_BOX[0]:GOLD_BOX[2]]
                v = None
                if float(patch.mean()) >= 110:
                    v, _ = 数字工具.read_gold(patch, tpls)
                f.write(f"{int(time.time())},{'' if v is None else v}\n")
                f.flush()
            except Exception:
                pass
            t_next += 60
            time.sleep(max(1.0, t_next - time.time()))
    return 0


def main():
    if "--count-probe" in sys.argv:
        i = sys.argv.index("--count-probe")
        return count_probe_main(sys.argv[i + 1])
    if "--gold-probe" in sys.argv:
        i = sys.argv.index("--gold-probe")
        path = sys.argv[i + 1] if len(sys.argv) > i + 1 else "金币曲线.csv"
        return gold_probe_main(path)

    rounds = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 0
    runner = Runner()
    prev_fg = user32.GetForegroundWindow()
    if not runner.ensure_front():
        log("无法取得前台，退出")
        return 2

    if len(sys.argv) > 1 and sys.argv[1] == "sell":
        runner.calibrate()
        runner.phase_sell()
        if prev_fg and prev_fg != runner.hwnd:
            force_foreground(prev_fg)
        return 0

    if len(sys.argv) > 1 and sys.argv[1] == "refreshtest":
        # 验证「买完停 0.01 秒就刷新」与「点击只按 0.01 秒」能否稳定触发刷新
        need_ok = int(sys.argv[2]) if len(sys.argv) > 2 else 20
        hold = float(sys.argv[3]) if len(sys.argv) > 3 else 0.01
        runner.calibrate()
        click(*SHOP_TOGGLE)
        time.sleep(PANEL_OPEN_WAIT)
        chk = runner.grab_panel()
        bx0, by0, bx1, by1 = 860 - PANEL[0], 630 - PANEL[1], 2010 - PANEL[0], 706 - PANEL[1]
        log(f"面板名称带白色像素 {int((chk[by0:by1, bx0:bx1].min(axis=2) > 190).sum())}"
            f"（大于 500 说明面板已开）")
        log(f"刷新试验：目标成功 {need_ok} 次，买后间隔 {BUY_GAP} 秒，点击按住 {hold} 秒")
        ok = attempts = 0
        t0 = time.time()
        while ok < need_ok and attempts < need_ok * 2 and not stopped():
            if not runner.ensure_front():
                log("失去前台，中止")
                break
            arr = runner.grab_panel()
            c, s, scores = 识别.find_target(arr, runner.tpls, origin=(PANEL[0], PANEL[1]))
            if c is not None:
                click(CARD_X[c], PRICE_Y)
                log(f"  买到 卡{c + 1} 分数 {s:.4f}，停 {BUY_GAP} 秒后刷新")
                time.sleep(BUY_GAP)
            pre = runner.grab_panel()
            bx0, by0, bx1, by1 = 860 - PANEL[0], 630 - PANEL[1], 2010 - PANEL[0], 706 - PANEL[1]
            pre_m = (pre[by0:by1, bx0:bx1].min(axis=2) > 190)
            click(*REFRESH)
            self.sleep_wait(T_AFTER_CLICK, cache=False)
            post = runner.grab_panel()
            post_m = (post[by0:by1, bx0:bx1].min(axis=2) > 190)
            changed = int(np.logical_xor(pre_m, post_m).sum())
            attempts += 1
            if changed > 1500:
                ok += 1
            log(f"  第 {attempts} 次刷新：名称带变化 {changed}"
                f"{' 成功' if changed > 1500 else ' **没刷新**'}（累计成功 {ok}/{need_ok}）")
        log(f"试验结束：尝试 {attempts} 次，成功 {ok} 次，耗时 {time.time() - t0:.1f} 秒")
        click(*SHOP_TOGGLE)
        time.sleep(PANEL_OPEN_WAIT)
        if prev_fg and prev_fg != runner.hwnd:
            force_foreground(prev_fg)
        return 0

    if len(sys.argv) > 1 and sys.argv[1] == "buy":
        # 只跑购买阶段，用来对比不同刷新等待下的命中率与耗时
        runner.calibrate()
        t0 = time.time()
        n = runner.phase_buy()
        used = time.time() - t0
        log(f"[对照] 购买 {n} 次，刷新 {runner.refreshes} 次，"
            f"命中率 {runner.hits / max(1, runner.refreshes) * 100:.1f}%，"
            f"耗时 {used:.1f} 秒")
        if prev_fg and prev_fg != runner.hwnd:
            force_foreground(prev_fg)
        return 0

    if len(sys.argv) > 1 and sys.argv[1] == "copy":
        # 纯复制对照：只跑复制阶段，用数量差值判断有没有丢
        runner.calibrate()
        c0 = runner.read_count()
        t0 = time.time()
        log(f"复制前 数量 = {c0}")
        n = runner.phase_copy()
        time.sleep(1.0)
        c1 = runner.read_count()
        used = time.time() - t0
        log(f"[对照] 复制 {n} 次，数量 {c0} -> {c1}，实际消耗 "
            f"{None if (c0 is None or c1 is None) else c0 - c1} 个，耗时 {used:.1f} 秒")
        if prev_fg and prev_fg != runner.hwnd:
            force_foreground(prev_fg)
        return 0

    if len(sys.argv) > 1 and sys.argv[1] == "buytest":
        # 刷新等待试验：到 20 次刷新或 5 次购买任一满足即停，逐次记录耗时与分数
        wait = float(sys.argv[2]) if len(sys.argv) > 2 else 0.70
        runner.calibrate()
        click(*SHOP_TOGGLE)
        time.sleep(PANEL_OPEN_WAIT)
        log(f"试验开始：刷新等待 {wait} 秒，上限 20 次刷新或 5 次购买")
        refreshes = hits = second = 0
        t0 = time.time()
        times = []
        while refreshes < 20 and hits < 5 and not stopped():
            if not runner.ensure_front():
                log("失去前台，中止")
                break
            t_r = time.perf_counter()
            arr = runner.grab_panel()
            c, s, scores = 识别.find_target(arr, runner.tpls, origin=(PANEL[0], PANEL[1]))
            if c is None:
                time.sleep(T_SECOND)
                arr = runner.grab_panel()
                c, s, scores = 识别.find_target(arr, runner.tpls, origin=(PANEL[0], PANEL[1]))
                second += 1
            top = [max(d[识别.TARGET], d[识别.DECOY]) for d in scores]
            if c is not None:
                click(CARD_X[c], PRICE_Y)
                hits += 1
                time.sleep(BUY_GAP)
            click(*REFRESH)
            refreshes += 1
            time.sleep(wait)
            dt = time.perf_counter() - t_r
            times.append(dt)
            log(f"  刷新 {refreshes:2d}：{dt * 1000:4.0f} ms  分数 "
                f"{['%.2f' % v for v in top]}  {'命中 卡%d' % (c + 1) if c is not None else '无'}")
        used = time.time() - t0
        click(*SHOP_TOGGLE)
        time.sleep(PANEL_OPEN_WAIT)
        log(f"试验结束：{refreshes} 次刷新，{hits} 次购买，总耗时 {used:.1f} 秒，"
            f"单次刷新 {used / max(1, refreshes) * 1000:.0f} ms，二次识别 {second} 次")
        if prev_fg and prev_fg != runner.hwnd:
            force_foreground(prev_fg)
        return 0

    if len(sys.argv) > 1 and sys.argv[1] == "copysell":
        # 复制 65 次 → 等 5 秒 → 售卖一遍
        runner.calibrate()
        c0 = runner.read_count()
        log(f"起始 数量 = {c0}")
        t0 = time.time()
        runner.phase_copy()
        c1 = runner.read_count()
        log(f"复制后 = {c1}（消耗 {None if (c0 is None or c1 is None) else c0 - c1} 个）")
        log("等 5 秒让最后的合成动画走完")
        time.sleep(5.0)
        runner.phase_sell()
        time.sleep(1.3)
        log(f"售卖后 数量 = {runner.read_count()}，金币 = {runner.read_gold()}，"
            f"耗时 {(time.time() - t0):.1f} 秒")
        if prev_fg and prev_fg != runner.hwnd:
            force_foreground(prev_fg)
        return 0

    if len(sys.argv) > 1 and sys.argv[1] == "onepass":
        # 一次完整改进型流程：购买 → 复制 → 购买 → 售卖 → 点开商店页面
        runner.calibrate()
        log(f"起始 完美投影仪 = {runner.read_count()}，金币 = {runner.read_gold()}")
        t0 = time.time()
        runner.phase_buy()
        runner.phase_copy()
        runner.phase_buy()
        runner.phase_sell()
        time.sleep(1.3)
        log(f"结束 完美投影仪 = {runner.read_count()}，金币 = {runner.read_gold()}，"
            f"总耗时 {(time.time() - t0) / 60:.1f} 分钟")
        log("点开商店页面留给你核对")
        click(*SHOP_TOGGLE)
        time.sleep(PANEL_OPEN_WAIT)
        if prev_fg and prev_fg != runner.hwnd:
            force_foreground(prev_fg)
        return 0

    if len(sys.argv) > 1 and sys.argv[1] == "copydiag":
        # 逐次核对：每拖一次就读数量，看哪几次没生效
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 15
        runner.calibrate()
        prev = runner.read_count()
        log(f"开始逐次核对，起始 {prev}，共 {n} 次")
        lost = 0
        for i in range(1, n + 1):
            ok = runner.copy_once()
            time.sleep(0.35)
            cur = runner.read_count()
            dropped = (cur == prev)
            lost += 1 if dropped else 0
            log(f"  第 {i:2d} 次：{prev} -> {cur} {'**未生效**' if dropped else ''}"
                f"{'' if ok else '（拖拽没发出）'}")
            prev = cur
        log(f"逐次核对结束：{n} 次里 {lost} 次未生效")
        if prev_fg and prev_fg != runner.hwnd:
            force_foreground(prev_fg)
        return 0

    if len(sys.argv) > 1 and sys.argv[1] == "cycle":
        # 验证新顺序：复制 → 购买 → 售卖
        runner.calibrate()
        c0 = runner.read_count()
        log(f"起始 完美投影仪 = {c0}")
        runner.phase_copy()
        c1 = runner.read_count()
        log(f"复制后 = {c1}（应 -{COPY_TIMES}）")
        runner.phase_buy()
        c2 = runner.read_count()
        log(f"购买后 = {c2}（应 +{BUY_TARGET * 3}）")
        runner.phase_sell()
        time.sleep(1.3)
        log(f"售卖后 数量 = {runner.read_count()}，金币 = {runner.read_gold()}")
        if prev_fg and prev_fg != runner.hwnd:
            force_foreground(prev_fg)
        return 0

    if len(sys.argv) > 1 and sys.argv[1] == "quick":
        # 测试用：先看现有复制仪，够就不买，直接复制+售卖
        runner.calibrate()
        have = runner.read_count()
        log(f"现有完美投影仪 {have} 个")
        if not have:
            log("没有复制仪，无法测试")
            if prev_fg and prev_fg != runner.hwnd:
                force_foreground(prev_fg)
            return 3
        n = min(have, COPY_TIMES)
        log(f"跳过购买，直接复制 {n} 次")
        runner.phase_copy(times=n)
        runner.phase_sell()
        if prev_fg and prev_fg != runner.hwnd:
            force_foreground(prev_fg)
        return 0
    if rounds:
        runner.calibrate()
        for _ in range(rounds):
            if stopped():
                break
            runner.round += 1
            log(f"===== 第 {runner.round} 轮 =====")
            runner.phase_buy()
            runner.phase_copy()
            runner.phase_sell()
    else:
        runner.run_forever()
    if prev_fg and prev_fg != runner.hwnd:
        force_foreground(prev_fg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
