"""
转写文本质量过滤
自动识别并丢弃无意义的短视频/垃圾内容
"""
import re

MIN_VALID_LENGTH = 8   # 游戏直播短句多（8字以上就算有效）

# 垃圾内容模式：重复的简短无意义短语
JUNK_PATTERNS = [
    r'快乐就是',
    r'哈哈{2,}',
    r'嘿嘿{2,}',
    r'.+就是当你',
    r'^[嘻哈呵呵]+$',
]

def is_valid_transcript(text: str) -> bool:
    """
    判断转写文本是否有效（不是垃圾内容）
    返回 True = 有效内容，False = 应丢弃
    """
    if not text or not text.strip():
        return False

    text = text.strip()

    # 1. 长度检查
    if len(text) < MIN_VALID_LENGTH:
        return False

    # 2. 重复短句检查（同一短句出现3次以上）
    # 按句号/感叹号/问号分割
    sentences = re.split(r'[。！？.!?]', text)
    sentences = [s.strip() for s in sentences if len(s.strip()) > 2]

    if len(sentences) >= 3:
        # 检查是否有短句重复出现
        from collections import Counter
        short_phrases = [s[:8] for s in sentences if len(s) < 15]
        if short_phrases:
            counts = Counter(short_phrases)
            most_common = counts.most_common(1)
            if most_common and most_common[0][1] >= 3:
                return False

    # 3. 垃圾关键词匹配
    for pattern in JUNK_PATTERNS:
        matches = re.findall(pattern, text)
        if len(matches) >= 3:
            return False

    # 4. 有效中文字符占比
    chinese_chars = len(re.findall(r'[一-鿿]', text))
    total_chars = len(text)
    if total_chars > 0 and chinese_chars / total_chars < 0.3:
        return False

    return True


def clean_directory(directory: str):
    """
    扫描目录下所有txt文件，删除无效的转写文件
    用于定期清理
    """
    from pathlib import Path
    import os

    base = Path(directory)
    if not base.exists():
        return

    for f in base.glob('*.txt'):
        if f.name.startswith('.'):
            continue
        try:
            content = f.read_text(encoding='utf-8')
            # 提取转写文本部分（从 "---" 或 "====" 之后找正文）
            lines = content.strip().split('\n')
            # 找最长的段落作为转写文本
            paragraphs = []
            current = []
            for line in lines:
                if line.strip().startswith(('=', '-')):
                    if current:
                        paragraphs.append(' '.join(current))
                        current = []
                elif line.strip():
                    current.append(line.strip())
            if current:
                paragraphs.append(' '.join(current))

            # 取最长的段落作为正文
            main_text = max(paragraphs, key=len) if paragraphs else ''

            if not is_valid_transcript(main_text):
                os.remove(f)
                print(f'[清理] 已删除无效内容: {f.name}')
        except Exception as e:
            print(f'[清理] 读取失败 {f.name}: {e}')
