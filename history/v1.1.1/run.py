"""py51 Studio 启动入口：python run.py [文件.py]"""
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

if __name__ == "__main__":
    try:
        from ide.launcher import main
    except ImportError as exc:
        print("缺少图形界面依赖：%s" % exc)
        print("请先执行:  pip install PySide6-Essentials pyserial")
        raise SystemExit(1)
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else None))
