"""
运行关联引擎的脚本
命令行工具：python -m scripts.run_correlation --time-window 2
"""
import sys
import os
import argparse

# 添加项目根目录到 path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.database import init_database, create_tables, get_session
from src.correlation_engine import run_correlation


def main():
    parser = argparse.ArgumentParser(description='运行数据关联引擎')
    parser.add_argument('--time-window', type=int, default=2,
                        help='时间窗口（小时），默认 2 小时')
    parser.add_argument('--dry-run', action='store_true',
                        help='仅显示统计，不写入数据库')

    args = parser.parse_args()

    # 初始化数据库
    print("初始化数据库...")
    init_database()
    create_tables()

    session = get_session()

    try:
        from src.models import Surgery, PharmacyRecord

        # 检查数据
        surgery_count = session.query(Surgery).count()
        pharmacy_count = session.query(PharmacyRecord).count()

        print(f"数据统计:")
        print(f"  - 手术记录: {surgery_count} 条")
        print(f"  - 发药记录: {pharmacy_count} 条")
        print(f"  - 时间窗口: {args.time_window} 小时")

        if surgery_count == 0 or pharmacy_count == 0:
            print("错误: 请先加载 HIS 和药房数据")
            return 1

        # 运行关联
        print("\n运行关联引擎...")
        correlations, stats = run_correlation(session, time_window_hours=args.time_window)

        print(f"\n关联完成:")
        print(f"  - 总手术数: {stats['total_surgeries']}")
        print(f"  - 匹配成功: {stats['matched']}")
        print(f"  - 无匹配: {stats['unmatched']}")

        if args.dry_run:
            print("\n[Dry Run] 未写入数据库")
            session.rollback()
        else:
            print("\n关联结果已保存到数据库")

        # 显示部分关联结果
        print("\n关联结果详情:")
        matched_count = 0
        for corr in correlations:
            if corr.is_matched and matched_count < 10:
                surgery = session.query(Surgery).get(corr.surgery_id)
                pharmacy = session.query(PharmacyRecord).get(corr.pharmacy_record_id)
                if surgery and pharmacy:
                    print(f"  - 手术 {surgery.surgery_id} (患者 {surgery.patient_id}): "
                          f"给药 {pharmacy.drug_name}, "
                          f"时间差 {corr.time_difference_minutes} 分钟")
                    matched_count += 1

        return 0

    except Exception as e:
        print(f"错误: {e}")
        session.rollback()
        return 1
    finally:
        session.close()


if __name__ == '__main__':
    sys.exit(main())