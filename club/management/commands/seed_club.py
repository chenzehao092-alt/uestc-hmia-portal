from datetime import datetime, time, timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from club.models import Entry

DATA = [
    (
        "event",
        "从脑电到意图：脑机接口入门工作坊",
        "bci",
        "eeg",
        "工作坊",
        "学习脑电信号的采集原理，在公开数据上完成一次运动想象分类。",
        "清水河校区 · 研讨室",
        3,
        30,
        "基础概念与电极布局\n公开数据的伪迹识别与可视化\n分组复现与结果交流",
        "欢迎对脑机接口感兴趣的社员，无需实验设备。",
    ),
    (
        "training",
        "ROS 2 移动机器人导航实训",
        "robot",
        "robot",
        "实战培训",
        "从地图构建到路径规划，在仿真环境中完成移动机器人的自主导航。",
        "清水河校区 · 创新实验室",
        6,
        24,
        "第一单元：搭建仿真环境\n第二单元：感知、定位与路径规划\n第三单元：提交可复现实验和导航演示",
        "考核参考：导航任务 50 分，调试记录 30 分，技术报告 20 分。",
    ),
    (
        "event",
        "嵌入式感知与智能硬件开放日",
        "general",
        "lab",
        "开放交流",
        "观察传感器数据如何从开发板进入算法，交流软硬件协同调试经验。",
        "清水河校区 · 硬件工坊",
        9,
        36,
        "传感器演示、采样分析与自由交流。请自带电脑。",
        "面向校内外技术爱好者开放报名。",
    ),
    (
        "training",
        "脑电时频分析与实验复现",
        "bci",
        "eeg",
        "专题课程",
        "使用公开数据比较不同频带特征，并提交可复现的分析记录。",
        "线上研讨室",
        14,
        20,
        "学员提交分析脚本、图表和结论，讲师逐项点评。",
        "以分析报告与可复现性作为结业证据。",
    ),
    (
        "opportunity",
        "脑电信号分析科研助理招募",
        "bci",
        "eeg",
        "科研招募",
        "面向具备 Python 基础的社员，在导师指导下开展公开脑电数据的特征分析。",
        "线上协作 · 每周约 6 小时",
        18,
        3,
        "研究周期八周。参与文献讨论、基线复现和实验记录，交付一份可复现的研究报告。示例机会未对应实际招聘单位。",
        "代码与复现 40%，分析报告 40%，技术交流 20%。本示例未设置津贴。",
    ),
    (
        "opportunity",
        "机器人仿真开发实习",
        "robot",
        "robot",
        "实习机会",
        "参与移动机器人场景构建、导航策略验证与仿真工具开发。",
        "成都 · 混合协作",
        22,
        2,
        "面向具有仿真或工程实践经验的社员。周期六周，每周约八小时。示例机会用于体验申请流程。",
        "仿真演示 40%，调试记录 35%，技术交流 25%。补贴须以正式机会说明为准。",
    ),
    (
        "opportunity",
        "智能车竞赛 · 感知组队员招募",
        "robot",
        "lab",
        "竞赛组队",
        "寻找对机器视觉、嵌入式系统感兴趣的队友，共同完成赛道感知模块。",
        "清水河校区",
        27,
        4,
        "围绕赛道识别、传感器标定和场地调试开展组队协作。",
        "作品与工程经验 60%，可投入时间与协作计划 40%。",
    ),
    (
        "project",
        "桌面机械臂视觉抓取",
        "robot",
        "robot",
        "项目实践",
        "用手眼标定和抓取规划，让桌面机械臂识别并拾取小型物件。",
        "机器人项目组",
        35,
        8,
        "里程碑包括相机标定、目标检测、轨迹规划与演示交付。",
        "感知、控制与系统测试三个分工方向。",
    ),
    (
        "project",
        "运动想象脑电解码基线",
        "bci",
        "eeg",
        "科研复现",
        "搭建公开数据上的分类基线，整理实验配置与评估报告。",
        "脑机接口项目组",
        40,
        8,
        "从数据清洗和频带分析起步，逐步建立可复现的比较实验。",
        "欢迎提交信号处理笔记或程序作品。",
    ),

]


class Command(BaseCommand):
    help = "装入明确标记的演示条目。可重复执行。"

    def handle(self, *args, **kwargs):
        today = timezone.localdate()
        for (
            kind,
            title,
            track,
            image,
            tag,
            summary,
            place,
            days,
            cap,
            body,
            rules,
        ) in DATA:
            at = timezone.make_aware(
                datetime.combine(today + timedelta(days=days), time(14, 30))
            )
            Entry.objects.get_or_create(
                sample=True,
                title=title,
                defaults=dict(
                    kind=kind,
                    track=track,
                    image=image,
                    summary=summary,
                    body=body,
                    place=place,
                    host="人机智能协会 · " + tag,
                    start=at,
                    deadline=at - timedelta(hours=2),
                    capacity=cap,
                    rules=rules,
                    published=True,
                ),
            )
        self.stdout.write("示例条目就绪")
