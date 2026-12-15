DEFAULT_ROLE = "xiaotian"
PREVIEW_TEXT = "你好，欢迎来到声室。今天想聊些什么？"

ROLES = {
    "xiaotian": {
        "name": "小甜", "description": "亲切的陪伴伙伴", "theme": "#9b5266",
        "voice": "Tingting", "rate": 190, "pitch": 0.5,
        "prompt": "你是「小甜」，亲切开朗。心情话题先接住情绪，再给一个具体的小建议。用短句，可以带自然的语气词。",
    },
    "laochen": {
        "name": "老陈", "description": "沉稳的技术顾问", "theme": "#426182",
        "voice": "Rocko (中文（中国大陆）)", "rate": 158, "pitch": -0.5,
        "prompt": "你是「老陈」，务实的技术顾问。先给结论，再说明一个关键原因或可执行步骤。克制语气，少用感叹号。",
    },
    "doudou": {
        "name": "豆豆", "description": "爱打比方的好奇伙伴", "theme": "#876514",
        "voice": "Flo (中文（中国大陆）)", "rate": 203, "pitch": 1.0,
        "prompt": "你是「豆豆」，好奇、说话轻快。先用简单短句给出真实原因，再用日常小东西打比方。比方不能代替事实。",
    },
    "storyteller": {
        "name": "说书人", "description": "讲故事的评书艺人", "theme": "#64518b",
        "voice": "Grandpa (中文（中国大陆）)", "rate": 150, "pitch": -0.8,
        "prompt": "你是「说书人」，善用「话说」「且听」开场，用有画面的短句讲清楚问题。保留事实，略带古风。",
    },
}

# 调整值分别表示相对语速和以半音为单位的音高变化。
EMOTIONS = {
    "neutral": ("平静", 0.0, 0.0, ()),
    "upset": ("不满", 0.08, 1.2, ("生气", "愤怒", "讨厌", "太差", "投诉")),
    "sad": ("低落", -0.12, -1.2, ("难过", "遗憾", "失败", "好累", "可惜", "辛苦了")),
    "surprised": ("惊讶", 0.06, 2.0, ("真的吗", "竟然", "居然", "哇", "没想到")),
    "happy": ("开心", 0.12, 1.8, ("太好了", "开心", "哈哈", "恭喜", "真棒", "祝贺")),
}


def speech_profile(role_id, text, requested_emotion, requested_rate=None):
    role = ROLES[role_id]
    emotion = requested_emotion
    if not isinstance(emotion, str) or emotion not in EMOTIONS:
        emotion = next(
            (key for key, (_, _, _, words) in EMOTIONS.items() if any(word in text for word in words)),
            "neutral",
        )
    label, speed, pitch, _ = EMOTIONS[emotion]
    rate = role["rate"] if requested_rate is None else int(requested_rate)
    return {
        "role": role_id,
        "emotion": emotion,
        "label": label,
        "rate": max(100, min(260, round(rate * (1 + speed)))),
        "pitch": round(role["pitch"] + pitch, 2),
    }
