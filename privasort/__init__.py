"""privasort —— 用本地视觉模型给敏感文件分类，内容不出本机。"""
from .classifier import classify_file, ping, ClassifyError
from .categories import CATEGORIES, ALLOWED

__all__ = ["classify_file", "ping", "ClassifyError", "CATEGORIES", "ALLOWED"]
__version__ = "0.1.0"
