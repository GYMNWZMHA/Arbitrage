# -*- coding: utf-8 -*-
"""界面启动器：置顶小窗，左侧开始/结束，中间固定宽度日志，右侧金币折线图。

窗口位于屏幕左下：客户区 1536×420，左上角 (0,1000)（物理像素）。
折线图数据来自独立进程每 60 秒写入的 金币曲线.csv。
"""
import ctypes
import os
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import scrolledtext

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 引擎 as core  # noqa: E402

WIN_W, WIN_H = 1536, 420
LEFT_W, LOG_W = 200, 600


def log_dir():
    if getattr(sys, "frozen", False):
        return os.path.join(os.path.dirname(sys.executable), "运行日志")
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "资源", "运行日志")


def crash_file():
    base = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else \
        os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, "崩溃.log")


def _crash(exc_type, exc, tb):
    import traceback
    txt = "".join(traceback.format_exception(exc_type, exc, tb))
    try:
        with open(crash_file(), "a", encoding="utf-8") as f:
            f.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n{txt}")
    except Exception:
        pass


sys.excepthook = _crash


def read_curve(path):
    pts = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            for i, line in enumerate(f):
                if i == 0:
                    continue
                parts = line.strip().split(",")
                if len(parts) != 2 or not parts[1]:
                    continue
                try:
                    pts.append((int(parts[0]), int(float(parts[1]))))
                except ValueError:
                    continue
    except FileNotFoundError:
        return []
    except Exception:
        return pts
    return pts


class App:
    def __init__(self, root):
        self.root = root
        self.q = queue.Queue()
        self.thread = None
        self.runner = None
        self.csv = os.path.join(log_dir(), "金币曲线.csv")
        self.hotkey_active = False
        self.t0 = None
        self.timer_running = False

        root.title("崩铁货币战争 自动套利")
        root.geometry(f"{WIN_W}x{WIN_H}+0+1000")
        root.attributes("-topmost", True)
        root.configure(bg="#0f1115")

        # 左：按钮
        left = tk.Frame(root, width=LEFT_W, bg="#171a20")
        left.pack(side="left", fill="y")
        left.pack_propagate(False)

        # 两个按钮用等高容器包住，保证大小完全一致
        box_start = tk.Frame(left, bg="#171a20", height=112)
        box_start.pack(side="top", fill="x", padx=14, pady=(16, 8))
        box_start.pack_propagate(False)

        self.btn_start = tk.Button(
            box_start, text="开始", command=self.on_start,
            font=("Microsoft YaHei UI", -40, "bold"),
            bg="#2e7d32", fg="white", activebackground="#388e3c",
            activeforeground="white", relief="flat", bd=0, cursor="hand2")
        self.btn_start.pack(fill="both", expand=True)

        box_stop = tk.Frame(left, bg="#171a20", height=112)
        box_stop.pack(side="top", fill="x", padx=14, pady=(0, 8))
        box_stop.pack_propagate(False)

        self.btn_stop = tk.Button(
            box_stop, text="结束\n(F8)", command=self.on_stop,
            font=("Microsoft YaHei UI", -24, "bold"),
            bg="#b71c1c", fg="white", activebackground="#d32f2f",
            activeforeground="white", relief="flat", bd=0, cursor="hand2")
        self.btn_stop.pack(fill="both", expand=True)

        # 计时器：从 00:00:00 正计时，小时位可超过 24
        self.timer_label = tk.Label(left, text="00:00:00", bg="#171a20", fg="#e3e8ee",
                                    font=("Consolas", -34, "bold"))
        self.timer_label.pack(side="top", fill="both", expand=True)

        # 中：固定宽度日志
        mid = tk.Frame(root, width=LOG_W, bg="#0f1115")
        mid.pack(side="left", fill="y")
        mid.pack_propagate(False)
        self.text = scrolledtext.ScrolledText(
            mid, bg="#0b0d11", fg="#d7dbe0", insertbackground="#d7dbe0",
            font=("Microsoft YaHei UI", 10), relief="flat", bd=0,
            state="disabled", wrap="char")
        self.text.pack(fill="both", expand=True, padx=(8, 4), pady=8)

        # 右：折线图
        right = tk.Frame(root, bg="#0b0d11")
        right.pack(side="left", fill="both", expand=True)
        self.canvas = tk.Canvas(right, bg="#0b0d11", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=(4, 8), pady=8)

        core.LOG = self.q.put
        self.root.after(150, self.poll)
        self.root.after(3000, self.draw_curve)
        self.put(f"就绪。日志目录：{log_dir()}")

    # ---------- 日志 ----------
    def put(self, msg):
        self.q.put(msg)

    def poll(self):
        try:
            while True:
                msg = self.q.get_nowait()
                self.text.configure(state="normal")
                self.text.insert("end", str(msg) + "\n")
                self.text.see("end")
                # 长时间运行：超过 3000 行就删掉最旧的，避免控件越跑越卡
                try:
                    n = int(self.text.index("end-1c").split(".")[0])
                    if n > 3000:
                        self.text.delete("1.0", f"{n - 3000}.0")
                except Exception:
                    pass
                self.text.configure(state="disabled")
        except queue.Empty:
            pass
        self.root.after(150, self.poll)

    # ---------- 折线图 ----------
    def draw_curve(self):
        try:
            self._draw()
        except Exception:
            pass
        self.root.after(3000, self.draw_curve)

    def _draw(self):
        c = self.canvas
        c.delete("all")
        w = c.winfo_width()
        h = c.winfo_height()
        if w < 50 or h < 50:
            return
        pad_l, pad_r, pad_t, pad_b = 104, 16, 40, 26   # 左侧留够 5–6 位数字的宽度
        x0, y0 = pad_l, h - pad_b
        x1, y1 = w - pad_r, pad_t

        pts = read_curve(self.csv)
        if not pts:
            c.create_text(x0, 10, anchor="w", fill="#8b93a1",
                          font=("Microsoft YaHei UI", 9), text="金币效率（每分钟采样，横轴 2 小时）")
        if not pts:
            c.create_text((x0 + x1) // 2, (y0 + y1) // 2, fill="#5a6270",
                          font=("Microsoft YaHei UI", 11), text="等待金币采样…")
            c.create_line(x0, y0, x1, y0, fill="#2a2f38")
            c.create_line(x0, y0, x0, y1, fill="#2a2f38")
            return

        base = pts[0][1]
        cur = pts[-1][1]
        vmin = min(v for _, v in pts)      # 纵轴下界：历史最低（初始值就是第一个点）
        vmax = max(cur, vmin + 1)
        # 横轴：原点是运行开始（0），量程随运行时长按 10 分 / 30 分 / 1 时 / 2 时 阶梯放大；
        # 超过 2 小时改为按采样点均分，刻度不再对应真实时长。
        t0 = pts[0][0]
        elapsed = max(pts[-1][0] - t0, 1)
        sparse = elapsed > 7200
        axis_span = elapsed
        if not sparse:
            for step in (600, 1800, 3600, 7200):
                if elapsed <= step:
                    axis_span = step
                    break

        def py(v):
            v = min(max(v, vmin), vmax)
            return y0 - (v - vmin) / (vmax - vmin) * (y0 - y1)

        for i in range(5):
            yy = y1 + i * (y0 - y1) / 4
            val = vmax - i * (vmax - vmin) / 4
            c.create_line(x0, yy, x1, yy, fill="#1c2129")
            c.create_text(x0 - 8, yy - 6, anchor="e", fill="#6d7583",
                          font=("Microsoft YaHei UI", 9), text=(f"{val:.0f}" if (vmax - vmin) >= 5 else f"{val:.1f}"))

        c.create_line(x0, y0, x1, y0, fill="#2a2f38")
        c.create_line(x0, y0, x0, y1, fill="#2a2f38")

        xy = []
        if sparse:
            n = len(pts)
            for i, (t, v) in enumerate(pts):
                xx = x0 + (i / max(1, n - 1)) * (x1 - x0)
                xy.append((xx, py(v)))
            labels = [f"{int(round(7200 * (i / 4) / 60))} 分" for i in range(5)]
        else:
            for t, v in pts:
                xx = x0 + (t - t0) / axis_span * (x1 - x0)
                xy.append((xx, py(v)))
            labels = [f"{int(round(axis_span * (i / 4) / 60))} 分" for i in range(5)]

        for i in range(5):
            xx = x0 + i * (x1 - x0) / 4
            c.create_text(xx, y0 + 12, fill="#6d7583",
                          font=("Microsoft YaHei UI", 8), text=labels[i])

        if len(xy) >= 2:
            c.create_line(xy, fill="#4fc3f7", width=2, smooth=False)
        for x, y in xy:
            c.create_oval(x - 2, y - 2, x + 2, y + 2, fill="#4fc3f7", outline="")

        delta = cur - base
        span_min = (pts[-1][0] - pts[0][0]) / 60 if len(pts) >= 2 else 0
        if span_min >= 1:
            per_min = delta / span_min
            per_hour = per_min * 60
        else:
            per_min = per_hour = 0
        c.create_text(x1, 10, anchor="e", fill="#cfd6df", font=("Microsoft YaHei UI", 9, "bold"),
                      text=f"当前 {cur}｜起始 {base}｜净增 {delta:+d}｜"
                           f"{per_min:+.0f}/分｜{per_hour:+.0f}/时")

    # ---------- 按钮与热键 ----------
    def on_start(self):
        if self.thread and self.thread.is_alive():
            self.put("已经在运行中")
            return
        core.STOP.clear()
        self.t0 = time.time()
        self.timer_running = True
        self.tick()
        self.hotkey_active = True
        threading.Thread(target=self.hotkey_loop, daemon=True).start()
        self.put("[热键] F8 已启用")
        self.thread = threading.Thread(target=self.worker, daemon=True)
        self.thread.start()

    def on_stop(self):
        self.hotkey_active = False
        self.timer_running = False
        core.STOP.set()
        self.put("[停止] 已发出停止信号，F8 热键已释放")

    def hotkey_loop(self):
        """只在运行期间轮询 F8，停止后立即退出，不长期占用按键。"""
        VK_F8 = 0x77
        while self.hotkey_active:
            if ctypes.windll.user32.GetAsyncKeyState(VK_F8) & 0x8000:
                self.hotkey_active = False
                try:
                    self.root.after(0, self.on_stop)
                except Exception:
                    pass
                return
            time.sleep(0.03)

    def tick(self):
        if self.t0 is None:
            return
        el = max(0, int(time.time() - self.t0))
        h, r = divmod(el, 3600)
        m, s = divmod(r, 60)
        self.timer_label.config(text=f"{h:02d}:{m:02d}:{s:02d}")
        if self.timer_running:
            self.root.after(300, self.tick)

    def worker(self):
        try:
            self.runner = core.Runner(log_dir=log_dir())
        except Exception as e:
            self.put(f"初始化失败：{e}")
            return
        try:
            self.runner.run_forever()
        except Exception as e:
            self.put(f"运行异常：{e}")
        finally:
            self.hotkey_active = False
            self.timer_running = False
        self.put("线程结束")


def single_instance():
    """同一时间只允许一个窗口：已有实例就把它还原并置前，返回 False。"""
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        user32 = ctypes.windll.user32
        k32.CreateMutexW(None, False, "Global\崩铁货币战争自动套利_单实例")
        if k32.GetLastError() == 183:      # ERROR_ALREADY_EXISTS
            hwnd = user32.FindWindowW(None, "崩铁货币战争 自动套利")
            if hwnd:
                user32.ShowWindow(hwnd, 9)          # SW_RESTORE
                user32.SetForegroundWindow(hwnd)
            return False
    except Exception:
        pass
    return True


def main():
    if "--gold-probe" in sys.argv or "--count-probe" in sys.argv:
        sys.exit(core.main())
    if not single_instance():
        return                      # 已有窗口在跑，直接退出

    def stage(msg):
        try:
            base = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else \
                os.path.dirname(os.path.abspath(__file__))
            with open(os.path.join(base, "启动.log"), "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
        except Exception:
            pass

    try:
        stage("开始")
        root = tk.Tk()
        stage("Tk 已创建")
        App(root)
        stage("界面已构建，进入 mainloop")
        root.mainloop()
        stage("mainloop 返回")
    except Exception:
        import traceback
        _crash(*sys.exc_info())
        stage("异常：" + traceback.format_exc().splitlines()[-1])
        raise


if __name__ == "__main__":
    main()
