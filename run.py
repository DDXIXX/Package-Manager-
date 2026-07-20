#!/usr/bin/env python3
"""
Windows 已安装程序检测工具
==========================

扫描本机所有已安装程序，提供分类、说明和多格式报告输出。

用法:
    python run.py                    # 扫描并输出控制台报告
    python run.py --gui              # 启动 GUI 图形面板
    python run.py --html             # 生成 HTML 可视化报告
    python run.py --all              # 生成所有格式报告
    python run.py --llm              # 扫描 + 用 LLM 补全未知程序说明
    python run.py --export-csv       # 仅导出 CSV
    python run.py --list-unknown     # 列出所有未有描述的程序名
"""

import io
import sys

# 修复 Windows 控制台 UTF-8 编码问题
if sys.platform == "win32":
    try:
        if hasattr(sys.stdout, 'buffer') and not isinstance(sys.stdout, io.TextIOWrapper):
            sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        if hasattr(sys.stderr, 'buffer') and not isinstance(sys.stderr, io.TextIOWrapper):
            sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")
    except Exception:
        pass

import argparse
import sys
import json
from pathlib import Path

# 将当前目录加入 Python 路径
sys.path.insert(0, str(Path(__file__).parent))

from software_detector import run_scan, scan_registry


def main():
    parser = argparse.ArgumentParser(
        description="Windows 已安装程序检测与分析工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python run.py                    默认扫描 + 控制台报告
  python run.py --gui              启动图形面板
  python run.py --html             生成 HTML 报告
  python run.py --all              生成全部格式报告
  python run.py --list-unknown     列出无描述的程序名（用于 LLM 批量查询）
  python run.py --llm-key sk-xxx   调用 LLM 为未知程序生成描述
        """,
    )
    parser.add_argument("--html", action="store_true", help="生成 HTML 可视化报告")
    parser.add_argument("--csv", action="store_true", help="导出 CSV 格式报告")
    parser.add_argument("--json", action="store_true", help="导出 JSON 格式报告")
    parser.add_argument("--gui", action="store_true", help="启动 GUI 图形面板")
    parser.add_argument("--all", action="store_true", help="生成所有格式报告")
    parser.add_argument("--list-unknown", action="store_true", help="仅列出未被知识库匹配的程序名")
    parser.add_argument("--db", type=str, default=None, help="自定义软件描述数据库路径")
    parser.add_argument("--output", "-o", type=str, default="output", help="报告输出目录（默认: ./output）")
    parser.add_argument("--llm-key", type=str, default=None, help="LLM API Key（用于为未知程序生成描述）")
    parser.add_argument("--llm-provider", type=str, default="deepseek",
                        choices=["openai", "anthropic", "deepseek", "qwen"],
                        help="LLM 提供商（默认: deepseek）")
    parser.add_argument("--llm-model", type=str, default=None, help="LLM 模型名（默认按提供商自动选择）")
    parser.add_argument("--merge-db", action="store_true", help="将 LLM 生成的描述合并到本地知识库")

    args = parser.parse_args()

    # GUI 模式
    if args.gui:
        from gui import launch
        launch()
        return

    # 确定输出格式
    if args.all:
        formats = ["console", "csv", "json", "html"]
    else:
        formats = ["console"]
        if args.html:
            formats.append("html")
        if args.csv:
            formats.append("csv")
        if args.json:
            formats.append("json")

    # 数据库路径
    db_path = args.db or str(Path(__file__).parent / "software_db.json")
    output_dir = str(Path(__file__).parent / args.output)

    # 执行扫描
    programs, unmatched = run_scan(
        db_path=db_path,
        output_dir=output_dir,
        output_formats=formats,
    )

    # 列出未知程序
    if args.list_unknown:
        print(f"\n{'=' * 60}")
        print(f"未匹配描述的程序 ({len(unmatched)} 个):")
        print(f"{'=' * 60}")
        for name in unmatched:
            print(f"  - {name}")

        # 输出 JSON 格式方便直接复制到 LLM
        if unmatched:
            json_path = Path(output_dir) / "unknown_programs.json"
            json_path.parent.mkdir(parents=True, exist_ok=True)
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(unmatched, f, ensure_ascii=False, indent=2)
            print(f"\n已保存到: {json_path}")

    # LLM 补全描述
    if args.llm_key and unmatched:
        print(f"\n[LLM] 正在为 {len(unmatched)} 个未知程序生成描述...")
        llm_descriptions = query_llm_descriptions(
            unmatched,
            api_key=args.llm_key,
            provider=args.llm_provider,
            model=args.llm_model,
        )
        if llm_descriptions:
            print(f"      获得 {len(llm_descriptions)} 条描述")

            # 合并到数据库
            if args.merge_db:
                merge_to_db(db_path, llm_descriptions)
                print(f"      已合并到: {db_path}")

            # 打印结果
            print(f"\n{'─' * 60}")
            for name, desc in llm_descriptions.items():
                print(f"  {name}")
                print(f"    -> {desc}")
                print()


def query_llm_descriptions(program_names, api_key, provider="deepseek", model=None):
    """
    调用 LLM API 为程序名生成描述。

    Returns:
        dict: {程序名: 描述}
    """
    prompt = f"""你是一个 Windows 软件专家。请为以下每个程序提供一句中文说明（20-40字），说明该程序的用途。

{chr(10).join(f'- {name}' for name in program_names)}

要求：
1. 用中文回答
2. 每个程序一句话说明功能
3. 系统组件说明"运行XX程序所需的系统组件"
4. 驱动程序说明对应什么硬件
5. 无法确定的填"待确认"
6. 只输出 JSON 格式：{{"程序名": "说明", ...}}"""

    try:
        if provider == "deepseek":
            from openai import OpenAI
            client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")
            response = client.chat.completions.create(
                model=model or "deepseek-chat",
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                temperature=0.3,
                max_tokens=4096,
            )
            return json.loads(response.choices[0].message.content)

        elif provider == "openai":
            from openai import OpenAI
            client = OpenAI(api_key=api_key)
            response = client.chat.completions.create(
                model=model or "gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                temperature=0.3,
            )
            return json.loads(response.choices[0].message.content)

        elif provider == "anthropic":
            import anthropic
            client = anthropic.Anthropic(api_key=api_key)
            response = client.messages.create(
                model=model or "claude-haiku-4-5-20251001",
                max_tokens=4096,
                messages=[{"role": "user", "content": prompt + "\n\n只输出 JSON，不要其他内容。"}],
            )
            text = response.content[0].text.strip()
            if text.startswith("```"):
                text = text.split("\n", 1)[1].rsplit("```", 1)[0]
            return json.loads(text)

        elif provider == "qwen":
            from openai import OpenAI
            client = OpenAI(api_key=api_key,
                          base_url="https://dashscope.aliyuncs.com/compatible-mode/v1")
            response = client.chat.completions.create(
                model=model or "qwen-plus",
                messages=[{"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                temperature=0.3,
            )
            return json.loads(response.choices[0].message.content)

    except ImportError as e:
        print(f"  [错误] 缺少依赖库: {e}")
        print(f"  请安装: pip install openai  (或 pip install anthropic)")
        return {}
    except Exception as e:
        print(f"  [错误] LLM 调用失败: {e}")
        return {}


def merge_to_db(db_path, new_descriptions):
    """将新描述合并到本地知识库"""
    db_path = Path(db_path)
    if db_path.exists():
        with open(db_path, "r", encoding="utf-8") as f:
            db = json.load(f)
    else:
        db = {}

    db.update(new_descriptions)

    with open(db_path, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
