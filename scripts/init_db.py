#!/usr/bin/env python3
"""
数据库初始化脚本
创建 SQLite 数据库和表结构
"""
import sys
import os

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.database import init_database, create_tables, get_database_path


def main():
    print("=" * 60)
    print("Antibiotic-Timing-Advisor 数据库初始化")
    print("=" * 60)

    # 获取数据库路径
    db_path = get_database_path()
    print(f"\n数据库路径: {db_path}")

    # 检查数据库是否已存在
    if os.path.exists(db_path):
        response = input("\n数据库已存在，是否重新创建？（会删除旧数据）[y/N]: ")
        if response.lower() != 'y':
            print("取消初始化")
            return
        print("删除旧数据库...")

    # 初始化数据库
    print("\n初始化数据库连接...")
    engine, _ = init_database(db_path=db_path, echo=False)
    print("数据库连接成功!")

    # 创建表结构
    print("\n创建表结构...")
    create_tables(engine)
    print("表结构创建成功!")

    # 验证表是否存在
    from sqlalchemy import inspect
    inspector = inspect(engine)
    tables = inspector.get_table_names()
    print(f"\n已创建的表: {', '.join(tables)}")

    print("\n" + "=" * 60)
    print("数据库初始化完成!")
    print("=" * 60)


if __name__ == '__main__':
    main()