"""
NCM 转换器 - 图形界面模块
=========================
基于 tkinter 构建的简洁 Windows 界面，支持拖拽添加文件。
"""

import os
import re
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from urllib.parse import unquote

from ncm_decrypt import decrypt_ncm

# 尝试导入拖拽支持库
try:
    from tkinterdnd2 import TkinterDnD
    HAS_DND = True
except ImportError:
    HAS_DND = False


class DropArea(tk.Frame):
    """可拖拽放置区域，显示提示文字"""

    def __init__(self, master, on_drop, **kw):
        super().__init__(master, **kw)
        self.on_drop = on_drop
        self.configure(bg="#f0f0f0", highlightbackground="#cccccc",
                       highlightthickness=2, relief="solid")

        self.label = tk.Label(
            self,
            text="将 .ncm 文件拖拽到此处",
            font=("Microsoft YaHei UI", 11),
            fg="#999999",
            bg="#f0f0f0",
        )
        self.label.pack(expand=True, fill=tk.BOTH, padx=20, pady=20)

        if HAS_DND:
            self.drop_target_register("*")
            self.dnd_bind("<<Drop>>", self._on_drop)
            self.dnd_bind("<<DragEnter>>", self._on_drag_enter)
            self.dnd_bind("<<DragLeave>>", self._on_drag_leave)
            self.dnd_bind("<<DragPos>>", self._on_drag_pos)

    def _on_drag_enter(self, event):
        """拖拽进入时高亮"""
        self.configure(bg="#e8f4e8", highlightbackground="#4CAF50")
        self.label.configure(bg="#e8f4e8", fg="#4CAF50",
                             text="松开鼠标添加文件")

    def _on_drag_leave(self, event):
        """拖拽离开时恢复"""
        self.configure(bg="#f0f0f0", highlightbackground="#cccccc")
        self.label.configure(bg="#f0f0f0", fg="#999999",
                             text="将 .ncm 文件拖拽到此处")

    def _on_drag_pos(self, event):
        """拖拽经过时阻止默认行为"""
        pass

    def _on_drop(self, event):
        """处理文件拖放"""
        self.configure(bg="#f0f0f0", highlightbackground="#cccccc")
        self.label.configure(bg="#f0f0f0", fg="#999999",
                             text="将 .ncm 文件拖拽到此处")

        # 解析拖拽的文件路径
        raw_data = event.data
        files = _parse_drop_data(raw_data)
        self.on_drop(files)


def _parse_drop_data(raw_data):
    """
    解析拖拽事件中的数据，提取文件路径列表。

    支持格式：
      - file:///C:/path/to/file.ncm
      - {file:///C:/path/to/file.ncm}
      - C:\\path\\to\\file.ncm
    """
    files = []
    if not raw_data:
        return files

    # 处理花括号包裹的路径
    raw_data = raw_data.strip().strip("{}")

    # 分割多个文件（空格分隔或换行分隔）
    for part in re.split(r'[\s\n]+', raw_data):
        part = part.strip()
        if not part:
            continue

        # 去掉多余的末尾花括号
        part = part.rstrip("}")

        # 处理 file:/// 协议
        if part.startswith("file:///"):
            path = unquote(part[8:])  # 去掉 file:/// 前缀
            # Windows 路径兼容：/C:/... → C:/...
            if len(path) >= 2 and path[1] == ":":
                pass  # 已经是 C:/... 格式
        else:
            path = part

        # 规范化路径
        path = os.path.normpath(path)
        if os.path.isfile(path) and path.lower().endswith(".ncm"):
            files.append(path)

    return files


class NcmConverterGUI:
    """NCM 文件转换器主界面"""

    def __init__(self):
        # 支持拖拽则使用 TkinterDnD，否则使用普通 Tk
        if HAS_DND:
            self.root = TkinterDnD.Tk()
        else:
            self.root = tk.Tk()

        self.root.title("NCM 音乐转换器")
        self.root.geometry("680x620")
        self.root.minsize(600, 540)
        self.root.resizable(True, True)

        self.file_list = []      # 待转换文件列表
        self.output_dir = ""     # 输出目录
        self.converting = False  # 是否正在转换

        self._setup_ui()
        self._center_window()

    def _center_window(self):
        """将窗口居中显示"""
        self.root.update_idletasks()
        w = self.root.winfo_width()
        h = self.root.winfo_height()
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = (sw - w) // 2
        y = (sh - h) // 2
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    def _setup_ui(self):
        """构建界面布局"""
        # ---------- 顶部：文件操作区 ----------
        top_frame = ttk.LabelFrame(self.root, text="选择文件", padding=8)
        top_frame.pack(fill=tk.X, padx=10, pady=(10, 0))

        btn_frame = ttk.Frame(top_frame)
        btn_frame.pack(fill=tk.X)

        ttk.Button(btn_frame, text="添加文件", command=self._add_files).pack(
            side=tk.LEFT, padx=(0, 5)
        )
        ttk.Button(btn_frame, text="添加文件夹", command=self._add_folder).pack(
            side=tk.LEFT, padx=5
        )
        ttk.Button(btn_frame, text="清空列表", command=self._clear_list).pack(
            side=tk.LEFT, padx=5
        )

        self.count_label = ttk.Label(btn_frame, text="共 0 个文件")
        self.count_label.pack(side=tk.RIGHT, padx=5)

        # ---------- 拖拽放置区 ----------
        self.drop_area = DropArea(
            self.root,
            on_drop=self._on_files_dropped,
        )
        self.drop_area.pack(fill=tk.X, padx=10, pady=(5, 0))

        # ---------- 文件列表 ----------
        list_frame = ttk.LabelFrame(self.root, text="待转换文件", padding=8)
        list_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(5, 0))

        self.listbox = tk.Listbox(
            list_frame,
            selectmode=tk.EXTENDED,
            activestyle="none",
            font=("Microsoft YaHei UI", 9),
        )
        self.listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        scrollbar = ttk.Scrollbar(
            list_frame, orient=tk.VERTICAL, command=self.listbox.yview
        )
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.listbox.config(yscrollcommand=scrollbar.set)

        # ---------- 设置区 ----------
        setting_frame = ttk.LabelFrame(self.root, text="转换设置", padding=8)
        setting_frame.pack(fill=tk.X, padx=10, pady=(5, 0))

        # 输出格式
        fmt_frame = ttk.Frame(setting_frame)
        fmt_frame.pack(fill=tk.X, pady=2)

        ttk.Label(fmt_frame, text="输出格式：").pack(side=tk.LEFT)
        self.format_var = tk.StringVar(value="flac")
        ttk.Radiobutton(
            fmt_frame, text="FLAC（无损，推荐）", variable=self.format_var, value="flac"
        ).pack(side=tk.LEFT, padx=5)
        ttk.Radiobutton(
            fmt_frame, text="MP3（通用兼容）", variable=self.format_var, value="mp3"
        ).pack(side=tk.LEFT, padx=5)

        # 输出目录
        dir_frame = ttk.Frame(setting_frame)
        dir_frame.pack(fill=tk.X, pady=2)

        ttk.Label(dir_frame, text="输出目录：").pack(side=tk.LEFT)
        self.dir_label = ttk.Label(
            dir_frame, text="与源文件相同", foreground="gray"
        )
        self.dir_label.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        ttk.Button(
            dir_frame, text="选择目录", command=self._select_output_dir
        ).pack(side=tk.RIGHT)

        # ---------- 进度条 ----------
        progress_frame = ttk.Frame(self.root)
        progress_frame.pack(fill=tk.X, padx=10, pady=(5, 0))

        self.progress = ttk.Progressbar(progress_frame, mode="determinate")
        self.progress.pack(fill=tk.X)

        # ---------- 底部：状态 + 转换按钮 ----------
        bottom_frame = ttk.Frame(self.root)
        bottom_frame.pack(fill=tk.X, padx=10, pady=(5, 10))

        self.status_label = ttk.Label(bottom_frame, text="就绪", foreground="gray")
        self.status_label.pack(side=tk.LEFT)

        self.convert_btn = ttk.Button(
            bottom_frame, text="开始转换", command=self._start_convert
        )
        self.convert_btn.pack(side=tk.RIGHT)

    # ---------- 拖拽处理 ----------

    def _on_files_dropped(self, files):
        """拖拽文件后的回调"""
        if not files:
            self._update_status("未检测到 .ncm 文件")
            return

        added = 0
        for f in files:
            if f not in self.file_list:
                self.file_list.append(f)
                self.listbox.insert(tk.END, os.path.basename(f))
                added += 1

        self._update_count()
        self._update_status(f"拖拽添加了 {added} 个 .ncm 文件")

    # ---------- 事件处理 ----------

    def _add_files(self):
        """添加文件到列表"""
        files = filedialog.askopenfilenames(
            title="选择 NCM 文件",
            filetypes=[("NCM 文件", "*.ncm"), ("所有文件", "*.*")],
        )
        for f in files:
            if f not in self.file_list:
                self.file_list.append(f)
                self.listbox.insert(tk.END, os.path.basename(f))
        self._update_count()

    def _add_folder(self):
        """添加文件夹中的所有 .ncm 文件"""
        folder = filedialog.askdirectory(title="选择包含 NCM 文件的文件夹")
        if not folder:
            return
        count = 0
        for root, _, files in os.walk(folder):
            for f in files:
                if f.lower().endswith(".ncm"):
                    full_path = os.path.join(root, f)
                    if full_path not in self.file_list:
                        self.file_list.append(full_path)
                        self.listbox.insert(tk.END, f)
                        count += 1
        if count == 0:
            messagebox.showinfo("提示", "该文件夹中没有找到 .ncm 文件")
        self._update_count()

    def _clear_list(self):
        """清空文件列表"""
        self.file_list.clear()
        self.listbox.delete(0, tk.END)
        self._update_count()

    def _select_output_dir(self):
        """选择输出目录"""
        dir_path = filedialog.askdirectory(title="选择输出目录")
        if dir_path:
            self.output_dir = dir_path
            self.dir_label.config(text=dir_path, foreground="black")

    def _update_count(self):
        """更新文件数量显示"""
        self.count_label.config(text=f"共 {len(self.file_list)} 个文件")

    def _start_convert(self):
        """开始转换（在后台线程执行）"""
        if not self.file_list:
            messagebox.showwarning("提示", "请先添加要转换的 NCM 文件")
            return

        if self.converting:
            return

        self.converting = True
        self.convert_btn.config(text="转换中...", state=tk.DISABLED)
        self.progress["value"] = 0
        self.progress["maximum"] = len(self.file_list)

        thread = threading.Thread(target=self._convert_all, daemon=True)
        thread.start()

    def _convert_all(self):
        """批量转换所有文件"""
        fmt = self.format_var.get()
        out_dir = self.output_dir if self.output_dir else None
        success = 0
        fail = 0

        for i, ncm_path in enumerate(self.file_list):
            file_name = os.path.basename(ncm_path)
            self._update_status(
                f"正在转换 [{i+1}/{len(self.file_list)}]: {file_name}"
            )

            try:
                output_path, song_name = decrypt_ncm(ncm_path, out_dir, fmt)
                success += 1
                self._log_message(
                    f"✓ {song_name} → {os.path.basename(output_path)}"
                )
            except Exception as e:
                fail += 1
                self._log_message(f"✗ {file_name}: {e}")

            self.root.after(0, lambda v=i + 1: self.progress.config(value=v))

        self.root.after(0, self._on_convert_done, success, fail)

    def _on_convert_done(self, success, fail):
        """转换完成回调"""
        self.converting = False
        self.convert_btn.config(text="开始转换", state=tk.NORMAL)
        self.progress["value"] = self.progress["maximum"]

        summary = f"转换完成！成功 {success} 个"
        if fail > 0:
            summary += f"，失败 {fail} 个"
        self._update_status(summary)
        messagebox.showinfo("完成", summary)

    def _update_status(self, text):
        """更新状态栏（线程安全）"""
        self.root.after(0, lambda: self.status_label.config(text=text))

    def _log_message(self, text):
        """在状态栏显示日志消息"""
        self.root.after(0, lambda: self.status_label.config(text=text))

    def run(self):
        """启动主循环"""
        self.root.mainloop()