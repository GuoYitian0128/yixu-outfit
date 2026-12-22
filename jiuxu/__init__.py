# -*- coding: utf-8 -*-
"""衣序智能穿搭推荐算法 V4.0

四项核心能力：
1. 文字需求推荐（text_recommend）
2. 图片上传识别（vision）
3. 基于已有服装的互补单品推荐（complementary）
4. 基于已有服装的完整穿搭方案推荐（outfit）
"""

from .config import ALGORITHM_VERSION

__all__ = ["ALGORITHM_VERSION"]