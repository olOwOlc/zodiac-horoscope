"""Daily horoscope API — real planetary positions via pyephem."""
import json
import os
import random
from math import degrees
from datetime import date, timedelta

import ephem
from flask import Flask, request, jsonify, send_from_directory

app = Flask(__name__, static_folder=".", static_url_path="")

SIGNS_EN = [
    "aries", "taurus", "gemini", "cancer", "leo", "virgo",
    "libra", "scorpio", "sagittarius", "capricorn", "aquarius", "pisces",
]

SIGNS_CN = [
    "白羊座", "金牛座", "双子座", "巨蟹座", "狮子座", "处女座",
    "天秤座", "天蝎座", "射手座", "摩羯座", "水瓶座", "双鱼座",
]

SIGN_ELEMENTS = {
    "aries": "fire", "leo": "fire", "sagittarius": "fire",
    "taurus": "earth", "virgo": "earth", "capricorn": "earth",
    "gemini": "air", "libra": "air", "aquarius": "air",
    "cancer": "water", "scorpio": "water", "pisces": "water",
}

# ── Planet data: (Chinese name, influence weights per area, text pools) ──
PLANETS = {
    "sun": {
        "name": "太阳",
        "weight": {"overall": 1.0, "love": 0.2, "career": 0.5, "wealth": 0.3, "health": 0.6},
        "positive": [
            "太阳正照耀你的星座，自信与魅力达到本月峰值，是展示自我的好时机。",
            "自我认知格外清晰，今天做的决定往往能从心出发又不失理性。",
            "精力充沛、气场强大，适合主动出击，无论是工作还是感情都能占得先机。",
        ],
        "neutral": [
            "太阳的能量让你更加关注自我表达，适合整理思绪、明确方向。",
            "适合花点时间独处思考，你会对自己想要什么有更清晰的认识。",
        ],
    },
    "moon": {
        "name": "月亮",
        "weight": {"overall": 0.5, "love": 0.8, "career": 0.1, "wealth": 0.2, "health": 0.5},
        "positive": [
            "月亮经过你的星座，情绪感知力敏锐，能轻易读懂周围人的心思。",
            "直觉在今天格外可靠，遇到犹豫不决的事情不妨跟着感觉走。",
            "适合处理家庭事务、与亲近的人深度交流，感情会有明显的升温。",
        ],
        "neutral": [
            "情绪可能有些起伏，给自己留一点独处空间会更有安全感。",
            "内心世界比平时更丰富，适合记录心情、整理回忆。",
        ],
    },
    "mercury": {
        "name": "水星",
        "weight": {"overall": 0.4, "love": 0.3, "career": 0.8, "wealth": 0.5, "health": 0.1},
        "positive": [
            "水星加持你的思维与表达，今天特别适合谈判、提案和重要对话。",
            "头脑清晰、反应敏捷，适合处理需要逻辑分析的事务和文书工作。",
            "灵感火花四溅，创意类工作和写作产出会非常亮眼。",
        ],
        "neutral": [
            "信息量大的一天，注意筛选重点，不要被琐碎细节分散注意力。",
            "适合学习和整理资料，但做重大决定前最好再确认一遍信息。",
        ],
    },
    "venus": {
        "name": "金星",
        "weight": {"overall": 0.6, "love": 1.0, "career": 0.3, "wealth": 0.8, "health": 0.2},
        "positive": [
            "金星停留在你的星座，桃花运和人际关系都处于甜蜜期，适合约会和社交。",
            "审美和品味在线，今天买的东西往往物超所值，也适合布置居家环境。",
            "财运小有惊喜，可能在购物、美妆或艺术相关的消费中发现好机会。",
        ],
        "neutral": [
            "人际关系和谐，适合和老朋友联系，但注意不要过于迁就他人。",
            "适合享受美食和美好的事物，不过消费时留意预算会更稳妥。",
        ],
    },
    "mars": {
        "name": "火星",
        "weight": {"overall": 0.4, "love": 0.5, "career": 0.9, "wealth": 0.2, "health": 0.7},
        "positive": [
            "火星带来澎湃的行动力，拖延已久的事情今天能一鼓作气搞定。",
            "竞争意识和工作效率都处于高位，适合冲刺目标和推进重点项目。",
            "运动表现优异，适合挑战自己的体能极限，能收获满满的成就感。",
        ],
        "neutral": [
            "精力充沛但也容易冲动，做事前多想一步能避免不必要的摩擦。",
            "注意控制脾气，尤其是在争论中适当退一步，反而能赢得更多。",
        ],
    },
    "jupiter": {
        "name": "木星",
        "weight": {"overall": 1.0, "love": 0.6, "career": 0.8, "wealth": 1.0, "health": 0.4},
        "positive": [
            "木星——占星学中的大吉星——正光顾你的星座，好运指数直线上升！",
            "贵人运旺盛，今天遇到的每一个人都可能成为未来的机遇。保持开放心态。",
            "适合做长远规划和学习深造，你的眼界和格局正在被木星的能量拓宽。",
        ],
        "neutral": [
            "木星带来扩张的能量，是时候跳出舒适区去尝试新的可能性了。",
            "虽然运气在线，但也不要过度乐观，脚踏实地才能让好运持续。",
        ],
    },
    "saturn": {
        "name": "土星",
        "weight": {"overall": 0.2, "love": 0.1, "career": 0.9, "wealth": 0.5, "health": 0.4},
        "positive": [
            "土星虽然严肃，但也赋予你超强的自律和责任感，今天适合攻坚克难。",
            "稳扎稳打的节奏下，每一步都走得踏实，今天的努力会在未来开花结果。",
            "适合审视长期目标、制定详细计划，土星的能量让你的规划更有可行性。",
        ],
        "neutral": [
            "可能感到一些压力和责任，但这也是成长的机会——扛过去就是蜕变。",
            "适合做减法，精简那些不再服务你的事情，轻装上阵才能走得更远。",
        ],
    },
}

# ── Moon phase data ──
MOON_PHASES = {
    "new": {
        "icon": "🌑 新月",
        "mood": "充满期待",
        "energy": 0.6,
        "text": "新月象征着新的开始，今天适合在心中埋下愿望的种子。",
        "advice": "写下你未来一个月最想达成的三件事，宇宙会助你一臂之力。",
        "love_bias": 0.1, "career_bias": 0.2, "wealth_bias": 0.2, "health_bias": 0.0,
    },
    "waxing_crescent": {
        "icon": "🌒 峨眉月",
        "mood": "稳步前行",
        "energy": 0.7,
        "text": "能量在积蓄中，适合为即将到来的事物做准备，多点耐心。",
        "advice": "今天适合蓄力而非冲刺，做好准备工作比仓促行动更有价值。",
        "love_bias": 0.0, "career_bias": 0.1, "wealth_bias": 0.0, "health_bias": 0.1,
    },
    "first_quarter": {
        "icon": "🌓 上弦月",
        "mood": "跃跃欲试",
        "energy": 0.8,
        "text": "挑战和抉择浮现，需要你做出果断判断，不要徘徊太久。",
        "advice": "直觉已经给出了答案，今天你需要的是行动，而非更多的思考。",
        "love_bias": 0.0, "career_bias": 0.2, "wealth_bias": -0.1, "health_bias": 0.0,
    },
    "waxing_gibbous": {
        "icon": "🌔 盈凸月",
        "mood": "信心满满",
        "energy": 0.85,
        "text": "事情在稳步推进，保持专注，你离目标已经不远了。",
        "advice": "坚持现在的节奏就是最好的策略，不要因为临近终点而松懈。",
        "love_bias": 0.1, "career_bias": 0.1, "wealth_bias": 0.1, "health_bias": 0.0,
    },
    "full": {
        "icon": "🌕 满月",
        "mood": "情绪饱满",
        "energy": 1.0,
        "text": "满月的能量达到顶峰，情绪和直觉格外强烈，适合庆祝和感恩。",
        "advice": "今天感受力满分但也容易被情绪裹挟，保持冷静比平时更难也更必要。",
        "love_bias": 0.3, "career_bias": 0.0, "wealth_bias": 0.0, "health_bias": -0.2,
    },
    "waning_gibbous": {
        "icon": "🌖 亏凸月",
        "mood": "深沉内省",
        "energy": 0.7,
        "text": "满月后的沉静期，适合反思近期的得失，梳理内心真正的需求。",
        "advice": "把最近的经历写下来，你会发现自己在不知不觉中成长了很多。",
        "love_bias": 0.0, "career_bias": 0.0, "wealth_bias": 0.0, "health_bias": 0.1,
    },
    "last_quarter": {
        "icon": "🌗 下弦月",
        "mood": "内敛自省",
        "energy": 0.5,
        "text": "适合清理和放手——扔掉不需要的物品，也放下消耗你的关系。",
        "advice": "今天适合断舍离，无论是物质上的还是精神上的，为新的周期腾出空间。",
        "love_bias": -0.1, "career_bias": 0.0, "wealth_bias": -0.2, "health_bias": 0.1,
    },
    "waning_crescent": {
        "icon": "🌘 残月",
        "mood": "安静平和",
        "energy": 0.4,
        "text": "休整期，放慢节奏，让自己好好休息，为下一个月的周期储备能量。",
        "advice": "今天最重要的任务就是善待自己——好好睡一觉就是最好的投资。",
        "love_bias": -0.1, "career_bias": -0.1, "wealth_bias": -0.1, "health_bias": 0.2,
    },
}

# ── Lucky item pools ──
LUCKY_COLORS_BY_ELEMENT = {
    "fire":  ["珊瑚红", "鎏金橙", "琥珀色", "火焰红", "橘金色"],
    "earth": ["森林绿", "咖啡棕", "燕麦色", "苔藓绿", "赭石色"],
    "air":   ["天空蓝", "雾灰蓝", "薄荷绿", "淡青色", "银灰色"],
    "water": ["深海蓝", "紫罗兰", "珍珠白", "湖绿色", "靛蓝色"],
}

LUCKY_STONES_BY_ELEMENT = {
    "fire":  ["红玛瑙", "黄水晶", "石榴石", "虎眼石"],
    "earth": ["绿松石", "翡翠", "黑曜石", "孔雀石"],
    "air":   ["海蓝宝", "月光石", "蓝纹玛瑙", "托帕石"],
    "water": ["紫水晶", "珍珠", "青金石", "粉水晶"],
}

LUCKY_DIRECTIONS = ["正东", "东南", "正南", "西南", "正西", "西北", "正北", "东北"]

# ── Love fortune pools ──
LOVE_POSITIVE = [
    "桃花运势在线，今天在不经意的场合可能遇到让你心动的人。",
    "已有伴侣的话，今天适合来一场深度对话，默契会大大提升。",
    "你的魅力值今天很高，别人会不自觉地被你的气场吸引。",
    "感情中的小误会今天会自然化解，一个拥抱胜过千言万语。",
    "适合约对方一起做一件新鲜事，共同经历能让感情升温不少。",
    "告白的好日子——你的真诚和勇气会打动对方。",
]

LOVE_NEUTRAL = [
    "感情运势平稳，适合享受现有的陪伴，不急于一时的进展。",
    "单身的你今天可能更享受独处的自由，缘分不必强求，该来时自然来。",
    "给彼此一点空间反而是今天最好的相处方式，距离产生美。",
    "感情需要经营而非拯救，今天适合做一些细小但暖心的事情。",
]

LOVE_CAUTIOUS = [
    "注意沟通方式，无心的一句话可能被过度解读，语气比内容更重要。",
    "单身者今天不宜急于开始新恋情，先观察清楚对方的真实意图。",
    "过去的事情就让它过去，反复翻旧账只会消耗当下的感情。",
    "今天你的情绪敏感度较高，对方无意的话可能会刺痛你——但别太放在心上。",
]

# ── Career fortune pools ──
CAREER_POSITIVE = [
    "工作表现亮眼，你的努力终于被看到，可能会有意想不到的认可或嘉奖。",
    "创意灵感迸发的日子，拿出你的想法大胆分享，团队会为之振奋。",
    "适合主动承担一个有挑战性的任务，这是展示能力的好机会。",
    "贵人运在线，今天遇到的某位同事或上级会给你带来重要的信息和机会。",
    "适合做职业规划，今天你的判断力准确，做出的决定往往经得起时间考验。",
    "抓住今天的高能量时段处理最棘手的任务，效率会是平时的两倍。",
]

CAREER_NEUTRAL = [
    "日常工作按部就班，虽然没有大的突破，但稳定也是好事。",
    "适合整理工作流程和归档，把基础打牢比追求速度更重要。",
    "今天适合学习和充电，为未来的职业跃迁储备知识和技能。",
    "按自己的节奏来就好，不要因为别人的进度而焦虑，每个人花期不同。",
]

CAREER_CAUTIOUS = [
    "注意职场人际关系，今天的摩擦可能源自一句无心的话，谨言慎行为上。",
    "重要决定今天不宜仓促拍板，给自己二十四小时的冷静期会更稳妥。",
    "今天收到的信息需要多方核实，不要轻信二手消息和未证实的传闻。",
    "工作量可能突然增加，先列出优先级再逐个击破，不要被情绪带着走。",
]

# ── Wealth fortune pools ──
WEALTH_POSITIVE = [
    "财运走强，之前投出去的努力今天迎来实际回报，适合复盘收益。",
    "副业或投资方面可能出现新的机会，保持敏锐但不必急于出手。",
    "适合做理财规划和预算调整，今天你的财务判断力相当不错。",
    "可能有意外收入——退款到账、红包或久违的款项，数额虽不大但令人开心。",
    "购物运不错，能淘到高性价比的好东西，适合购买之前研究已久的物品。",
]

WEALTH_NEUTRAL = [
    "财运保持平稳，没有大进大出，适合保持现有的理财节奏。",
    "今天更适合「看」而非「买」——把心动的商品先放进收藏夹，明天再决定。",
    "收支平衡的日子，把记账的好习惯坚持下去，时间会给你回报。",
]

WEALTH_CAUTIOUS = [
    "冲动消费的欲望较强，今天买的东西可能明天就后悔，先缓缓再说。",
    "对于借钱请求要格外慎重，今天轻信他人可能导致后续的麻烦。",
    "投资方面暂时不宜冒险操作，保守策略更适合当前的星象环境。",
    "可能有一笔意料之外的开支，但也不必过于焦虑，该花的钱还得花。",
]

# ── Health fortune pools ──
HEALTH_POSITIVE = [
    "身体状态在线，精力充沛，适合来一场酣畅淋漓的运动释放能量。",
    "精神状态饱满，今天适合处理积压的任务，你会发现自己比想象的更能扛。",
    "身心均衡的一天，适合做瑜伽、冥想或户外散步，让身体和自然重新连接。",
]

HEALTH_NEUTRAL = [
    "注意颈椎和腰椎，久坐办公的话每隔一小时起来活动五分钟。",
    "饮食方面今天容易放纵，享受美食的同时注意适度，肠胃会感谢你。",
    "睡眠质量决定了明天的状态，今晚尽量少熬夜，早半小时上床。",
    "身体没有大问题但小疲劳累积中，给自己安排一个短暂的休息时段。",
]

HEALTH_CAUTIOUS = [
    "今天容易感到疲倦，不要硬撑，适当的休息比硬扛更有智慧。",
    "注意饮食规律，尤其不要因为忙碌就随便对付一顿，身体是长期投资。",
    "情绪波动可能影响身体，找个方式宣泄压力——运动、音乐或找朋友聊聊都行。",
    "今天不适合高强度运动，温和的拉伸和散步是更好的选择。",
]

# ── General advice pools ──
ADVICE_POOL = [
    "今天的关键词是「平衡」——工作与休息、给予与接受、说与听，都需恰到好处。",
    "记住：最困难的一步往往是第一步，迈出去之后你会发现路比想象的好走。",
    "今天适合感恩——想一想你已经拥有的东西，富足感会吸引更多好运。",
    "把注意力放在你能控制的事情上，那些无法控制的，交给时间和宇宙就好。",
    "对自己温柔一点，你已经做得很好了。今天的小挫折只是成长的一部分。",
    "相信直觉，它往往比头脑更快到达真相。如果一件事感觉不对，它大概率确实不对。",
    "今天的你比昨天更有智慧，明天的你也会感谢今天努力的自己。",
]

# ── Custom advice based on sign personality ──
SIGN_ADVICE = {
    "aries": "你的冲劲是天赋，但今天试着在行动之前多听一分钟，效果会更好。",
    "taurus": "坚持是你的优势，不过今天可以尝试一个微小的改变，会有惊喜。",
    "gemini": "你善于同时处理多件事，但今天专注在一件事上反而效率更高。",
    "cancer": "照顾别人之前，先照顾好自己的情绪——这不是自私，是智慧。",
    "leo": "你的阳光感能照亮身边的人，今天也别忘了给自己一些掌声。",
    "virgo": "追求完美让你优秀，但今天试着接受一个「足够好」的结果，放松一点。",
    "libra": "做决定时相信自己的感觉，你内心的天平比任何外部意见都准。",
    "scorpio": "你的洞察力是你最大的武器，但今天不用时刻保持警惕——放松也是力量。",
    "sagittarius": "保持你对世界的好奇心，今天可能会从一个意外的方向发现答案。",
    "capricorn": "你习惯了攀登，但今天不妨停下来看看风景——你已经站在很高的地方了。",
    "aquarius": "你独特的视角是你的超能力，今天勇敢分享你的想法，会有人共鸣。",
    "pisces": "你的想象力是宝藏，但今天试着把一个梦想落地为具体的行动。",
}


# ── Astronomical calculations ──

def ecliptic_lon(body, observer):
    body.compute(observer)
    ecl = ephem.Ecliptic(body)
    return float(ecl.lon)


def sign_at(lon_rad):
    return int(degrees(lon_rad) / 30) % 12


def moon_phase_name(observer):
    sun_lon = ecliptic_lon(ephem.Sun(), observer)
    moon_lon = ecliptic_lon(ephem.Moon(), observer)
    angle = (moon_lon - sun_lon) % (2 * 3.14159265)
    deg = degrees(angle)
    if deg <= 22.5:      return "new"
    if deg <= 67.5:      return "waxing_crescent"
    if deg <= 112.5:     return "first_quarter"
    if deg <= 157.5:     return "waxing_gibbous"
    if deg <= 202.5:     return "full"
    if deg <= 247.5:     return "waning_gibbous"
    if deg <= 292.5:     return "last_quarter"
    return "waning_crescent"


def is_retrograde(planet_name, observer):
    body = getattr(ephem, planet_name.capitalize())()
    today_lon = ecliptic_lon(body, observer)
    tomorrow = ephem.Observer()
    tomorrow.date = ephem.Date(observer.date + 1)
    body2 = getattr(ephem, planet_name.capitalize())()
    tomorrow_lon = ecliptic_lon(body2, tomorrow)
    return tomorrow_lon < today_lon


# ── Rating calculator ──

def area_rating(area, planets_in_sign, moon_phase_info, merc_retro):
    """Calculate 1-5 rating for a specific life area."""
    score = 3.0

    for pname in planets_in_sign:
        w = PLANETS[pname]["weight"].get(area, 0)
        score += w * 0.5

    score += moon_phase_info.get(f"{area}_bias", 0)

    if merc_retro and area in ("career", "overall"):
        score -= 0.5

    return max(1, min(5, round(score)))


# ── Text picker with seed ──

def pick_seeded(seed_str, pool):
    """Pick from pool deterministically based on seed string."""
    h = hash(seed_str) & 0x7FFFFFFF
    return pool[h % len(pool)]


# ── Main horoscope builder ──

def build_horoscope(sign_id, target_date_str):
    """Generate a full horoscope based on real planet data."""
    # Parse date
    if target_date_str == "today":
        d = date.today()
    elif target_date_str == "tomorrow":
        d = date.today() + timedelta(days=1)
    elif target_date_str == "yesterday":
        d = date.today() - timedelta(days=1)
    else:
        d = date.fromisoformat(target_date_str)

    obs = ephem.Observer()
    obs.date = ephem.Date(f"{d.year}/{d.month}/{d.day} 12:00")

    sign_idx = SIGNS_EN.index(sign_id)
    sign_cn = SIGNS_CN[sign_idx]
    element = SIGN_ELEMENTS[sign_id]
    date_seed = d.isoformat()

    # Planets in this sign
    planets_in_sign = []
    all_planet_positions = {}
    for pname in PLANETS:
        body = getattr(ephem, pname.capitalize())()
        idx = sign_at(ecliptic_lon(body, obs))
        all_planet_positions[pname] = idx
        if idx == sign_idx:
            planets_in_sign.append(pname)

    # Moon phase
    mp = moon_phase_name(obs)
    mp_info = MOON_PHASES[mp]

    # Mercury retrograde
    merc_retro = is_retrograde("mercury", obs)

    # Sun sign
    sun_idx = sign_at(ecliptic_lon(ephem.Sun(), obs))

    # ── Generate texts for each area ──

    def gen_area_text(area, pos_pool, neu_pool, cau_pool):
        seed_base = f"{date_seed}-{sign_id}-{area}"
        rating = area_rating(area, planets_in_sign, mp_info, merc_retro)

        if rating >= 4:
            pool = pos_pool
        elif rating <= 2:
            pool = cau_pool
        else:
            pool = neu_pool

        return pick_seeded(seed_base + "text", pool)

    overall_rating = area_rating("overall", planets_in_sign, mp_info, merc_retro)
    love_rating    = area_rating("love", planets_in_sign, mp_info, merc_retro)
    career_rating  = area_rating("career", planets_in_sign, mp_info, merc_retro)
    wealth_rating  = area_rating("wealth", planets_in_sign, mp_info, merc_retro)
    health_rating  = area_rating("health", planets_in_sign, mp_info, merc_retro)

    love_text    = gen_area_text("love", LOVE_POSITIVE, LOVE_NEUTRAL, LOVE_CAUTIOUS)
    career_text  = gen_area_text("career", CAREER_POSITIVE, CAREER_NEUTRAL, CAREER_CAUTIOUS)
    wealth_text  = gen_area_text("wealth", WEALTH_POSITIVE, WEALTH_NEUTRAL, WEALTH_CAUTIOUS)
    health_text  = gen_area_text("health", HEALTH_POSITIVE, HEALTH_NEUTRAL, HEALTH_CAUTIOUS)

    # Overall description
    parts = []
    if planets_in_sign:
        pnames = [PLANETS[p]["name"] for p in planets_in_sign]
        parts.append(f"今天{'、'.join(pnames)}正运行在你的{sign_cn}领域。")
        for p in planets_in_sign:
            parts.append(pick_seeded(f"{date_seed}-{sign_id}-{p}-desc", PLANETS[p]["positive"]))
    else:
        parts.append(f"今天没有主要行星经过{sign_cn}，是平静而适合内省的一天。")
        parts.append("利用这段闲暇回顾近期的进展，为下一阶段积蓄能量。")

    parts.append("")
    parts.append(mp_info["text"])

    if merc_retro:
        parts.append("⚠️ 水星正在逆行中——沟通、出行和电子设备方面需要额外留意，重要文件记得备份。")

    overall_text = "\n".join(parts)

    # Advice
    advice_seed = f"{date_seed}-{sign_id}-advice"
    advice = pick_seeded(advice_seed, ADVICE_POOL)
    personal_advice = pick_seeded(advice_seed + "personal", [SIGN_ADVICE[sign_id]])

    # Lucky items
    lucky_color   = pick_seeded(f"{date_seed}-lucky-color", LUCKY_COLORS_BY_ELEMENT[element])
    lucky_stone   = pick_seeded(f"{date_seed}-lucky-stone", LUCKY_STONES_BY_ELEMENT[element])
    lucky_dir     = pick_seeded(f"{date_seed}-lucky-dir", LUCKY_DIRECTIONS)

    lucky_numbers_pool = []
    for i in range(1, 51):
        # Build number pool from multiple factors
        h = hash(f"{date_seed}-{mp}-{element}-{i}") & 0x7FFFFFFF
        lucky_numbers_pool.append((h % 50 + 1, i))
    lucky_numbers_pool.sort()
    lucky_number = lucky_numbers_pool[0][0]

    # Lucky time based on multiple factors
    time_slots = [
        ("06:00 – 08:00", 0), ("08:00 – 10:00", 1), ("10:00 – 12:00", 2),
        ("12:00 – 14:00", 3), ("14:00 – 16:00", 4), ("16:00 – 18:00", 5),
        ("18:00 – 20:00", 6), ("20:00 – 22:00", 7),
    ]
    time_seed = hash(f"{date_seed}-{sign_id}-time") & 0x7FFFFFFF
    lucky_time = time_slots[time_seed % len(time_slots)][0]

    # Compatibility — find the best match based on element and planetary positions
    compat_scores = []
    for ci, cid in enumerate(SIGNS_EN):
        if cid == sign_id:
            continue
        ce = SIGN_ELEMENTS[cid]
        score = 0
        # Same element = good compatibility
        if ce == element:
            score += 2
        # Complementary elements
        if (element == "fire" and ce == "air") or (element == "air" and ce == "fire"):
            score += 1.5
        if (element == "earth" and ce == "water") or (element == "water" and ce == "earth"):
            score += 1.5
        # Opposite sign = traditional compatibility
        if ci == (sign_idx + 6) % 12:
            score += 1
        compat_scores.append((score, cid))
    compat_scores.sort(reverse=True)
    compatibility = compat_scores[0][1]

    return {
        "current_date": d.strftime("%Y-%m-%d"),
        "sign": sign_id,
        "sign_cn": sign_cn,
        "element": element,
        "mood": mp_info["mood"],
        "moon_phase": mp_info["icon"],
        "moon_phase_text": mp_info["text"],
        "mercury_retrograde": merc_retro,
        "sun_sign": SIGNS_EN[sun_idx],
        "planets_in_sign": [PLANETS[p]["name"] for p in planets_in_sign],
        "overall": {
            "rating": overall_rating,
            "text": overall_text,
        },
        "love": {
            "rating": love_rating,
            "text": love_text,
        },
        "career": {
            "rating": career_rating,
            "text": career_text,
        },
        "wealth": {
            "rating": wealth_rating,
            "text": wealth_text,
        },
        "health": {
            "rating": health_rating,
            "text": health_text,
        },
        "lucky": {
            "number": str(lucky_number),
            "color": lucky_color,
            "time": lucky_time,
            "direction": lucky_dir,
            "stone": lucky_stone,
        },
        "compatibility": compatibility.capitalize(),
        "advice": advice,
        "personal_advice": personal_advice,
    }


# ── Routes ──

@app.route("/api/horoscope", methods=["GET"])
def api_horoscope():
    sign = request.args.get("sign", "aries").lower()
    day = request.args.get("day", "today").lower()

    if sign not in SIGNS_EN:
        return jsonify({"error": f"Unknown sign: {sign}"}), 400
    if day not in ("today", "tomorrow", "yesterday"):
        try:
            date.fromisoformat(day)
        except ValueError:
            return jsonify({"error": f"Invalid day: {day}"}), 400

    data = build_horoscope(sign, day)
    return jsonify(data)


@app.route("/api/best", methods=["GET"])
def api_best():
    """Return the zodiac sign with the highest overall rating for today."""
    best = None
    best_score = -1
    for sid in SIGNS_EN:
        d = build_horoscope(sid, "today")
        score = d["overall"]["rating"]
        if score > best_score:
            best_score = score
            best = {"sign": sid, "sign_cn": d["sign_cn"], "rating": score}
    return jsonify(best)


@app.route("/")
def index():
    return send_from_directory(".", "index.html")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    print(f"🌟 星座运势服务器 :{port}")
    app.run(host="0.0.0.0", port=port)
