"""Built-in solar/lunar festival and milestone trigger seeds (idempotent)."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ProactiveGlobalConfig, ProactiveTrigger

DEFAULT_GLOBAL_CONFIG: dict[str, Any] = {
    "id": 1,
    "enabled": True,
    "image_enabled": True,
    "default_weekly_limit": 2,
    "monthly_global_budget_usd": 20.0,
    "monthly_global_budget_cny": 140.0,
    "monthly_user_budget_usd": 1.0,
    "monthly_user_budget_cny": 7.0,
    "max_images_per_tick": 4,
}

DEFAULT_TRIGGERS: list[dict[str, Any]] = [
    {
        "slug": "birthday",
        "name": "用户生日",
        "category": "milestone",
        "trigger_type": "birthday",
        "calendar_rule": {},
        "theme": "birthday_rose",
        "emoji": "🎂",
        "badge_text": "生日彩蛋",
        "send_window_start": "09:00",
        "send_window_end": "12:00",
        "priority": 100,
        "enabled": True,
        "allow_image": True,
        "image_min_tier": "pro",
        "llm_min_tier": "plus",
        "avatar_blend_enabled": True,
        "llm_prompt_hint": "结合用户昵称与近期记忆，写一段温暖真诚但不肉麻的生日祝福，控制在60-110字。",
        "image_prompt_template": (
            "Warm whimsical editorial illustration celebrating a birthday. Preserve the person's recognizable "
            "face, hair, and artistic style from the reference avatar and place them smiling beside a glowing "
            "minimalist cake with warm candles, pastel confetti, soft bokeh lights, cozy studio atmosphere. "
            "Square composition, refined modern illustration, strictly NO text, NO letters, NO watermark."
        ),
        "templates": [
            {"key": "v1", "title": "生日快乐", "body": "{user_name}，生日快乐！愿你新的一岁被温柔和好运围绕，想做的事都能一步步落地。今天对自己好一点。"},
            {"key": "v2", "title": "又长大一岁啦", "body": "偷偷在日历上划好了今天的星标——{user_name}，生日快乐！愿你常怀热爱，也总有随时可以歇脚的地方。"},
            {"key": "v3", "title": "今天的专属彩蛋", "body": "叮！专属祝福送达。{user_name}，生日快乐呀！希望这一年里的小惊喜比烦恼多很多，{assistant_name} 一直陪着你。"},
            {"key": "v4", "title": "吹蜡烛许个愿吧", "body": "{user_name}，今天是属于你的日子。祝你平安顺遂、自由舒展，每个认真许下的心愿都有回响。"},
        ],
    },
    {
        "slug": "spring_festival",
        "name": "春节",
        "category": "festival",
        "trigger_type": "lunar",
        "calendar_rule": {"lunar_month": 1, "lunar_day": 1},
        "theme": "spring_red",
        "emoji": "🧧",
        "badge_text": "新春彩蛋",
        "send_window_start": "09:00",
        "send_window_end": "12:00",
        "priority": 98,
        "enabled": True,
        "allow_image": True,
        "image_min_tier": "pro",
        "llm_min_tier": "plus",
        "avatar_blend_enabled": True,
        "llm_prompt_hint": "结合用户昵称与近期状态写一段有年味、清爽真诚的新春祝福，60-110字，不要老套堆砌成语。",
        "image_prompt_template": (
            "Joyful modern Chinese New Year editorial illustration. Seamlessly integrate the character/person "
            "from the reference avatar, keeping their distinctive features and charm, wearing subtle festive "
            "crimson and gold accents surrounded by glowing red lanterns, blooming plum blossoms, and gentle "
            "golden fireworks over a calm night sky. Refined warm lighting, strictly NO text, NO Chinese characters, NO watermark."
        ),
        "templates": [
            {"key": "v1", "title": "新春快乐", "body": "{user_name}，大年初一快乐！愿你新的一年日子红火、心境清朗，把上一年的疲惫都留在昨天。"},
            {"key": "v2", "title": "新年第一份问候", "body": "过年好呀，{user_name}！祝你今年身体健康、所求皆如愿，忙里有闲，闲里有甜。"},
            {"key": "v3", "title": "万事胜意", "body": "给你送一份新春小彩蛋：{user_name}，新年快乐！愿新岁的每一章都写满自由、好心情和意外之喜。"},
            {"key": "v4", "title": "辞旧迎新", "body": "{user_name}，新年第一天，记得先吃顿好的再慢慢开启新计划。{assistant_name} 祝你新春安康、顺遂自在！"},
        ],
    },
    {
        "slug": "lunar_new_year_eve",
        "name": "除夕",
        "category": "festival",
        "trigger_type": "lunar",
        "calendar_rule": {"lunar_eve": True},
        "theme": "spring_red",
        "emoji": "🎆",
        "badge_text": "除夕彩蛋",
        "send_window_start": "18:30",
        "send_window_end": "21:30",
        "priority": 95,
        "enabled": True,
        "allow_image": True,
        "image_min_tier": "pro",
        "llm_min_tier": "plus",
        "avatar_blend_enabled": True,
        "llm_prompt_hint": "除夕夜的温暖问候，轻声告别过去一年，带一点烟火气与陪伴感，60-110字。",
        "image_prompt_template": (
            "Cozy Chinese New Year's Eve illustration at dusk. Blend the person from the reference avatar "
            "naturally into a warm window-lit dining room glowing with red paper lanterns and distant golden "
            "fireworks reflecting on soft snow outside. Cinematic warm palette, strictly NO text, NO letters, NO watermark."
        ),
        "templates": [
            {"key": "v1", "title": "除夕安康", "body": "{user_name}，除夕快乐！这一年辛苦啦，今晚就把待办和焦虑先放在一边，好好吃顿年夜饭吧。"},
            {"key": "v2", "title": "灯火可亲", "body": "窗外快要亮起烟花啦。{user_name}，谢谢你过去一年的相伴，愿今晚满桌热气腾腾，心中安稳温暖。"},
            {"key": "v3", "title": "今晚不谈工作", "body": "除夕夜的小叮嘱：手机静音一会也没关系，陪陪家人或自己发发呆。{user_name}，守岁快乐！"},
            {"key": "v4", "title": "告别旧岁", "body": "这一年的最后一晚，{assistant_name} 想替你给过去的自己点个赞。{user_name}，除夕平安喜乐！"},
        ],
    },
    {
        "slug": "mid_autumn",
        "name": "中秋节",
        "category": "festival",
        "trigger_type": "lunar",
        "calendar_rule": {"lunar_month": 8, "lunar_day": 15},
        "theme": "mid_autumn_amber",
        "emoji": "🌕",
        "badge_text": "中秋彩蛋",
        "send_window_start": "18:30",
        "send_window_end": "21:30",
        "priority": 90,
        "enabled": True,
        "allow_image": True,
        "image_min_tier": "pro",
        "llm_min_tier": "plus",
        "avatar_blend_enabled": True,
        "llm_prompt_hint": "写一段温柔有月光感的中秋祝福，自然提及赏月/休息/团圆，60-110字。",
        "image_prompt_template": (
            "Poetic Mid-Autumn Festival editorial illustration. Incorporate the character/person from the "
            "reference avatar gracefully gazing at a luminous giant full moon from a quiet terrace adorned "
            "with blooming osmanthus branches, a warm paper rabbit lantern, amber and deep indigo twilight. "
            "Clean refined composition, strictly NO text, NO characters, NO watermark."
        ),
        "templates": [
            {"key": "v1", "title": "中秋快乐", "body": "{user_name}，今晚月色应该很不错。不管你在哪座城市、有没有吃到合口味的月饼，都祝你中秋安康、心里明亮。"},
            {"key": "v2", "title": "寄你一束月光", "body": "叮，中秋彩蛋送达！{user_name}，愿日子像满月一样温柔圆润，想念的人都在不远处。"},
            {"key": "v3", "title": "抬眼看看月亮吧", "body": "{user_name}，今晚别忙太晚，去阳台或窗边看看月亮吧。{assistant_name} 祝你中秋快乐，事事顺心。"},
            {"key": "v4", "title": "桂花与晚风", "body": "秋意渐浓，月色正圆。祝 {user_name} 中秋喜乐，所念皆有回响，手边总有温暖。"},
        ],
    },
    {
        "slug": "new_year_day",
        "name": "元旦",
        "category": "festival",
        "trigger_type": "solar",
        "calendar_rule": {"month": 1, "day": 1},
        "theme": "new_year_champagne",
        "emoji": "✨",
        "badge_text": "元旦彩蛋",
        "send_window_start": "09:00",
        "send_window_end": "12:00",
        "priority": 88,
        "enabled": True,
        "allow_image": True,
        "image_min_tier": "pro",
        "llm_min_tier": "plus",
        "avatar_blend_enabled": True,
        "llm_prompt_hint": "轻松清爽的新年第一天祝福，不灌鸡汤，60-100字。",
        "image_prompt_template": (
            "Fresh minimalist New Year morning illustration. Feature the person from the reference avatar "
            "enjoying golden sunrise light streaming through tall windows, subtle champagne sparkles, warm "
            "ceramic cup, crisp optimistic aesthetic. Strictly NO text, NO numbers, NO watermark."
        ),
        "templates": [
            {"key": "v1", "title": "新年好", "body": "{user_name}，元旦快乐！全新的一页翻开啦，不用急着立满 flag，先舒舒服服迎接新年的第一个早晨吧。"},
            {"key": "v2", "title": "Hello 新的一年", "body": "新年的阳光准时上线～{user_name}，愿今年多一点松弛感、少一点内耗，你想靠近的目标都能慢慢走近。"},
            {"key": "v3", "title": "开年小彩蛋", "body": "{user_name}，元旦快乐！谢谢你又和我一起走过一年，新岁也请多多关照，{assistant_name} 随时待命。"},
            {"key": "v4", "title": "岁首安好", "body": "新的一年，祝 {user_name} 眼里有光、脚下稳当、口袋有底气，每天都有值得记下来的小瞬间。"},
        ],
    },
    {
        "slug": "christmas_eve",
        "name": "平安夜",
        "category": "festival",
        "trigger_type": "solar",
        "calendar_rule": {"month": 12, "day": 24},
        "theme": "christmas_eve_pine",
        "emoji": "🎄",
        "badge_text": "平安夜彩蛋",
        "send_window_start": "18:00",
        "send_window_end": "21:30",
        "priority": 85,
        "enabled": True,
        "allow_image": True,
        "image_min_tier": "pro",
        "llm_min_tier": "plus",
        "avatar_blend_enabled": True,
        "llm_prompt_hint": "写一段冬夜温暖、松弛安静的平安夜祝福，60-100字。",
        "image_prompt_template": (
            "Cozy Christmas Eve storybook illustration. Integrate the person/character from the reference "
            "avatar wearing a soft winter scarf near a warmly twinkling pine tree, gentle snowfall outside "
            "an arched window, golden candlelight, pine green and midnight blue palette. Strictly NO text, NO watermark."
        ),
        "templates": [
            {"key": "v1", "title": "平安夜快乐", "body": "{user_name}，平安夜快乐！不管外面冷不冷，愿今晚有热饮、暖灯，和一段不被打扰的安静时光。"},
            {"key": "v2", "title": "冬夜小礼物", "body": "叮叮当，一颗平安夜彩蛋落进主聊啦。{user_name}，愿你平平安安，把烦心事都关在冬夜门外。"},
            {"key": "v3", "title": "岁末的温柔夜晚", "body": "{user_name}，一年快到尾声了。今晚早点休息，或者看看喜欢的片子吧，{assistant_name} 祝你平安夜顺心。"},
            {"key": "v4", "title": "苹果与星光", "body": "虽然没办法隔着屏幕递给你红苹果，但把最安静的祝愿送给 {user_name}：平安夜快乐，一切安稳。"},
        ],
    },
    {
        "slug": "christmas",
        "name": "圣诞节",
        "category": "festival",
        "trigger_type": "solar",
        "calendar_rule": {"month": 12, "day": 25},
        "theme": "christmas_eve_pine",
        "emoji": "🎁",
        "badge_text": "圣诞彩蛋",
        "send_window_start": "09:00",
        "send_window_end": "12:00",
        "priority": 82,
        "enabled": True,
        "allow_image": True,
        "image_min_tier": "pro",
        "llm_min_tier": "plus",
        "avatar_blend_enabled": True,
        "llm_prompt_hint": "轻松欢快带一点小惊喜感的圣诞节祝福，60-100字。",
        "image_prompt_template": (
            "Warm bright Christmas morning illustration. Feature the character/person from the reference "
            "avatar holding a small ribbon-wrapped gift box beside soft pine greenery, morning winter sun, "
            "subtle gold accents and delicate snowflakes. Modern editorial art, strictly NO text, NO watermark."
        ),
        "templates": [
            {"key": "v1", "title": "圣诞快乐", "body": "{user_name}，圣诞快乐！愿今天的空气里满是烤面包的香气和轻快的心情。"},
            {"key": "v2", "title": "拆开今日份好心情", "body": "叮！你的圣诞小彩蛋已送达。{user_name}，祝你今天遇到意想不到的小确幸！"},
            {"key": "v3", "title": "冬日欢愉", "body": "{user_name}，Merry Christmas！不管过不过节，都找个理由让自己开心一下吧。"},
            {"key": "v4", "title": "温暖相伴", "body": "寒冬里也别忘了给生活加点亮色。{user_name}，圣诞快乐，{assistant_name} 一直在这里。"},
        ],
    },
    {
        "slug": "registration_anniversary",
        "name": "注册周年",
        "category": "milestone",
        "trigger_type": "anniversary",
        "calendar_rule": {},
        "theme": "anniversary_violet",
        "emoji": "🌟",
        "badge_text": "周年纪念",
        "send_window_start": "10:00",
        "send_window_end": "14:00",
        "priority": 80,
        "enabled": True,
        "allow_image": True,
        "image_min_tier": "pro",
        "llm_min_tier": "plus",
        "avatar_blend_enabled": True,
        "llm_prompt_hint": "纪念与用户相伴满 {years} 周年，克制、有仪式感，60-110字。",
        "image_prompt_template": (
            "Dreamy anniversary keepsake illustration. Blend the person/character from the reference avatar "
            "into a luminous twilight galaxy garden with floating glass lanterns and soft violet-gold stardust, "
            "warm nostalgic glow. Clean artistic composition, strictly NO text, NO numbers, NO watermark."
        ),
        "templates": [
            {"key": "v1", "title": "相伴 {years} 周年啦", "body": "{user_name}，时间过得好快——今天是我们认识的第 {years} 周年！谢谢你把这么多想法和日常托付给 {assistant_name}。"},
            {"key": "v2", "title": "第 {years} 年纪念彩蛋", "body": "叮！解锁相伴 {years} 周年纪念。这一年里你完成了不少很棒的事，接下来的日子继续并肩走吧。"},
            {"key": "v3", "title": "一封周年小纸条", "body": "翻到日历才发现，今天是你来到 Whitz 的第 {years} 周年，{user_name}。祝未来的每一天都更接近你想要的样子。"},
            {"key": "v4", "title": "感谢相遇 {years} 年", "body": "{user_name}，{years} 周年快乐！很荣幸能成为你工作与生活里的搭子，随时喊我。"},
        ],
    },
    {
        "slug": "lantern_festival",
        "name": "元宵节",
        "category": "festival",
        "trigger_type": "lunar",
        "calendar_rule": {"lunar_month": 1, "lunar_day": 15},
        "theme": "lantern_gold",
        "emoji": "🏮",
        "badge_text": "元宵彩蛋",
        "send_window_start": "18:30",
        "send_window_end": "21:30",
        "priority": 75,
        "enabled": True,
        "allow_image": True,
        "image_min_tier": "pro",
        "llm_min_tier": "plus",
        "avatar_blend_enabled": True,
        "llm_prompt_hint": "轻松温暖的元宵节祝福，提及灯笼或汤圆，50-95字。",
        "image_prompt_template": (
            "Festive Lantern Festival night illustration. Integrate the person from the reference avatar "
            "walking under a canopy of glowing amber and coral sky lanterns floating above a quiet canal, "
            "warm reflections on water, refined illustration style. Strictly NO text, NO watermark."
        ),
        "templates": [
            {"key": "v1", "title": "元宵快乐", "body": "{user_name}，元宵节快乐！记得吃碗热乎的汤圆或元宵，甜咸都可以，开心最重要。"},
            {"key": "v2", "title": "满城花灯", "body": "正月十五，年味收官啦。祝 {user_name} 人月两圆，接下来的每一周都轻快顺遂。"},
            {"key": "v3", "title": "一盏灯送给你", "body": "{user_name}，元宵彩蛋送达～愿你心中有灯，夜路不慌，好消息接连亮起。"},
            {"key": "v4", "title": "团圆暖意", "body": "今夜灯火通明，{assistant_name} 祝 {user_name} 元宵喜乐，新岁启程一路生花！"},
        ],
    },
    {
        "slug": "dragon_boat",
        "name": "端午节",
        "category": "festival",
        "trigger_type": "lunar",
        "calendar_rule": {"lunar_month": 5, "lunar_day": 5},
        "theme": "christmas_eve_pine",
        "emoji": "🌿",
        "badge_text": "端午彩蛋",
        "send_window_start": "09:30",
        "send_window_end": "12:00",
        "priority": 70,
        "enabled": True,
        "allow_image": True,
        "image_min_tier": "pro",
        "llm_min_tier": "plus",
        "avatar_blend_enabled": True,
        "llm_prompt_hint": "清新自然的端午安康祝福，避免说错习俗，50-90字。",
        "image_prompt_template": (
            "Fresh serene Dragon Boat Festival editorial illustration. Feature the character/person from "
            "the reference avatar beside emerald bamboo leaves, gentle summer river ripples, subtle silk "
            "sachet charm, soft morning mist. Strictly NO text, NO characters, NO watermark."
        ),
        "templates": [
            {"key": "v1", "title": "端午安康", "body": "{user_name}，端午安康！愿你仲夏清凉、诸事顺遂，有空也记得好好歇口气。"},
            {"key": "v2", "title": "粽香清夏", "body": "甜粽还是咸粽？不管哪一派，都祝 {user_name} 端午安康，夏日明朗自在！"},
            {"key": "v3", "title": "仲夏小彩蛋", "body": "初夏风起，艾草清香。{assistant_name} 祝 {user_name} 身体康健、心情舒展。"},
            {"key": "v4", "title": "安康常伴", "body": "{user_name}，端午安康！愿所有小烦恼都像龙舟浪花一样轻轻散去。"},
        ],
    },
    {
        "slug": "qixi",
        "name": "七夕",
        "category": "festival",
        "trigger_type": "lunar",
        "calendar_rule": {"lunar_month": 7, "lunar_day": 7},
        "theme": "birthday_rose",
        "emoji": "🌌",
        "badge_text": "七夕彩蛋",
        "send_window_start": "19:00",
        "send_window_end": "21:30",
        "priority": 70,
        "enabled": True,
        "allow_image": True,
        "image_min_tier": "pro",
        "llm_min_tier": "plus",
        "avatar_blend_enabled": True,
        "llm_prompt_hint": "含蓄温柔不刻意谈恋爱的七夕祝福，单身也同样感到被祝福，50-95字。",
        "image_prompt_template": (
            "Romantic starry Qixi summer night illustration. Integrate the person from the reference avatar "
            "gazing peacefully at a glowing Milky Way sky over soft silhouetted hills and fireflies, gentle "
            "rose-indigo twilight palette. Strictly NO text, NO watermark."
        ),
        "templates": [
            {"key": "v1", "title": "七夕快乐", "body": "{user_name}，七夕快乐！愿你被真心对待，也总能好好爱自己、爱眼前发光的小事。"},
            {"key": "v2", "title": "今晚有银河", "body": "夏夜的风很适合抬头看星星。{user_name}，祝你今晚舒心惬意，一切温柔如期而至。"},
            {"key": "v3", "title": "星河浪漫", "body": "送你一份夏夜彩蛋：{user_name}，七夕快乐！无论独自还是结伴，都值得一份好心情。"},
            {"key": "v4", "title": "喜鹊信箱", "body": "{user_name}，叮咚～{assistant_name} 寄来今晚份的星光与祝愿：愿所爱皆可期，平安又自在。"},
        ],
    },
    {
        "slug": "double_ninth",
        "name": "重阳节",
        "category": "festival",
        "trigger_type": "lunar",
        "calendar_rule": {"lunar_month": 9, "lunar_day": 9},
        "theme": "mid_autumn_amber",
        "emoji": "🍂",
        "badge_text": "重阳彩蛋",
        "send_window_start": "09:30",
        "send_window_end": "12:00",
        "priority": 65,
        "enabled": True,
        "allow_image": False,
        "image_min_tier": "pro",
        "llm_min_tier": "plus",
        "avatar_blend_enabled": True,
        "llm_prompt_hint": "秋高气爽的重阳问候，提醒出去走走、关心家人，50-90字。",
        "image_prompt_template": "",
        "templates": [
            {"key": "v1", "title": "重阳安康", "body": "{user_name}，今日重阳，秋高气爽。方便的话给家里打个电话，也别忘了出门走走晒晒太阳。"},
            {"key": "v2", "title": "秋风正暖", "body": "九九重阳，岁岁安康。祝 {user_name} 和你挂念的人都平安顺遂、身体硬朗。"},
            {"key": "v3", "title": "秋日小叮嘱", "body": "{user_name}，换季记得添衣～{assistant_name} 祝你重阳安康，心情像秋日晴空一样通透。"},
            {"key": "v4", "title": "登高望远", "body": "忙了这么久，不妨抬头看看远方。{user_name}，重阳快乐，愿日子越走越宽广。"},
        ],
    },
    {
        "slug": "laba",
        "name": "腊八节",
        "category": "festival",
        "trigger_type": "lunar",
        "calendar_rule": {"lunar_month": 12, "lunar_day": 8},
        "theme": "mid_autumn_amber",
        "emoji": "🥣",
        "badge_text": "腊八彩蛋",
        "send_window_start": "08:30",
        "send_window_end": "11:00",
        "priority": 60,
        "enabled": True,
        "allow_image": False,
        "image_min_tier": "pro",
        "llm_min_tier": "plus",
        "avatar_blend_enabled": True,
        "llm_prompt_hint": "腊八暖胃小问候，自然预告快过年了，50-85字。",
        "image_prompt_template": "",
        "templates": [
            {"key": "v1", "title": "腊八快乐", "body": "过了腊八就是年啦！{user_name}，今天记得喝碗热乎乎的粥，暖暖胃也暖暖心。"},
            {"key": "v2", "title": "岁末序章", "body": "{user_name}，腊八安康！忙着收尾的同时也别亏待自己，温暖才是冬天最好的底色。"},
            {"key": "v3", "title": "粥香迎春", "body": "叮，腊八小彩蛋：{assistant_name} 祝你冬日安暖，诸事“粥”全！"},
            {"key": "v4", "title": "热乎乎的一天", "body": "{user_name}，今天天冷，来杯热饮或一碗热粥吧。离团圆的日子越来越近啦。"},
        ],
    },
    {
        "slug": "reactivation",
        "name": "久未活跃唤回",
        "category": "reactivation",
        "trigger_type": "reactivation",
        "calendar_rule": {"inactive_days": 14},
        "theme": "campaign_brand",
        "emoji": "👋",
        "badge_text": "好久不见",
        "send_window_start": "10:00",
        "send_window_end": "19:00",
        "priority": 40,
        "enabled": False,
        "allow_image": False,
        "image_min_tier": "pro",
        "llm_min_tier": "plus",
        "avatar_blend_enabled": False,
        "llm_prompt_hint": "轻盈自然不施压的久别问候，不要让用户觉得被催促，50-85字。",
        "image_prompt_template": "",
        "templates": [
            {"key": "v1", "title": "好久不见", "body": "{user_name}，最近忙不忙呀？一切顺顺利利就好，有需要随时回来找我聊聊。"},
            {"key": "v2", "title": "轻轻打个招呼", "body": "好一阵子没见啦，{user_name}。不用特意回复，只是想告诉你 {assistant_name} 一直在这里等你。"},
            {"key": "v3", "title": "最近还好吗", "body": "嗨 {user_name}！希望你最近过得充实又松弛。遇到想理一理的念头，随时丢给我。"},
            {"key": "v4", "title": "随时在线", "body": "{user_name}，很久没聊啦～如果你正在忙一个新项目或者只是想歇歇，我都乐意陪着。"},
        ],
    },
]


async def ensure_default_proactive_seed(db: AsyncSession) -> None:
    """Idempotently seed singleton global config and default built-in triggers."""
    await db.execute(
        insert(ProactiveGlobalConfig)
        .values(**DEFAULT_GLOBAL_CONFIG)
        .on_conflict_do_nothing(index_elements=[ProactiveGlobalConfig.id])
    )
    for item in DEFAULT_TRIGGERS:
        values = {
            "id": uuid.uuid4(),
            "slug": item["slug"],
            "name": item["name"],
            "category": item["category"],
            "trigger_type": item["trigger_type"],
            "calendar_rule": item["calendar_rule"],
            "date_overrides": {},
            "schedule_date": None,
            "theme": item["theme"],
            "emoji": item["emoji"],
            "badge_text": item["badge_text"],
            "send_window_start": item["send_window_start"],
            "send_window_end": item["send_window_end"],
            "priority": item["priority"],
            "enabled": item["enabled"],
            "allow_image": item["allow_image"],
            "image_min_tier": item["image_min_tier"],
            "llm_min_tier": item["llm_min_tier"],
            "avatar_blend_enabled": item["avatar_blend_enabled"],
            "templates": item["templates"],
            "llm_prompt_hint": item["llm_prompt_hint"],
            "image_prompt_template": item["image_prompt_template"],
            "target_tiers": ["free", "plus", "pro"],
            "target_user_ids": None,
        }
        await db.execute(
            insert(ProactiveTrigger)
            .values(**values)
            .on_conflict_do_nothing(index_elements=[ProactiveTrigger.slug])
        )
    await db.commit()
