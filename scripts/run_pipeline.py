"""
独立运行脚本 - 调用 Pipeline.run_full_pipeline()
"""
import os
import sys

# 添加项目根目录到 path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

import argparse
from src.pipeline import run_pipeline


def main():
    parser = argparse.ArgumentParser(
        description='围手术期抗生素给药时机分析管道 - 一键运行全流程'
    )
    parser.add_argument(
        '--his-path',
        help='HIS 手术数据 CSV 文件路径'
    )
    parser.add_argument(
        '--pharmacy-path',
        help='药房发药数据 CSV 文件路径'
    )
    parser.add_argument(
        '--db-path',
        help='SQLite 数据库文件路径'
    )
    parser.add_argument(
        '--output-dir',
        help='报告输出目录'
    )
    parser.add_argument(
        '--skip-reminders',
        action='store_true',
        help='跳过 LLM 提醒生成'
    )
    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='显示详细日志'
    )

    args = parser.parse_args()

    print("=" * 60)
    print("围手术期抗生素给药时机分析管道")
    print("=" * 60)

    results = run_pipeline(
        his_path=args.his_path,
        pharmacy_path=args.pharmacy_path,
        db_path=args.db_path,
        output_dir=args.output_dir,
        skip_reminders=args.skip_reminders,
        verbose=args.verbose
    )

    if results['success']:
        print("\n[bold green]管道执行成功![/bold green]")
        print(f"总耗时: {results['total_time']:.2f} 秒")

        for step_name, step_result in results['steps'].items():
            status = "✓" if step_result['success'] else "✗"
            print(f"  {status} {step_name}: {step_result}")
    else:
        print(f"\n[bold red]管道执行失败![/bold red]")
        print(f"错误: {results.get('error', '未知错误')}")
        sys.exit(1)


if __name__ == '__main__':
    main()