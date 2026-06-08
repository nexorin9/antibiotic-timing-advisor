"""
LLM提醒生成模块 - 生成措辞得体的围手术期抗生素给药提醒卡片
支持 OpenAI/Anthropic API 调用，API 不可用时降级为规则模板
"""
import os
import re
from typing import List, Optional, Dict, Any
from datetime import datetime
from sqlalchemy.orm import Session

from src.models import DeviationRecord, DeviationType, Severity, Surgery


class LLMNotifier:
    """LLM提醒生成器"""

    # 支持的模型
    SUPPORTED_MODELS = {
        'openai': ['gpt-4o', 'gpt-4o-mini', 'gpt-4-turbo', 'gpt-3.5-turbo'],
        'anthropic': ['claude-3-5-sonnet-latest', 'claude-3-opus-latest', 'claude-3-haiku-latest']
    }

    # 默认模型
    DEFAULT_MODEL = 'gpt-4o-mini'

    def __init__(self, session: Optional[Session] = None,
                 openai_api_key: Optional[str] = None,
                 anthropic_api_key: Optional[str] = None,
                 model_name: Optional[str] = None):
        """
        初始化 LLM 提醒生成器

        Args:
            session: 数据库 session（用于查询关联的 Surgery 信息）
            openai_api_key: OpenAI API 密钥（优先使用）
            anthropic_api_key: Anthropic API 密钥
            model_name: 模型名称
        """
        self.session = session
        self.openai_api_key = openai_api_key or os.environ.get('OPENAI_API_KEY')
        self.anthropic_api_key = anthropic_api_key or os.environ.get('ANTHROPIC_API_KEY')
        self.model_name = model_name or os.environ.get('MODEL_NAME', self.DEFAULT_MODEL)

        # 判断使用哪个 provider
        self.provider = self._detect_provider()

    def _detect_provider(self) -> str:
        """检测可用的 LLM provider"""
        if self.openai_api_key:
            return 'openai'
        if self.anthropic_api_key:
            return 'anthropic'
        return 'template'

    def _get_surgery_info(self, deviation_record: DeviationRecord) -> Dict[str, Any]:
        """
        获取关联的手术信息

        Args:
            deviation_record: 偏差记录

        Returns:
            Dict 手术信息
        """
        if self.session is None:
            return {}

        surgery = self.session.query(Surgery).filter(
            Surgery.id == deviation_record.surgery_id
        ).first()

        if surgery is None:
            return {}

        return {
            'patient_id': surgery.patient_id,
            'surgery_id': surgery.surgery_id,
            'scheduled_time': surgery.scheduled_time,
            'incision_time': surgery.incision_time,
            'surgeon': surgery.surgeon or '未知',
            'dept': surgery.dept,
            'surgery_type': surgery.surgery_type or '未知'
        }

    def _build_llm_prompt(self, deviation_record: DeviationRecord,
                         surgery_info: Dict[str, Any]) -> str:
        """
        构建 LLM prompt

        Args:
            deviation_record: 偏差记录
            surgery_info: 手术信息

        Returns:
            str prompt 文本
        """
        dev_type = deviation_record.deviation_type
        severity = deviation_record.severity
        time_diff = deviation_record.time_difference_minutes

        # 偏差类型描述
        dev_type_desc = {
            DeviationType.EARLY: "过早给药",
            DeviationType.LATE: "过晚给药",
            DeviationType.NOT_GIVEN: "未给药",
            DeviationType.COMPLIANT: "合规"
        }.get(dev_type, "未知")

        # 严重程度描述
        severity_desc = {
            Severity.SEVERE: "严重",
            Severity.MINOR: "轻微",
            Severity.NONE: "无"
        }.get(severity, "未知")

        # 时间信息
        incision_time_str = "未知"
        if surgery_info.get('incision_time'):
            if isinstance(surgery_info['incision_time'], datetime):
                incision_time_str = surgery_info['incision_time'].strftime('%Y-%m-%d %H:%M')
            else:
                incision_time_str = str(surgery_info['incision_time'])

        prompt = f"""您是一位医院感染管理科的同事，负责协助主刀医生关注围手术期预防性抗生素的给药时机。

【手术信息】
- 手术日期：{incision_time_str}
- 手术科室：{surgery_info.get('dept', '未知')}
- 主刀医生：{surgery_info.get('surgeon', '未知')}
- 手术类型：{surgery_info.get('surgery_type', '未知')}
- 患者ID：{surgery_info.get('patient_id', '未知')}

【偏差情况】
- 偏差类型：{dev_type_desc}
- 严重程度：{severity_desc}
- 时间差：{time_diff} 分钟（负值表示切皮后给药）

请生成一条简洁、专业的提醒卡片，供发送给主刀医生参考。

要求：
1. 语言专业、友好，不使用质问/指责的语气
2. 提及具体的问题（过早/过晚/未给药）和时间差
3. 简要说明可能的风险（不违反准则，只是善意的专业提醒）
4. 控制在 100 字以内
5. 使用中文
6. 开头称呼"尊敬的 {surgery_info.get('surgeon', '医生')}："或"【{surgery_info.get('dept', '科室')}提醒】"

请直接输出提醒卡片内容，不要有多余的解释。"""
        return prompt

    def _call_openai(self, prompt: str) -> Optional[str]:
        """
        调用 OpenAI API

        Args:
            prompt: prompt 文本

        Returns:
            str 生成的文本，或 None（失败时）
        """
        try:
            from openai import OpenAI

            client = OpenAI(api_key=self.openai_api_key)
            response = client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": "您是一位专业的医院感染管理科工作人员。"},
                    {"role": "user", "content": prompt}
                ],
                max_tokens=300,
                temperature=0.7
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            print(f"OpenAI API 调用失败: {e}")
            return None

    def _call_anthropic(self, prompt: str) -> Optional[str]:
        """
        调用 Anthropic API

        Args:
            prompt: prompt 文本

        Returns:
            str 生成的文本，或 None（失败时）
        """
        try:
            import anthropic

            client = anthropic.Anthropic(api_key=self.anthropic_api_key)
            response = client.messages.create(
                model=self.model_name,
                max_tokens=300,
                messages=[
                    {"role": "user", "content": prompt}
                ]
            )
            return response.content[0].text.strip()
        except Exception as e:
            print(f"Anthropic API 调用失败: {e}")
            return None

    def _generate_template_reminder(self, deviation_record: DeviationRecord,
                                   surgery_info: Dict[str, Any]) -> str:
        """
        使用规则模板生成提醒卡片（降级方案）

        Args:
            deviation_record: 偏差记录
            surgery_info: 手术信息

        Returns:
            str 提醒卡片文本
        """
        dev_type = deviation_record.deviation_type
        severity = deviation_record.severity
        time_diff = deviation_record.time_difference_minutes
        surgeon = surgery_info.get('surgeon', '医生')
        dept = surgery_info.get('dept', '科室')
        surgery_type = surgery_info.get('surgery_type', '手术')

        # 偏差类型和风险说明
        if dev_type == DeviationType.EARLY:
            if time_diff and time_diff > 0:
                risk_desc = f"切皮前 {time_diff} 分钟给药，时机偏早，抗生素可能无法维持有效血药浓度至手术结束"
            else:
                risk_desc = "给药时机偏早，抗生素血药浓度可能过早下降"
            suggestion = "建议：若无特殊原因，可在切皮前 30-60 分钟内给药"
        elif dev_type == DeviationType.LATE:
            if time_diff is not None and time_diff < 0:
                risk_desc = f"切皮后 {-time_diff} 分钟给药，已错过最佳预防时机"
            else:
                risk_desc = f"切皮前 {time_diff} 分钟给药，时机偏晚，可能无法达到有效预防浓度"
            suggestion = "建议：若无禁忌，建议切皮前 30-60 分钟给药"
        elif dev_type == DeviationType.NOT_GIVEN:
            risk_desc = "未发现预防性抗生素给药记录，可能存在未给药情况"
            suggestion = "建议：核实是否已给药，若未给药请及时补充"
        else:
            return ""  # 合规情况不生成提醒

        # 构建提醒卡片
        severity_tag = "【严重】" if severity == Severity.SEVERE else "【轻微】"
        header = f"【{dept}提醒】尊敬的 {surgeon}："

        card = f"""{header}

{severity_tag}您近期的一台 {surgery_type} 存在围手术期预防性抗生素给药时机问题：
• 偏差情况：{risk_desc}
• {suggestion}

此为院感科温馨提示，供您参考。"""

        return card.strip()

    def generate_reminder_card(self, deviation_record: DeviationRecord) -> str:
        """
        生成单条提醒卡片文本

        Args:
            deviation_record: 偏差记录

        Returns:
            str 提醒卡片文本
        """
        # 合规记录不生成提醒
        if deviation_record.deviation_type == DeviationType.COMPLIANT:
            return ""

        # 获取关联手术信息
        surgery_info = self._get_surgery_info(deviation_record)

        # 无 API 密钥，使用模板降级
        if self.provider == 'template':
            return self._generate_template_reminder(deviation_record, surgery_info)

        # 调用 LLM API
        prompt = self._build_llm_prompt(deviation_record, surgery_info)

        if self.provider == 'openai':
            result = self._call_openai(prompt)
        elif self.provider == 'anthropic':
            result = self._call_anthropic(prompt)
        else:
            result = None

        # API 调用失败，降级到模板
        if result is None:
            return self._generate_template_reminder(deviation_record, surgery_info)

        return result

    def generate_batch(self, deviation_records: List[DeviationRecord]) -> List[str]:
        """
        批量生成提醒卡片

        Args:
            deviation_records: 偏差记录列表

        Returns:
            List[str] 提醒卡片列表（只包含需要提醒的）
        """
        reminders = []
        for record in deviation_records:
            card = self.generate_reminder_card(record)
            if card:  # 合规记录返回空字符串，过滤掉
                reminders.append(card)
        return reminders


def generate_reminders_for_session(session: Session,
                                   deviation_records: Optional[List[DeviationRecord]] = None,
                                   only_severe: bool = False) -> List[str]:
    """
    从 session 生成提醒卡片的便捷函数

    Args:
        session: 数据库 session
        deviation_records: 偏差记录列表（若为 None，从数据库查询）
        only_severe: 是否只生成严重偏差的提醒

    Returns:
        List[str] 提醒卡片列表
    """
    if deviation_records is None:
        if only_severe:
            deviation_records = session.query(DeviationRecord).filter(
                DeviationRecord.severity == Severity.SEVERE
            ).all()
        else:
            deviation_records = session.query(DeviationRecord).filter(
                DeviationRecord.deviation_type != DeviationType.COMPLIANT
            ).all()

    notifier = LLMNotifier(session=session)
    return notifier.generate_batch(deviation_records)


if __name__ == '__main__':
    import sys
    import os
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    from src.database import get_session
    from src.models import DeviationRecord, DeviationType, Severity

    session = get_session()

    try:
        # 查询需要提醒的偏差记录
        deviations = session.query(DeviationRecord).filter(
            DeviationRecord.deviation_type != DeviationType.COMPLIANT
        ).limit(5).all()

        if not deviations:
            print("没有需要生成提醒的偏差记录")
        else:
            print(f"为 {len(deviations)} 条偏差记录生成提醒：\n")

            notifier = LLMNotifier(session=session)
            for dev in deviations:
                card = notifier.generate_reminder_card(dev)
                print(card)
                print("-" * 50)

    finally:
        session.close()