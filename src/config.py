"""
配置文件管理模块 - 管理数据源路径、LLM API密钥、偏差阈值等配置
支持 config.yaml 文件读取和环境变量覆盖，优先级：env > config.yaml > defaults
"""
import os
import copy
from pathlib import Path
from typing import Any, Dict, Optional, List
from dataclasses import dataclass, field, asdict


# ============================================================================
# 配置数据类
# ============================================================================

@dataclass
class DataSourcesConfig:
    """数据源配置"""
    his_path: str = "data/his_surgeries.csv"
    pharmacy_path: str = "data/pharmacy_records.csv"
    data_dir: str = "data"


@dataclass
class DatabaseConfig:
    """数据库配置"""
    path: str = "antibiotic_timing_advisor.db"
    connection_url: str = ""  # PostgreSQL 连接字符串（优先级高于 path）
    echo: bool = False  # 是否打印 SQL 语句


@dataclass
class LLMConfig:
    """LLM 配置"""
    api_key: str = ""  # 优先使用 OPENAI_API_KEY
    api_key_anthropic: str = ""  # ANTHROPIC_API_KEY
    model: str = "gpt-4o-mini"
    temperature: float = 0.7
    max_tokens: int = 300


@dataclass
class ThresholdsConfig:
    """偏差阈值配置"""
    early_minutes: int = 30   # 过早阈值（分钟），<此值=过早
    late_minutes: int = 60    # 过晚阈值（分钟），>此值=过晚
    time_window_hours: int = 2  # 关联时间窗口（小时）


@dataclass
class LoggingConfig:
    """日志配置"""
    level: str = "INFO"  # DEBUG, INFO, WARNING, ERROR
    log_dir: str = "logs"
    max_bytes: int = 10 * 1024 * 1024  # 10MB
    backup_count: int = 5


@dataclass
class Config:
    """全局配置类"""
    data_sources: DataSourcesConfig = field(default_factory=DataSourcesConfig)
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    thresholds: ThresholdsConfig = field(default_factory=ThresholdsConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)

    # 内部状态
    _config_file_path: Optional[str] = field(default=None, repr=False)
    _loaded: bool = field(default=False, repr=False)


# ============================================================================
# 默认配置
# ============================================================================

def _get_default_config() -> Config:
    """获取默认配置"""
    return Config()


# ============================================================================
# Config 类的实现
# ============================================================================

class ConfigManager:
    """
    配置管理器

    支持：
    - 从 config.yaml 读取配置
    - 环境变量覆盖（优先级最高）
    - 配置验证
    - 配置持久化
    """

    # 环境变量前缀
    ENV_PREFIX = "ATA_"

    # 环境变量映射
    ENV_MAPPING = {
        # data_sources
        "ATA_DATA_SOURCES_HIS_PATH": ("data_sources", "his_path"),
        "ATA_DATA_SOURCES_PHARMACY_PATH": ("data_sources", "pharmacy_path"),
        "ATA_DATA_SOURCES_DATA_DIR": ("data_sources", "data_dir"),
        # database
        "ATA_DATABASE_PATH": ("database", "path"),
        "ATA_DATABASE_CONNECTION_URL": ("database", "connection_url"),
        "ATA_DATABASE_ECHO": ("database", "echo"),
        # llm
        "ATA_LLM_API_KEY": ("llm", "api_key"),
        "ATA_LLM_API_KEY_ANTHROPIC": ("llm", "api_key_anthropic"),
        "ATA_LLM_MODEL": ("llm", "model"),
        "ATA_LLM_TEMPERATURE": ("llm", "temperature"),
        "ATA_LLM_MAX_TOKENS": ("llm", "max_tokens"),
        # thresholds
        "ATA_THRESHOLDS_EARLY_MINUTES": ("thresholds", "early_minutes"),
        "ATA_THRESHOLDS_LATE_MINUTES": ("thresholds", "late_minutes"),
        "ATA_THRESHOLDS_TIME_WINDOW_HOURS": ("thresholds", "time_window_hours"),
        # logging
        "ATA_LOGGING_LEVEL": ("logging", "level"),
        "ATA_LOGGING_LOG_DIR": ("logging", "log_dir"),
    }

    def __init__(self, config_file: Optional[str] = None, project_root: Optional[str] = None):
        """
        初始化配置管理器

        Args:
            config_file: 配置文件路径（默认使用 project_root/config.yaml）
            project_root: 项目根目录（默认自动检测）
        """
        self._config = _get_default_config()

        if project_root is None:
            # 自动检测项目根目录
            project_root = self._detect_project_root()

        self._project_root = Path(project_root).resolve()
        self._config._config_file_path = str(self._project_root / 'config.yaml')

        if config_file:
            self._config._config_file_path = config_file
        else:
            self._config._config_file_path = str(self._project_root / 'config.yaml')

        self._loaded = False

    def _detect_project_root(self) -> str:
        """自动检测项目根目录"""
        # 尝试多种方式检测项目根目录
        current = Path(__file__).resolve()

        # 方式1：从 src/config.py 向上两级
        if current.parent.name == 'src':
            return str(current.parent.parent)
        # 方式2：从项目根目录运行
        if (current.parent / 'config.yaml').exists():
            return str(current.parent)
        # 方式3：查找包含 config.yaml 的目录
        for parent in current.parents:
            if (parent / 'config.yaml').exists() or (parent / 'cli.py').exists():
                return str(parent)
            if parent.parent is None:
                break

        # 默认返回当前工作目录
        return os.getcwd()

    def load(self, validate: bool = True) -> 'ConfigManager':
        """
        加载配置

        加载顺序（优先级从低到高）：
        1. 默认值
        2. config.yaml 文件
        3. 环境变量

        Args:
            validate: 是否验证配置

        Returns:
            self
        """
        if self._loaded:
            return self

        # Step 1: 加载默认值（保留配置文件路径）
        old_config_file_path = self._config._config_file_path
        self._config = _get_default_config()
        if old_config_file_path:
            self._config._config_file_path = old_config_file_path

        # Step 2: 加载 config.yaml 文件
        config_file = Path(self._config._config_file_path)
        if config_file.exists():
            self._load_from_yaml(config_file)

        # Step 3: 环境变量覆盖
        self._apply_env_overrides()

        # Step 4: 路径转换（相对路径转为绝对路径）
        self._resolve_paths()

        # Step 5: 验证
        if validate:
            self.validate()

        self._loaded = True
        return self

    def _load_from_yaml(self, config_file: Path) -> None:
        """从 YAML 文件加载配置"""
        try:
            import yaml
            with open(config_file, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f) or {}

            # 解析 data_sources
            if 'data_sources' in data:
                ds = data['data_sources']
                if isinstance(ds, dict):
                    for key in ['his_path', 'pharmacy_path', 'data_dir']:
                        if key in ds:
                            setattr(self._config.data_sources, key, str(ds[key]))

            # 解析 database
            if 'database' in data:
                db = data['database']
                if isinstance(db, dict):
                    for key in ['path', 'connection_url', 'echo']:
                        if key in db:
                            value = db[key]
                            if key == 'echo':
                                value = bool(value)
                            setattr(self._config.database, key, value)

            # 解析 llm
            if 'llm' in data:
                llm = data['llm']
                if isinstance(llm, dict):
                    for key in ['api_key', 'api_key_anthropic', 'model', 'temperature', 'max_tokens']:
                        if key in llm:
                            value = llm[key]
                            if key in ('temperature',):
                                value = float(value)
                            elif key in ('max_tokens',):
                                value = int(value)
                            setattr(self._config.llm, key, value)

            # 解析 thresholds
            if 'thresholds' in data:
                th = data['thresholds']
                if isinstance(th, dict):
                    for key in ['early_minutes', 'late_minutes', 'time_window_hours']:
                        if key in th:
                            setattr(self._config.thresholds, key, int(th[key]))

            # 解析 logging
            if 'logging' in data:
                lg = data['logging']
                if isinstance(lg, dict):
                    for key in ['level', 'log_dir', 'max_bytes', 'backup_count']:
                        if key in lg:
                            value = lg[key]
                            if key in ('max_bytes', 'backup_count'):
                                value = int(value)
                            setattr(self._config.logging, key, value)

        except Exception as e:
            import warnings
            warnings.warn(f"加载配置文件失败: {e}，使用默认配置")

    def _apply_env_overrides(self) -> None:
        """应用环境变量覆盖"""
        for env_key, (section, key) in self.ENV_MAPPING.items():
            value = os.environ.get(env_key)
            if value is None:
                continue

            # 尝试自动类型转换
            if key in ('echo',):
                value = str(value).lower() in ('true', '1', 'yes', 'on')
            elif key in ('early_minutes', 'late_minutes', 'time_window_hours', 'max_tokens', 'backup_count'):
                value = int(value)
            elif key in ('temperature',):
                value = float(value)
            elif key in ('max_bytes',):
                value = int(value)

            # 应用到配置
            section_obj = getattr(self._config, section)
            setattr(section_obj, key, value)

        # 特殊处理：OPENAI_API_KEY 和 ANTHROPIC_API_KEY
        if "OPENAI_API_KEY" in os.environ:
            self._config.llm.api_key = os.environ["OPENAI_API_KEY"]
        if "ANTHROPIC_API_KEY" in os.environ:
            self._config.llm.api_key_anthropic = os.environ["ANTHROPIC_API_KEY"]
        if "MODEL_NAME" in os.environ:
            self._config.llm.model = os.environ["MODEL_NAME"]

        # 特殊处理：DATABASE_URL（PostgreSQL 连接字符串）
        if "DATABASE_URL" in os.environ:
            self._config.database.connection_url = os.environ["DATABASE_URL"]

    def _resolve_paths(self) -> None:
        """将相对路径转换为绝对路径（基于项目根目录）"""
        # data_sources 路径
        for key in ['his_path', 'pharmacy_path', 'data_dir']:
            value = getattr(self._config.data_sources, key)
            if value and not Path(value).is_absolute():
                resolved = self._project_root / value
                setattr(self._config.data_sources, key, str(resolved))

        # database 路径
        db_path = self._config.database.path
        if db_path and not Path(db_path).is_absolute():
            resolved = self._project_root / db_path
            self._config.database.path = str(resolved)

        # log 目录
        log_dir = self._config.logging.log_dir
        if log_dir and not Path(log_dir).is_absolute():
            resolved = self._project_root / log_dir
            self._config.logging.log_dir = str(resolved)

    def validate(self) -> None:
        """
        验证配置

        Raises:
            ValueError: 配置验证失败
        """
        errors = []

        # 验证 thresholds
        if self._config.thresholds.early_minutes <= 0:
            errors.append("thresholds.early_minutes 必须大于 0")
        if self._config.thresholds.late_minutes <= self._config.thresholds.early_minutes:
            errors.append("thresholds.late_minutes 必须大于 thresholds.early_minutes")
        if self._config.thresholds.time_window_hours <= 0:
            errors.append("thresholds.time_window_hours 必须大于 0")

        # 验证 LLM 配置
        if self._config.llm.temperature < 0 or self._config.llm.temperature > 2:
            errors.append("llm.temperature 必须在 0-2 之间")
        if self._config.llm.max_tokens <= 0:
            errors.append("llm.max_tokens 必须大于 0")

        # 验证 logging 配置
        valid_levels = ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']
        if self._config.logging.level.upper() not in valid_levels:
            errors.append(f"logging.level 必须是 {valid_levels} 之一")

        if errors:
            raise ValueError("配置验证失败:\n" + "\n".join(f"  - {e}" for e in errors))

    def get_config(self) -> Config:
        """获取配置对象"""
        if not self._loaded:
            self.load()
        return self._config

    def save(self, config_file: Optional[str] = None) -> None:
        """
        保存配置到文件

        Args:
            config_file: 配置文件路径（默认使用当前配置路径）
        """
        if config_file is None:
            config_file = self._config._config_file_path

        config_file = Path(config_file)
        config_file.parent.mkdir(parents=True, exist_ok=True)

        # 转换为字典（排除内部字段）
        data = {
            'data_sources': asdict(self._config.data_sources),
            'database': asdict(self._config.database),
            'llm': asdict(self._config.llm),
            'thresholds': asdict(self._config.thresholds),
            'logging': asdict(self._config.logging),
        }

        import yaml
        with open(config_file, 'w', encoding='utf-8') as f:
            yaml.dump(data, f, allow_unicode=True, default_flow_style=False, sort_keys=False)

    def get(self, key_path: str, default: Any = None) -> Any:
        """
        获取配置值（支持点号路径）

        Args:
            key_path: 配置路径，如 "data_sources.his_path"、"thresholds.early_minutes"
            default: 默认值

        Returns:
            配置值或默认值
        """
        if not self._loaded:
            self.load()

        parts = key_path.split('.')
        if not parts:
            return default

        # 导航到配置节
        section_name = parts[0]
        if not hasattr(self._config, section_name):
            return default

        section = getattr(self._config, section_name)

        # 导航到最终键
        for part in parts[1:]:
            if not hasattr(section, part):
                return default
            section = getattr(section, part)

        return section

    def set(self, key_path: str, value: Any) -> None:
        """
        设置配置值（支持点号路径）

        Args:
            key_path: 配置路径，如 "data_sources.his_path"
            value: 配置值
        """
        if not self._loaded:
            self.load()

        parts = key_path.split('.')
        if len(parts) < 2:
            raise ValueError(f"无效的配置路径: {key_path}，需要 section.key 格式")

        section_name = parts[0]
        if not hasattr(self._config, section_name):
            raise ValueError(f"未知的配置节: {section_name}")

        section = getattr(self._config, section_name)
        key = parts[1]

        if not hasattr(section, key):
            raise ValueError(f"未知的配置键: {key_path}")

        setattr(section, key, value)

    def reset(self) -> None:
        """重置配置为默认值"""
        self._config = _get_default_config()
        self._config._config_file_path = str(self._project_root / 'config.yaml')
        self._loaded = False

    @property
    def project_root(self) -> Path:
        """获取项目根目录"""
        return self._project_root

    def to_dict(self) -> Dict[str, Any]:
        """将配置转换为字典"""
        if not self._loaded:
            self.load()

        return {
            'data_sources': asdict(self._config.data_sources),
            'database': asdict(self._config.database),
            'llm': asdict(self._config.llm),
            'thresholds': asdict(self._config.thresholds),
            'logging': asdict(self._config.logging),
        }

    def __repr__(self) -> str:
        return f"ConfigManager(project_root={self._project_root}, loaded={self._loaded})"


# ============================================================================
# 全局配置管理器实例（延迟初始化）
# ============================================================================

_global_config_manager: Optional[ConfigManager] = None


def get_config_manager(project_root: Optional[str] = None) -> ConfigManager:
    """
    获取全局配置管理器实例

    Args:
        project_root: 项目根目录（仅首次调用时有效）

    Returns:
        ConfigManager 实例
    """
    global _global_config_manager
    if _global_config_manager is None:
        _global_config_manager = ConfigManager(project_root=project_root)
    return _global_config_manager


def load_config(project_root: Optional[str] = None) -> Config:
    """
    便捷函数：加载并返回配置

    Args:
        project_root: 项目根目录

    Returns:
        Config 对象
    """
    manager = get_config_manager(project_root)
    return manager.load().get_config()


# ============================================================================
# CLI 友好的配置访问
# ============================================================================

class LazyConfig:
    """
    延迟加载的配置访问类

    用于在 CLI 中方便地访问配置，延迟到实际使用时才加载。
    """

    def __init__(self, config_manager: Optional[ConfigManager] = None):
        self._manager = config_manager

    @property
    def manager(self) -> ConfigManager:
        if self._manager is None:
            self._manager = get_config_manager()
            self._manager.load()
        return self._manager

    @property
    def config(self) -> Config:
        return self.manager.get_config()

    # data_sources 代理
    @property
    def his_path(self) -> str:
        return self.config.data_sources.his_path

    @property
    def pharmacy_path(self) -> str:
        return self.config.data_sources.pharmacy_path

    @property
    def data_dir(self) -> str:
        return self.config.data_sources.data_dir

    # database 代理
    @property
    def db_path(self) -> str:
        return self.config.database.path

    # thresholds 代理
    @property
    def early_minutes(self) -> int:
        return self.config.thresholds.early_minutes

    @property
    def late_minutes(self) -> int:
        return self.config.thresholds.late_minutes

    @property
    def time_window_hours(self) -> int:
        return self.config.thresholds.time_window_hours

    # llm 代理
    @property
    def openai_api_key(self) -> str:
        return self.config.llm.api_key

    @property
    def anthropic_api_key(self) -> str:
        return self.config.llm.api_key_anthropic

    @property
    def llm_model(self) -> str:
        return self.config.llm.model

    # logging 代理
    @property
    def log_level(self) -> str:
        return self.config.logging.level

    @property
    def log_dir(self) -> str:
        return self.config.logging.log_dir


# 全局延迟配置实例
_lazy_config: Optional[LazyConfig] = None


def lazy_config() -> LazyConfig:
    """获取延迟配置访问实例"""
    global _lazy_config
    if _lazy_config is None:
        _lazy_config = LazyConfig()
    return _lazy_config


# ============================================================================
# 主函数入口
# ============================================================================

if __name__ == '__main__':
    # 测试配置加载
    import sys

    print("测试配置加载...")

    manager = ConfigManager()
    try:
        config = manager.load().get_config()
        print(f"项目根目录: {manager.project_root}")
        print(f"\n当前配置:")
        print(f"  数据源HIS: {config.data_sources.his_path}")
        print(f"  数据源药房: {config.data_sources.pharmacy_path}")
        print(f"  数据库路径: {config.database.path}")
        print(f"  过早阈值: {config.thresholds.early_minutes} 分钟")
        print(f"  过晚阈值: {config.thresholds.late_minutes} 分钟")
        print(f"  关联时间窗口: {config.thresholds.time_window_hours} 小时")
        print(f"  LLM模型: {config.llm.model}")
        print(f"  日志级别: {config.logging.level}")

        # 测试环境变量覆盖
        print("\n测试环境变量覆盖...")
        import os
        os.environ["ATA_THRESHOLDS_EARLY_MINUTES"] = "45"
        manager2 = ConfigManager()
        config2 = manager2.load().get_config()
        print(f"  过早阈值（应被覆盖为45）: {config2.thresholds.early_minutes} 分钟")

    except Exception as e:
        print(f"错误: {e}")
        sys.exit(1)