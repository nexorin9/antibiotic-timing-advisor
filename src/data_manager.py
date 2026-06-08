"""
数据管理器 - 支持数据版本管理、回滚操作、运行历史追踪
"""
import os
import hashlib
import json
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
from pathlib import Path

from .database import get_session, get_database_path
from .models import RunHistory, Surgery, PharmacyRecord, CorrelationRecord, DeviationRecord


class DataManager:
    """数据管理器 - 负责运行历史、数据指纹和回滚操作"""

    def __init__(self, session=None):
        """
        初始化数据管理器

        Args:
            session: 可选的数据库 session，如果为 None 则创建新的
        """
        self.session = session

    def _get_session(self):
        """获取数据库 session"""
        if self.session is None:
            self.session = get_session()
        return self.session

    def compute_file_md5(self, filepath: str) -> str:
        """
        计算文件的 MD5 指纹

        Args:
            filepath: 文件路径

        Returns:
            MD5 哈希字符串
        """
        if not os.path.exists(filepath):
            return ""

        md5_hash = hashlib.md5()
        with open(filepath, 'rb') as f:
            # 分块读取，避免大文件内存问题
            for chunk in iter(lambda: f.read(8192), b''):
                md5_hash.update(chunk)
        return md5_hash.hexdigest()

    def record_run(
        self,
        run_id: str,
        his_count: int = 0,
        pharmacy_count: int = 0,
        correlation_count: int = 0,
        deviation_count: int = 0,
        his_file_md5: str = None,
        pharmacy_file_md5: str = None,
        status: str = "success",
        error_message: str = None
    ) -> RunHistory:
        """
        记录一次 pipeline 运行

        Args:
            run_id: 运行 ID（通常为时间戳或 UUID）
            his_count: HIS 手术记录数
            pharmacy_count: 药房发药记录数
            correlation_count: 关联记录数
            deviation_count: 偏差记录数
            his_file_md5: HIS 文件 MD5 指纹
            pharmacy_file_md5: 药房文件 MD5 指纹
            status: 运行状态 (success, partial, failed)
            error_message: 错误信息

        Returns:
            RunHistory 记录
        """
        session = self._get_session()

        run_record = RunHistory(
            run_id=run_id,
            timestamp=datetime.utcnow(),
            his_count=his_count,
            pharmacy_count=pharmacy_count,
            correlation_count=correlation_count,
            deviation_count=deviation_count,
            his_file_md5=his_file_md5,
            pharmacy_file_md5=pharmacy_file_md5,
            status=status,
            error_message=error_message
        )

        session.add(run_record)
        session.commit()

        return run_record

    def get_run_history(self, limit: int = 50) -> List[RunHistory]:
        """
        获取运行历史记录

        Args:
            limit: 返回记录数量限制

        Returns:
            RunHistory 列表（按时间倒序）
        """
        session = self._get_session()
        return (
            session.query(RunHistory)
            .order_by(RunHistory.timestamp.desc())
            .limit(limit)
            .all()
        )

    def get_run_by_id(self, run_id: str) -> Optional[RunHistory]:
        """
        根据 run_id 获取运行记录

        Args:
            run_id: 运行 ID

        Returns:
            RunHistory 或 None
        """
        session = self._get_session()
        return (
            session.query(RunHistory)
            .filter(RunHistory.run_id == run_id)
            .first()
        )

    def cleanup_old_runs(self, days: int = 30) -> int:
        """
        清理旧运行记录

        Args:
            days: 保留天数（删除 days 天之前的记录）

        Returns:
            删除的记录数
        """
        session = self._get_session()
        cutoff_date = datetime.utcnow() - timedelta(days=days)

        old_runs = (
            session.query(RunHistory)
            .filter(RunHistory.timestamp < cutoff_date)
            .all()
        )

        count = len(old_runs)
        for run in old_runs:
            session.delete(run)

        session.commit()
        return count

    def get_data_stats(self) -> Dict[str, int]:
        """
        获取当前数据库中的数据统计

        Returns:
            统计数据字典
        """
        session = self._get_session()
        return {
            "surgeries": session.query(Surgery).count(),
            "pharmacy_records": session.query(PharmacyRecord).count(),
            "correlations": session.query(CorrelationRecord).count(),
            "deviations": session.query(DeviationRecord).count(),
            "run_history": session.query(RunHistory).count(),
        }

    def clear_all_data(self, keep_run_history: bool = True) -> Dict[str, int]:
        """
        清空所有数据（用于回滚前的准备工作）

        Args:
            keep_run_history: 是否保留运行历史

        Returns:
            被删除的各表记录数
        """
        session = self._get_session()

        counts = {}

        # 统计并删除
        counts["deviations"] = session.query(DeviationRecord).delete()
        counts["correlations"] = session.query(CorrelationRecord).delete()
        counts["pharmacy_records"] = session.query(PharmacyRecord).delete()
        counts["surgeries"] = session.query(Surgery).delete()

        if not keep_run_history:
            counts["run_history"] = session.query(RunHistory).delete()

        session.commit()
        return counts

    def restore_from_run(self, run_id: str) -> bool:
        """
        从历史运行恢复数据（回滚到特定运行版本）

        Note: 这是一个简化实现，实际生产环境可能需要更复杂的版本控制

        Args:
            run_id: 要恢复的运行 ID

        Returns:
            是否成功
        """
        run_record = self.get_run_by_id(run_id)
        if not run_record:
            return False

        # 清理当前数据（保留运行历史）
        self.clear_all_data(keep_run_history=True)

        # 重新运行 pipeline 的逻辑应该由调用者提供
        # 这里只是标记回滚点
        return True

    def export_run_info(self, run_id: str, output_path: str = None) -> Dict[str, Any]:
        """
        导出一键运行信息的 JSON（用于复现）

        Args:
            run_id: 运行 ID
            output_path: 可选的输出文件路径

        Returns:
            运行信息字典
        """
        run_record = self.get_run_by_id(run_id)
        if not run_record:
            return {}

        info = {
            "run_id": run_record.run_id,
            "timestamp": run_record.timestamp.isoformat(),
            "his_count": run_record.his_count,
            "pharmacy_count": run_record.pharmacy_count,
            "correlation_count": run_record.correlation_count,
            "deviation_count": run_record.deviation_count,
            "his_file_md5": run_record.his_file_md5,
            "pharmacy_file_md5": run_record.pharmacy_file_md5,
            "status": run_record.status,
            "error_message": run_record.error_message,
        }

        if output_path:
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(info, f, ensure_ascii=False, indent=2)

        return info


def record_pipeline_run(
    his_file: str = None,
    pharmacy_file: str = None,
    his_count: int = 0,
    pharmacy_count: int = 0,
    correlation_count: int = 0,
    deviation_count: int = 0,
    status: str = "success",
    error_message: str = None
) -> RunHistory:
    """
    便捷函数：记录 pipeline 运行

    Args:
        his_file: HIS 文件路径
        pharmacy_file: 药房文件路径
        his_count: HIS 记录数
        pharmacy_count: 药房记录数
        correlation_count: 关联记录数
        deviation_count: 偏差记录数
        status: 运行状态
        error_message: 错误信息

    Returns:
        RunHistory 记录
    """
    manager = DataManager()

    # 计算文件 MD5
    his_md5 = manager.compute_file_md5(his_file) if his_file else None
    pharmacy_md5 = manager.compute_file_md5(pharmacy_file) if pharmacy_file else None

    # 生成 run_id
    run_id = f"run_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"

    return manager.record_run(
        run_id=run_id,
        his_count=his_count,
        pharmacy_count=pharmacy_count,
        correlation_count=correlation_count,
        deviation_count=deviation_count,
        his_file_md5=his_md5,
        pharmacy_file_md5=pharmacy_md5,
        status=status,
        error_message=error_message
    )


if __name__ == '__main__':
    # 测试数据管理器
    print("测试数据管理器...")

    manager = DataManager()
    stats = manager.get_data_stats()
    print(f"当前数据统计: {stats}")

    # 获取运行历史
    history = manager.get_run_history(limit=10)
    print(f"运行历史记录数: {len(history)}")
    for run in history:
        print(f"  - {run.run_id}: {run.timestamp}, status={run.status}")