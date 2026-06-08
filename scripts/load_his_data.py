#!/usr/bin/env python3
"""
加载 HIS 手术数据到数据库
命令行工具
"""
import sys
import os
import argparse

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.adapters.his_adapter import HisAdapter
from src.database import init_database, create_tables, get_session


def main():
    parser = argparse.ArgumentParser(description='加载 HIS 手术数据到数据库')
    parser.add_argument('filepath', nargs='?', help='HIS CSV 文件路径')
    parser.add_argument('--prep-minutes', type=int, default=45,
                        help='手术准备时间（分钟），用于估算缺失的 incision_time')
    parser.add_argument('--db-path', type=str, default=None,
                        help='数据库路径')
    parser.add_argument('--recreate-db', action='store_true',
                        help='重新创建数据库（会删除旧数据）')

    args = parser.parse_args()

    # 如果没有提供文件路径，尝试使用默认路径
    filepath = args.filepath
    if not filepath:
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        filepath = os.path.join(project_root, 'data', 'his_surgeries.csv')

    if not os.path.exists(filepath):
        print(f"错误: 文件不存在: {filepath}")
        sys.exit(1)

    # 初始化数据库
    if args.recreate_db:
        from src.database import reset_database
        print("重置数据库...")
        if args.db_path:
            reset_database(args.db_path)
        else:
            reset_database()
        print("数据库已重置")

    print("初始化数据库连接...")
    engine, _ = init_database(db_path=args.db_path)
    create_tables(engine)
    print("数据库连接成功!")

    # 加载数据
    print(f"\n加载 HIS 数据: {filepath}")
    print(f"手术准备时间: {args.prep_minutes} 分钟")

    adapter = HisAdapter(prep_minutes=args.prep_minutes)

    try:
        session = get_session()
        stats = adapter.load_to_database(filepath, session)
        session.close()

        print(f"\n加载完成!")
        print(f"成功加载: {stats['loaded']} 条")
        print(f"  错误: {stats['errors']} 条")

        if adapter.get_errors():
            print("\n错误详情:")
            for err in adapter.get_errors()[:10]:
                print(f"  - {err['surgery_id']}: {err['error']}")
            if len(adapter.get_errors()) > 10:
                print(f"  ... 还有 {len(adapter.get_errors()) - 10} 条错误")

    except Exception as e:
        print(f"\n加载失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()