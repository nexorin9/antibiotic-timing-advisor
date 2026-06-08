#!/usr/bin/env python3
"""
测试数据集生成工具
生成模拟的 HIS 手术数据和药房发药数据，用于测试围手术期抗生素给药时机分析系统
"""
import csv
import os
import random
from datetime import datetime, timedelta
from typing import List, Dict, Tuple, Optional
import argparse

# 科室列表
DEPARTMENTS = ['骨科', '心外科', '普外科', '泌尿外科']

# 手术类型映射
SURGERY_TYPES = {
    '骨科': ['髋关节置换', '膝关节镜', '脊柱手术', '骨折内固定', '关节融合'],
    '心外科': ['心脏搭桥', '瓣膜置换', '先天性心脏病手术', '主动脉夹层手术'],
    '普外科': ['腹腔镜胆囊切除', '甲状腺切除', '阑尾切除', '胃癌根治', '结肠癌根治', '疝气修补'],
    '泌尿外科': ['经尿道前列腺电切', '肾结石碎石', '膀胱肿瘤电切', '输尿管镜取石', '肾切除']
}

# 主刀医生列表
SURGEONS = {
    '骨科': ['张主任', '陈主任', '林主任', '刘主任'],
    '心外科': ['李主任', '孙主任', '赵主任', '王主任'],
    '普外科': ['王主任', '周主任', '吴主任', '郑主任'],
    '泌尿外科': ['刘主任', '徐主任', '马主任', '姜主任']
}

# 预防性抗生素列表
ANTIBIOTICS = ['头孢唑林钠', '头孢呋辛钠', '头孢西丁', '头孢美唑', '头孢噻肟', '头孢曲松']

# 抗生素剂量
ANTIBIOTIC_DOSES = {
    '头孢唑林钠': '1g',
    '头孢呋辛钠': '1.5g',
    '头孢西丁': '2g',
    '头孢美唑': '1g',
    '头孢噻肟': '2g',
    '头孢曲松': '1g'
}

# 病房映射
WARD_MAP = {
    '骨科': '骨科病房',
    '心外科': '心外ICU',
    '普外科': '普外病房',
    '泌尿外科': '泌尿外科病房'
}

# 偏差分布：70%合规，15%过晚，10%过早，5%未给药
DEVIATION_DISTRIBUTION = {
    'compliant': 0.70,
    'early': 0.10,
    'late': 0.15,
    'not_given': 0.05
}

# 手术类型分层偏差分布（覆盖基础分布的偏置）
# 心脏手术：手术时长>4h比例高 → 补种率高（过晚偏差偏高）
# 普外科：提前给药比例高（过早偏差偏高）
SURGERY_TYPE_DEVIATION_BIAS = {
    '心外科': {'compliant': -0.10, 'early': -0.02, 'late': 0.12, 'not_given': 0.0},
    '普外科': {'compliant': -0.05, 'early': 0.08, 'late': -0.02, 'not_given': -0.01},
    '骨科': {'compliant': 0.02, 'early': -0.01, 'late': 0.0, 'not_given': -0.01},
    '泌尿外科': {'compliant': 0.0, 'early': 0.0, 'late': 0.0, 'not_given': 0.0}
}

# 工作日 vs 周末偏差模式差异
WEEKDAY_BIAS = {
    'compliant': 0.03,
    'early': 0.02,
    'late': -0.03,
    'not_given': -0.02
}

# 偏差参数（分钟）
COMPLIANT_WINDOW_MIN = 30
COMPLIANT_WINDOW_MAX = 60
EARLY_THRESHOLD = 30
LATE_THRESHOLD = 60

# 手术准备时间（分钟）
DEFAULT_PREP_MINUTES = 45

# 心脏手术额外补种概率（手术超过4小时后需追加给药）
CARDIAC_LONG_SURGERY_HOURS = 4
CARDIAC_REDOSE_PROBABILITY = 0.65


class MockDataGenerator:
    """模拟数据生成器"""

    def __init__(self, random_seed: Optional[int] = None):
        """
        初始化生成器

        Args:
            random_seed: 随机种子，用于复现
        """
        if random_seed is not None:
            random.seed(random_seed)

        self.base_date = datetime(2024, 6, 1)

    def generate_surgery_id(self, index: int, date: datetime) -> str:
        """生成手术ID"""
        date_str = date.strftime('%Y%m%d')
        return f"S{date_str}{index:03d}"

    def generate_patient_id(self, index: int) -> str:
        """生成患者ID"""
        return f"P{index:05d}"

    def is_weekend(self, date: datetime) -> bool:
        """判断是否为周末"""
        return date.weekday() >= 5

    def select_deviation_type(self, dept: str = None, date: datetime = None) -> str:
        """
        根据分布选择偏差类型（支持手术类型和工作日/周末偏置）

        Args:
            dept: 科室，用于手术类型偏置
            date: 日期，用于工作日/周末偏置
        """
        # 计算基础分布
        base_dist = DEVIATION_DISTRIBUTION.copy()

        # 应用手术类型偏置
        if dept and dept in SURGERY_TYPE_DEVIATION_BIAS:
            bias = SURGERY_TYPE_DEVIATION_BIAS[dept]
            for key in base_dist:
                base_dist[key] += bias.get(key, 0)
                base_dist[key] = max(0, base_dist[key])  # 不允许负数

        # 应用工作日/周末偏置
        if date:
            if self.is_weekend(date):
                bias = WEEKDAY_BIAS
                for key in base_dist:
                    base_dist[key] += bias.get(key, 0)
                    base_dist[key] = max(0, base_dist[key])

        # 归一化
        total = sum(base_dist.values())
        if total == 0:
            return 'compliant'

        # 根据归一化后的分布选择
        r = random.random() * total
        cumulative = 0.0
        for dev_type, prob in base_dist.items():
            cumulative += prob
            if r < cumulative:
                return dev_type
        return 'compliant'

    def get_surgery_duration_hours(self, surgery_type: str) -> float:
        """
        获取手术预计时长（小时）
        心脏手术平均时长较长
        """
        if surgery_type in ['心脏搭桥', '瓣膜置换', '先天性心脏病手术', '主动脉夹层手术']:
            return random.choice([3.5, 4.0, 4.5, 5.0, 5.5, 6.0])
        elif surgery_type in ['髋关节置换', '脊柱手术', '胃癌根治', '结肠癌根治']:
            return random.choice([1.5, 2.0, 2.5, 3.0])
        elif surgery_type in ['膝关节镜', '腹腔镜胆囊切除', '甲状腺切除', '阑尾切除', '疝气修补']:
            return random.choice([0.5, 1.0, 1.5])
        elif surgery_type in ['经尿道前列腺电切', '肾结石碎石', '膀胱肿瘤电切', '输尿管镜取石']:
            return random.choice([0.5, 1.0, 1.5])
        else:
            return random.choice([1.0, 1.5, 2.0])

    def should_require_redose(self, surgery_type: str, duration_hours: float) -> bool:
        """
        判断是否需要补种（心脏手术时长超过4小时需追加给药）
        """
        if surgery_type in ['心脏搭桥', '瓣膜置换', '先天性心脏病手术', '主动脉夹层手术']:
            return duration_hours > CARDIAC_LONG_SURGERY_HOURS and random.random() < CARDIAC_REDOSE_PROBABILITY
        return False

    def generate_compliant_timing(self, incision_time: datetime) -> datetime:
        """生成合规给药时间（切皮前30-60分钟）"""
        diff_minutes = random.randint(COMPLIANT_WINDOW_MIN, COMPLIANT_WINDOW_MAX)
        return incision_time - timedelta(minutes=diff_minutes)

    def generate_early_timing(self, incision_time: datetime) -> datetime:
        """生成过早给药时间（切皮前<30分钟）"""
        diff_minutes = random.randint(5, EARLY_THRESHOLD - 1)
        return incision_time - timedelta(minutes=diff_minutes)

    def generate_late_timing(self, incision_time: datetime) -> Tuple[datetime, bool]:
        """
        生成过晚给药时间（切皮后，或切皮前>60分钟）
        返回(给药时间, 是否切皮后给药)
        """
        is_after = random.random() < 0.6  # 60%概率切皮后给药
        if is_after:
            # 切皮后给药
            diff_minutes = random.randint(5, 45)
            return incision_time + timedelta(minutes=diff_minutes), True
        else:
            # 切皮前过晚（>60分钟）
            diff_minutes = random.randint(LATE_THRESHOLD + 1, 120)
            return incision_time - timedelta(minutes=diff_minutes), False

    def generate_surgeries(self, count: int = 100, days: int = 30) -> List[Dict]:
        """
        生成手术记录

        Args:
            count: 手术数量
            days: 时间跨度（天）

        Returns:
            手术记录列表
        """
        surgeries = []
        surgery_index = 1

        # 每天生成约 count/days 台手术
        surgeries_per_day = max(1, count // days)

        for day in range(days):
            current_date = self.base_date + timedelta(days=day)

            # 每天的手术数量有波动（周末略少）
            day_surgeries = surgeries_per_day + random.randint(-2, 3)
            if self.is_weekend(current_date):
                day_surgeries = int(day_surgeries * 0.6)  # 周末减少60%
            day_surgeries = max(0, min(day_surgeries, 15))

            for _ in range(day_surgeries):
                if len(surgeries) >= count:
                    break

                # 选择科室和手术
                dept = random.choice(DEPARTMENTS)
                surgery_type = random.choice(SURGERY_TYPES[dept])
                surgeon = random.choice(SURGEONS[dept])

                # 生成手术时间（在工作时间内，但周末可能不同）
                if self.is_weekend(current_date):
                    hour = random.randint(9, 14)  # 周末手术时间缩短
                else:
                    hour = random.randint(8, 16)
                minute = random.randint(0, 59)
                scheduled_time = current_date.replace(hour=hour, minute=minute)

                # 估算切皮时间
                incision_time = scheduled_time + timedelta(minutes=DEFAULT_PREP_MINUTES)

                # 获取手术预计时长（小时）
                duration_hours = self.get_surgery_duration_hours(surgery_type)

                # 选择偏差类型（传入科室和日期用于偏置）
                deviation_type = self.select_deviation_type(dept, current_date)

                # 判断是否需要补种
                requires_redose = self.should_require_redose(surgery_type, duration_hours)

                patient_id = self.generate_patient_id(len(surgeries) + 1)
                surgery_id = self.generate_surgery_id(surgery_index, scheduled_time)

                surgeries.append({
                    'patient_id': patient_id,
                    'surgery_id': surgery_id,
                    'scheduled_time': scheduled_time,
                    'incision_time': incision_time,
                    'surgeon': surgeon,
                    'dept': dept,
                    'surgery_type': surgery_type,
                    'deviation_type': deviation_type,
                    'duration_hours': duration_hours,
                    'requires_redose': requires_redose
                })

                surgery_index += 1

        return surgeries

    def generate_pharmacy_records(self, surgeries: List[Dict]) -> List[Dict]:
        """
        根据手术记录生成药房发药记录

        Args:
            surgeries: 手术记录列表

        Returns:
            药房发药记录列表
        """
        records = []

        for surgery in surgeries:
            deviation_type = surgery['deviation_type']

            # 未给药的情况不生成发药记录
            if deviation_type == 'not_given':
                continue

            # 选择抗生素
            antibiotic = random.choice(ANTIBIOTICS)
            dose = ANTIBIOTIC_DOSES[antibiotic]
            ward = WARD_MAP[surgery['dept']]

            # 根据偏差类型计算给药时间
            incision_time = surgery['incision_time']

            if deviation_type == 'compliant':
                dispense_time = self.generate_compliant_timing(incision_time)
            elif deviation_type == 'early':
                dispense_time = self.generate_early_timing(incision_time)
            elif deviation_type == 'late':
                dispense_time, _ = self.generate_late_timing(incision_time)
            else:
                continue

            records.append({
                'patient_id': surgery['patient_id'],
                'drug_name': antibiotic,
                'dispense_time': dispense_time,
                'dose': dose,
                'ward': ward
            })

            # 如果需要补种（心脏手术超过4小时），生成额外的发药记录
            if surgery.get('requires_redose', False):
                # 补种时间：手术开始后3-4小时
                redose_time = surgery['scheduled_time'] + timedelta(
                    minutes=random.randint(180, 240)
                )
                records.append({
                    'patient_id': surgery['patient_id'],
                    'drug_name': antibiotic,
                    'dispense_time': redose_time,
                    'dose': dose,
                    'ward': ward,
                    'is_redose': True
                })

        return records

    def write_surgeries_to_csv(self, surgeries: List[Dict], filepath: str):
        """写入手术记录到CSV"""
        with open(filepath, 'w', encoding='utf-8-sig', newline='') as f:
            fieldnames = ['patient_id', 'surgery_id', 'scheduled_time', 'incision_time',
                          'surgeon', 'dept', 'surgery_type']
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()

            for surgery in surgeries:
                writer.writerow({
                    'patient_id': surgery['patient_id'],
                    'surgery_id': surgery['surgery_id'],
                    'scheduled_time': surgery['scheduled_time'].strftime('%Y-%m-%d %H:%M:%S'),
                    'incision_time': surgery['incision_time'].strftime('%Y-%m-%d %H:%M:%S'),
                    'surgeon': surgery['surgeon'],
                    'dept': surgery['dept'],
                    'surgery_type': surgery['surgery_type']
                })

    def write_pharmacy_to_csv(self, records: List[Dict], filepath: str):
        """写入药房记录到CSV"""
        with open(filepath, 'w', encoding='utf-8-sig', newline='') as f:
            fieldnames = ['patient_id', 'drug_name', 'dispense_time', 'dose', 'ward']
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()

            for record in records:
                writer.writerow({
                    'patient_id': record['patient_id'],
                    'drug_name': record['drug_name'],
                    'dispense_time': record['dispense_time'].strftime('%Y-%m-%d %H:%M:%S'),
                    'dose': record['dose'],
                    'ward': record['ward']
                })

    def analyze_distribution(self, surgeries: List[Dict], pharmacy_records: List[Dict]) -> Dict:
        """分析生成的偏差分布"""
        total = len(surgeries)
        pharmacy_patient_ids = set(r['patient_id'] for r in pharmacy_records)

        compliant = 0
        early = 0
        late = 0
        not_given = 0

        for surgery in surgeries:
            dev_type = surgery['deviation_type']
            if dev_type == 'compliant':
                compliant += 1
            elif dev_type == 'early':
                early += 1
            elif dev_type == 'late':
                late += 1
            elif dev_type == 'not_given':
                not_given += 1

        return {
            'total_surgeries': total,
            'total_pharmacy_records': len(pharmacy_records),
            'compliant': {'count': compliant, 'percentage': compliant / total * 100 if total else 0},
            'early': {'count': early, 'percentage': early / total * 100 if total else 0},
            'late': {'count': late, 'percentage': late / total * 100 if total else 0},
            'not_given': {'count': not_given, 'percentage': not_given / total * 100 if total else 0}
        }


def generate_mock_reminder_cards(surgeries: List[Dict], output_dir: str = None) -> List[Dict]:
    """
    生成模拟的 LLM 提醒卡片文本（用于测试展示）

    Args:
        surgeries: 手术记录列表
        output_dir: 输出目录（可选）

    Returns:
        提醒卡片列表
    """
    reminder_cards = []

    deviation_type_labels = {
        'compliant': '合规',
        'early': '过早给药',
        'late': '过晚给药',
        'not_given': '未给药'
    }

    severity_labels = {
        'compliant': '无',
        'early': '轻微',
        'late': '轻微',
        'not_given': '严重'
    }

    templates = {
        'early': [
            "【抗生素给药时机提醒】尊敬的 {surgeon} 医生，患者 {patient_id} 于 {incision_time} 进行 {surgery_type} 手术，给药时间较切皮时间提前超过标准窗口（<30分钟），属于过早给药。建议在今后围手术期管理中注意规范给药时机。",
            "【质控提示】科室：{dept}，主刀：{surgeon}，患者：{patient_id}，手术：{surgery_type}，切皮时间：{incision_time}。本次预防性抗生素给药时机偏早（提前超过30分钟），建议参照《围手术期预防应用抗菌药物管理规范》调整。",
        ],
        'late': [
            "【抗生素给药时机提醒】尊敬的 {surgeon} 医生，患者 {patient_id} 于 {incision_time} 进行 {surgery_type} 手术，给药时间晚于标准窗口（>60分钟或切皮后），属于过晚给药。请注意围手术期抗生素规范使用。",
            "【质控提示】科室：{dept}，主刀：{surgeon}，患者：{patient_id}，手术：{surgery_type}，切皮时间：{incision_time}。本次预防性抗生素给药时机偏晚（超过标准60分钟窗口），建议关注。",
        ],
        'not_given': [
            "【抗生素给药时机提醒】尊敬的 {surgeon} 医生，患者 {patient_id} 于 {incision_time} 进行 {surgery_type} 手术，系统中未查到预防性抗生素给药记录。请确认是否已给药或需要补开医嘱。",
            "【质控提示】科室：{dept}，主刀：{surgeon}，患者：{patient_id}，手术：{surgery_type}，切皮时间：{incision_time}。本次手术未发现预防性抗生素给药记录，根据《围手术期预防应用抗菌药物管理规范》，建议确认是否需要补给。",
        ]
    }

    for surgery in surgeries:
        dev_type = surgery['deviation_type']
        if dev_type == 'compliant':
            continue  # 合规不生成提醒

        template_list = templates.get(dev_type, templates['late'])
        template = random.choice(template_list)

        card_text = template.format(
            surgeon= surgery['surgeon'],
            patient_id= surgery['patient_id'],
            incision_time= surgery['incision_time'].strftime('%Y-%m-%d %H:%M'),
            surgery_type= surgery['surgery_type'],
            dept= surgery['dept']
        )

        card = {
            'surgery_id': surgery['surgery_id'],
            'patient_id': surgery['patient_id'],
            'surgeon': surgery['surgeon'],
            'dept': surgery['dept'],
            'deviation_type': dev_type,
            'deviation_label': deviation_type_labels.get(dev_type, '未知'),
            'severity': severity_labels.get(dev_type, '未知'),
            'card_text': card_text,
            'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }

        reminder_cards.append(card)

    # 如果指定输出目录，写入文件
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)
        cards_path = os.path.join(output_dir, 'mock_reminder_cards.txt')
        with open(cards_path, 'w', encoding='utf-8') as f:
            for card in reminder_cards:
                f.write(f"=== 手术ID: {card['surgery_id']} ===\n")
                f.write(f"患者ID: {card['patient_id']}\n")
                f.write(f"科室: {card['dept']}\n")
                f.write(f"主刀: {card['surgeon']}\n")
                f.write(f"偏差类型: {card['deviation_label']} ({card['severity']})\n")
                f.write(f"提醒内容:\n{card['card_text']}\n")
                f.write(f"生成时间: {card['generated_at']}\n")
                f.write("\n")

        print(f"模拟提醒卡片已写入: {cards_path}")

    return reminder_cards


def main():
    parser = argparse.ArgumentParser(description='生成模拟测试数据')
    parser.add_argument('--count', type=int, default=100, help='手术记录数量（默认100）')
    parser.add_argument('--days', type=int, default=30, help='时间跨度（默认30天）')
    parser.add_argument('--seed', type=int, default=42, help='随机种子（默认42）')
    parser.add_argument('--output-dir', type=str, default=None, help='输出目录')
    parser.add_argument('--include-cards', action='store_true', help='生成模拟LLM提醒卡片')

    args = parser.parse_args()

    # 确定输出目录
    if args.output_dir:
        output_dir = args.output_dir
    else:
        # 默认使用项目 data 目录
        script_dir = os.path.dirname(os.path.abspath(__file__))
        project_dir = os.path.dirname(script_dir)
        output_dir = os.path.join(project_dir, 'data')

    # 确保输出目录存在
    os.makedirs(output_dir, exist_ok=True)

    # 生成数据
    print(f"正在生成 {args.count} 条手术记录，时间跨度 {args.days} 天...")
    generator = MockDataGenerator(random_seed=args.seed)

    surgeries = generator.generate_surgeries(count=args.count, days=args.days)
    pharmacy_records = generator.generate_pharmacy_records(surgeries)

    # 写入文件
    his_path = os.path.join(output_dir, 'mock_his_surgeries.csv')
    pharmacy_path = os.path.join(output_dir, 'mock_pharmacy_records.csv')

    generator.write_surgeries_to_csv(surgeries, his_path)
    generator.write_pharmacy_to_csv(pharmacy_records, pharmacy_path)

    print(f"手术记录已写入: {his_path}")
    print(f"药房记录已写入: {pharmacy_path}")

    # 分析分布
    stats = generator.analyze_distribution(surgeries, pharmacy_records)
    print("\n=== 数据分布统计 ===")
    print(f"总手术数: {stats['total_surgeries']}")
    print(f"总发药记录: {stats['total_pharmacy_records']}")
    print(f"合规: {stats['compliant']['count']} ({stats['compliant']['percentage']:.1f}%)")
    print(f"过早: {stats['early']['count']} ({stats['early']['percentage']:.1f}%)")
    print(f"过晚: {stats['late']['count']} ({stats['late']['percentage']:.1f}%)")
    print(f"未给药: {stats['not_given']['count']} ({stats['not_given']['percentage']:.1f}%)")

    # 生成模拟LLM提醒卡片
    if args.include_cards:
        print("\n正在生成模拟LLM提醒卡片...")
        cards = generate_mock_reminder_cards(surgeries, output_dir)
        print(f"已生成 {len(cards)} 条提醒卡片")
        print(f"卡片示例（第一条）:")
        if cards:
            print(cards[0]['card_text'][:200] + "...")

    print("\n生成完成!")


if __name__ == '__main__':
    main()