"""
NCM 转换器 - 图形界面模块
=========================
基于 tkinter 构建的简洁 Windows 界面。
"""

import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ncm_decrypt import decrypt_ncm


class NcmConverterGUI:
    """NCM 文件转换器主界面"""

    def __init__(self):
        self.root = tk.Tk()
        self.root.title("NCM 音乐转换器")
        self.root.geometry("680x520")
        self.root.minsize(600, 460)
        self.root.resizable(True, True)

        # 设置窗口图标（如果有）
        try:
            self.root.iconbitmap(default="")
        except Exception:
            pass

        self.file_list = []  # 待转换文件列表
        self.output_dir = ""  # 输出目录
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

        # 文件数量标签
        self.count_label = ttk.Label(btn_frame, text="共 0 个文件")
        self.count_label.pack(side=tk.RIGHT, padx=5)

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

        scrollbar = ttk.Scrollbar(list_frame, orient=tk.VERTICAL, command=self.listbox.yview)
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
        ttk.Button(dir_frame, text="选择目录", command=self._select_output_dir).pack(
            side=tk.RIGHT
        )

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
            self._update_status(f"正在转换 [{i+1}/{len(self.file_list)}]: {file_name}")

            try:
                output_path, song_name = decrypt_ncm(ncm_path, out_dir, fmt)
                success += 1
                self._log_message(f"✓ {song_name} → {os.path.basename(output_path)}")
            except Exception as e:
                fail += 1
                self._log_message(f"✗ {file_name}: {e}")

            # 更新进度条
            self.root.after(0, lambda v=i + 1: self.progress.config(value=v))

        # 完成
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
        """在列表底部追加日志（暂用状态栏轮换显示）"""
        self.root.after(0, lambda: self.status_label.config(text=text))

    def run(self):
        """启动主循环"""
        self.root.mainloop()