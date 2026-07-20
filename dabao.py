"""
打包脚本 — 将程序打包为单个 exe 文件
===============================
运行：python 打包.py

输出：dist/软件检测.exe（12MB 左右，双击即用，完全离线）
"""

import subprocess
import sys
from pathlib import Path


def build():
    root = Path(__file__).parent

    print("=" * 50)
    print("  软件检测 — PyInstaller 打包")
    print("=" * 50)

    # 检查 PyInstaller
    try:
        import PyInstaller
        print(f"  PyInstaller: {PyInstaller.__version__}")
    except ImportError:
        print("  正在安装 PyInstaller...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"])
        print("  安装完成")

    # 打包参数
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onefile",                    # 单文件 exe
        "--noconsole",                  # 无黑窗口（GUI 模式）
        "--name", "软件检测",            # 输出文件名
        "--add-data", f"software_db.json{';.' if sys.platform == 'win32' else ':.'}",
        "--add-data", f"software_detector.py{';.' if sys.platform == 'win32' else ':.'}",
        "--clean",                      # 清理临时文件
        "gui.py",
    ]

    print(f"  执行: {' '.join(cmd)}")
    print()

    result = subprocess.run(cmd, cwd=str(root))

    if result.returncode == 0:
        exe = root / "dist" / "软件检测.exe"
        size_mb = exe.stat().st_size / (1024 * 1024) if exe.exists() else 0
        print()
        print("=" * 50)
        print(f"  ✅ 打包成功！")
        print(f"  📦 {exe}")
        print(f"  📏 大小：{size_mb:.1f} MB")
        print(f"  🖱 双击即可运行，无需安装 Python")
        print("=" * 50)
    else:
        print()
        print("❌ 打包失败，请检查错误信息。")
        sys.exit(result.returncode)


if __name__ == "__main__":
    build()
