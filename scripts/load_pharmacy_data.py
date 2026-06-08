"""
加载药房发药数据到数据库

用法:
    python scripts/load_pharmacy_data.py <csv_file>
    python scripts/load_pharmacy_data.py <csv_file> --db-path <db_path>
"""
import argparse
import os
import sys

# 添加项目根目录到 path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.adapters.pharmacy_adapter import PharmacyAdapter
from src.database import get_session, init_db


def main():
    parser = argparse.ArgumentParser(description='加载药房发药数据到数据库')
    parser.add_argument('csv_file', help='CSV 文件路径')
    parser.add_argument('--db-path', default=None, help='数据库路径')
    args = parser.parse_args()

    # 初始化数据库
    init_db()

    # 加载数据
    adapter = PharmacyAdapter()
    try:
        result = adapter.load_to_database(args.csv_file)

        print(f"成功加载 {result['loaded']} 条预防性抗生素记录")
        print(f"过滤了 {result['filtered']} 条非目标药品")
        if result['errors'] > 0:
            print(f"有 {result['errors']} 条记录加载失败")

        if adapter.get_errors():
            print("\n加载失败的记录:")
            for err in adapter.get_errors()[:10]:
                print(f"  - patient_id={err['patient_id']}: {err['error']}")
            if len(adapter.get_errors()) > 10:
                print(f"  ... 还有 {len(adapter.get_errors()) - 10} 条")

    except FileNotFoundError as e:
        print(f"错误: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"错误: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()