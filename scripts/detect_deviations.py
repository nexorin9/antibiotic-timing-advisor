#!/usr/bin/env python
"""
偏差检测脚本 - 运行偏差检测规则引擎
"""
import sys
import os
import argparse

# 添加项目根目录到 path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.database import get_session
from src.deviation_detector import run_detection


def main():
    parser = argparse.ArgumentParser(description='运行偏差检测规则引擎')
    parser.add_argument('--early-threshold', type=int, default=30,
                        help='过早阈值（分钟），默认 30')
    parser.add_argument('--late-threshold', type=int, default=60,
                        help='过晚阈值（分钟），默认 60')
    parser.add_argument('--verbose', action='store_true',
                        help='显示详细输出')

    args = parser.parse_args()

    session = get_session()

    try:
        if args.verbose:
            print(f"偏差检测参数:")
            print(f"  - 过早阈值: {args.early_threshold} 分钟")
            print(f"  - 过晚阈值: {args.late_threshold} 分钟")
            print()

        print("开始偏差检测...")

        deviations, stats = run_detection(
            session,
            early_threshold=args.early_threshold,
            late_threshold=args.late_threshold
        )

        if stats['total'] == 0:
            print("错误：未找到关联记录，请先运行关联引擎")
            sys.exit(1)

        print(f"\n偏差检测完成:")
        print(f"  - 总记录数: {stats['total']}")
        print(f"  - 合规: {stats['compliant']} ({stats['compliant']/stats['total']*100:.1f}%)")
        print(f"  - 过早: {stats['early']}")
        print(f"  - 过晚: {stats['late']}")
        print(f"  - 未给药: {stats['not_given']}")
        print(f"  - 严重偏差: {stats['severe_count']}")

        compliance_rate = (stats['compliant'] / stats['total'] * 100) if stats['total'] > 0 else 0
        print(f"\n  合规率: {compliance_rate:.1f}%")

        if args.verbose and deviations:
            print("\n偏差记录详情:")
            for dev in deviations[:10]:  # 只显示前10条
                print(f"  - 手术 {dev.surgery_id}: {dev.deviation_type.value}, {dev.severity.value}, {dev.time_difference_minutes}分钟")

    finally:
        session.close()


if __name__ == '__main__':
    main()