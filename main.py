"""
NCM 音乐转换器 - 主程序入口
=========================
将网易云音乐 .ncm 加密文件转换为通用音频格式（FLAC/MP3）。
"""

import sys
import os

# 确保当前目录在模块搜索路径中
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from converter_gui import NcmConverterGUI


def main():
    """启动转换器 GUI"""
    app = NcmConverterGUI()
    app.run()


if __name__ == "__main__":
    main()