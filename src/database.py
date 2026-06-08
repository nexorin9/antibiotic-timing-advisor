"""
数据库初始化和连接管理
"""
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, scoped_session
from sqlalchemy.pool import StaticPool
from .models import Base

# 全局变量
_engine = None
_session_factory = None


def get_database_path():
    """获取数据库路径，默认在项目目录下"""
    # 如果在项目子目录内运行
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    db_path = os.path.join(project_root, 'antibiotic_timing_advisor.db')
    return db_path


def init_database(db_path=None, connection_url=None, echo=False):
    """
    初始化数据库连接

    Args:
        db_path: 数据库路径，如果为None则使用默认路径（SQLite）
        connection_url: PostgreSQL 连接字符串（优先级高于 db_path）
        echo: 是否打印SQL语句（调试用）

    Returns:
        engine, session_factory
    """
    global _engine, _session_factory

    # 如果提供了 connection_url，优先使用它
    if connection_url:
        _engine = create_engine(connection_url, echo=echo)
        _session_factory = sessionmaker(bind=_engine)
        return _engine, _session_factory

    if db_path is None:
        db_path = get_database_path()

    # 确保目录存在
    db_dir = os.path.dirname(db_path)
    if db_dir and not os.path.exists(db_dir):
        os.makedirs(db_dir, exist_ok=True)

    # 创建engine
    if db_path.endswith('.db'):
        # SQLite 数据库
        connection_string = f'sqlite:///{db_path}'
        _engine = create_engine(
            connection_string,
            echo=echo,
            poolclass=StaticPool,  # SQLite 单线程优化
            connect_args={'check_same_thread': False}
        )
    else:
        # 其他数据库（如 PostgreSQL）
        _engine = create_engine(db_path, echo=echo)

    # 创建 session factory
    _session_factory = sessionmaker(bind=_engine)

    return _engine, _session_factory


def get_engine():
    """获取 engine 实例"""
    global _engine
    if _engine is None:
        init_database()
    return _engine


def get_session():
    """获取新的数据库 session"""
    global _session_factory
    if _session_factory is None:
        init_database()
    return scoped_session(_session_factory)


def create_tables(engine=None):
    """
    创建所有表

    Args:
        engine: 可选的 engine 实例
    """
    if engine is None:
        engine = get_engine()

    # 导入所有模型以确保它们被注册
    from . import models  # noqa: F401

    Base.metadata.create_all(engine)


def drop_tables(engine=None):
    """
    删除所有表（谨慎使用）

    Args:
        engine: 可选的 engine 实例
    """
    if engine is None:
        engine = get_engine()

    Base.metadata.drop_all(engine)


def reset_database(db_path=None):
    """
    重置数据库（删除旧数据库并重新创建）

    Args:
        db_path: 数据库路径
    """
    if db_path is None:
        db_path = get_database_path()

    # 删除旧数据库文件
    if os.path.exists(db_path):
        os.remove(db_path)

    # 重新初始化
    init_database(db_path)
    create_tables()


if __name__ == '__main__':
    # 测试数据库初始化
    print("初始化数据库...")
    engine, session_factory = init_database(echo=True)
    print(f"数据库引擎: {engine}")
    print("创建表结构...")
    create_tables(engine)
    print("数据库初始化完成!")