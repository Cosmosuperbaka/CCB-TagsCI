"""依次运行全部 Extra Tags 爬虫，单个失败不影响其余作品。"""
import os
import subprocess
import sys
from pathlib import Path

CRAWLER_ROOT = Path(__file__).resolve().parent


def run_crawlers(root: Path) -> list[str]:
    """返回运行失败的作品目录名。"""
    crawlers = sorted(root.glob("*/crawler.py"))
    if not crawlers:
        raise FileNotFoundError(f"没有找到任何爬虫: {root}")
    env = {
        **os.environ,
        "PYTHONPATH": os.pathsep.join(
            filter(None, [str(CRAWLER_ROOT.parent), os.environ.get("PYTHONPATH")])
        ),
        # 子进程与本进程交替输出，不关缓冲日志顺序会错乱
        "PYTHONUNBUFFERED": "1",
    }

    failed = []
    for crawler in crawlers:
        name = crawler.parent.name
        print(f"\n[运行] {name}", flush=True)
        if subprocess.run([sys.executable, str(crawler)], env=env).returncode != 0:
            failed.append(name)

    print(f"\n总计 {len(crawlers)} 个，成功 {len(crawlers) - len(failed)} 个，失败 {len(failed)} 个。")
    for name in failed:
        print(f"  - {name}")
    return failed


def main() -> int:
    failed = run_crawlers(CRAWLER_ROOT)
    if os.environ.get("GITHUB_ACTIONS"):
        for name in failed:
            print(f"::error title=Extra Tags 爬虫失败::{name}，已保留原有数据")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
