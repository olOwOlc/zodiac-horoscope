"""Daily horoscope API server — real planetary positions via pyephem."""
import json
import os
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

SIGN_EMOJI = ["♈", "♉", "♊", "♋", "♌", "♍", "♎", "♏", "♐", "♑", "♒", "♓"]

PLANETS = {
    "sun":     ("太阳", ["处于舒适区，能量与你的本质和谐共振", "自我意识格外清晰，适合做重要决定", "领导力和个人魅力显著提升"]),
    "moon":    ("月亮", ["情绪感知敏锐，内心世界格外丰富", "直觉力强劲，跟着感觉走会很准", "适合处理家庭事务和情感关系"]),
    "mercury": ("水星", ["思维灵敏，表达能力在线，适合沟通谈判", "注意言语表达，可能产生小误会", "创意火花四溅，适合写作和头脑风暴"]),
    "venus":   ("金星", ["桃花运在线，人际关系和感情都有好消息", "审美品味提升，适合购物和装点生活", "财富运平稳中带有惊喜"]),
    "mars":    ("火星", ["行动力十足，适合冲刺和推进重点项目", "注意控制脾气，别因冲动伤及无辜", "工作热情高涨，效率远超平时"]),
    "jupiter": ("木星", ["好运加持，大方向上的决策都能踩对节奏", "贵人缘分在线，保持开放心态迎接机会", "学习和成长的愿望强烈，适合拓展视野"]),
    "saturn":  ("土星", ["责任感和自律心加持，目标感异常清晰", "可能需要面对挑战，但压力能转化为成长", "稳扎稳打的一段时间，每一步都算数"]),
}

MOON_PHASES_CN = {
    "new":       ("🌑 新月", "万物伊始，适合在心中埋下新愿望的种子，今天制定的计划更容易实现。"),
    "waxing_crescent": ("🌒 峨眉月", "能量在积蓄，适合为即将到来的事物做准备，多点耐心。"),
    "first_quarter":    ("🌓 上弦月", "考验和抉择出现，需要你果断做出判断，不要徘徊。"),
    "waxing_gibbous":   ("🌔 盈凸月", "事情在稳步推进，保持专注，你离目标已经不远了。"),
    "full":             ("🌕 满月", "能量达到顶峰！情绪和直觉都格外强烈，适合庆祝和感恩，但也容易放大焦虑——保持冷静。"),
    "waning_gibbous":   ("🌖 亏凸月", "满月后的沉静期，适合反思和梳理近期的收获与得失。"),
    "last_quarter":     ("🌗 下弦月", "适合清理和放手——扔掉不需要的东西，无论物质还是精神层面。"),
    "waning_crescent":  ("🌘 残月", "休整期，放慢节奏，让自己好好休息，为下一个周期蓄力。"),
}


def ecliptic_lon(body, observer):
    body.compute(observer)
    ecl = ephem.Ecliptic(body)
    return float(ecl.lon)


def sign_at(lon_rad):
    idx = int(degrees(lon_rad) / 30) % 12
    return idx


def moon_phase_name(observer):
    """Determine moon phase from new→waxing→full→waning cycle."""
    sun_lon = ecliptic_lon(ephem.Sun(), observer)
    moon_lon = ecliptic_lon(ephem.Moon(), observer)
    angle = (moon_lon - sun_lon) % (2 * 3.14159265)
    deg = degrees(angle)
    if deg <= 22.5:
        return "new"
    if deg <= 67.5:
        return "waxing_crescent"
    if deg <= 112.5:
        return "first_quarter"
    if deg <= 157.5:
        return "waxing_gibbous"
    if deg <= 202.5:
        return "full"
    if deg <= 247.5:
        return "waning_gibbous"
    if deg <= 292.5:
        return "last_quarter"
    return "waning_crescent"


def is_retrograde(planet_name, observer):
    """Check if a planet is retrograde by comparing positions 1 day apart."""
    body = getattr(ephem, planet_name.capitalize())()
    today_lon = ecliptic_lon(body, observer)

    tomorrow = ephem.Observer()
    tomorrow.date = ephem.Date(observer.date + 1)
    body2 = getattr(ephem, planet_name.capitalize())()
    tomorrow_lon = ecliptic_lon(body2, tomorrow)

    return tomorrow_lon < today_lon


def calculate_rating(planets_in_sign, moon_phase, mercury_retrograde):
    """Calculate a 1-5 star rating based on real astrological factors."""
    score = 3.0

    # Beneficial / challenging planets in sign
    for pname, _, _ in planets_in_sign:
        if pname == "jupiter":
            score += 1.0
        elif pname == "venus":
            score += 0.5
        elif pname == "sun":
            score += 0.5
        elif pname == "saturn":
            score -= 0.5
        elif pname == "mars":
            score += 0.3  # energy boost, but can be mixed

    # Moon phase
    if moon_phase == "full":
        score += 0.5
    elif moon_phase in ("waning_crescent", "last_quarter"):
        score -= 0.3

    # Mercury retrograde
    if mercury_retrograde:
        score -= 0.5

    return max(1, min(5, round(score)))


def build_horoscope(sign_id, target_date_str):
    """Generate horoscope for a zodiac sign on a given date, using real planet data."""
    # Parse date
    if target_date_str == "today":
        d = date.today()
    elif target_date_str == "tomorrow":
        d = date.today() + timedelta(days=1)
    elif target_date_str == "yesterday":
        d = date.today() - timedelta(days=1)
    else:
        d = date.fromisoformat(target_date_str)

    # Observer
    obs = ephem.Observer()
    obs.date = ephem.Date(f"{d.year}/{d.month}/{d.day} 12:00")

    sign_idx = SIGNS_EN.index(sign_id)

    # Which planets are in this sign?
    planets_in_sign = []
    for pname, (pcn, texts) in PLANETS.items():
        body = getattr(ephem, pname.capitalize())()
        idx = sign_at(ecliptic_lon(body, obs))
        if idx == sign_idx:
            planets_in_sign.append((pname, pcn, texts))

    # Moon phase
    mp = moon_phase_name(obs)
    mp_icon, mp_text = MOON_PHASES_CN[mp]

    # Mercury retrograde
    merc_retro = is_retrograde("mercury", obs)

    # Sun sign (which sign the sun is actually in today)
    sun_idx = sign_at(ecliptic_lon(ephem.Sun(), obs))

    # Generate horoscope text
    if planets_in_sign:
        lines = [f"今天{'、'.join(pcn for _, pcn, _ in planets_in_sign)}正运行在你的星座领域。"]
        for _, pcn, texts in planets_in_sign:
            import random
            random.seed(hash(f"{d.isoformat()}-{sign_id}-{pcn}") & 0x7FFFFFFF)
            lines.append(random.choice(texts))
    else:
        lines = ["今天没有主要行星经过你的星座，是平静而适合内省的一天。"]
        lines.append("利用这段闲暇，回顾近期的进展，为下一阶段做准备。")

    # Add moon phase insight
    lines.append(f"\n今日月相：{mp_text}")

    # Mercury retrograde warning
    if merc_retro:
        lines.append("⚠️ 当前水星正在逆行——沟通、出行和技术方面需要额外细心。")

    # Build description
    description = "\n".join(lines)

    # Lucky items — derived from planets in sign + moon phase
    lucky_colors = {
        "aries": "红色", "taurus": "森林绿", "gemini": "淡黄色",
        "cancer": "银白色", "leo": "金色", "virgo": "雾蓝色",
        "libra": "玫瑰粉", "scorpio": "深紫色", "sagittarius": "橙棕色",
        "capricorn": "炭灰色", "aquarius": "电光蓝", "pisces": "海沫绿",
    }

    lucky_numbers = {
        "new": "7", "waxing_crescent": "3", "first_quarter": "11",
        "waxing_gibbous": "22", "full": "9", "waning_gibbous": "16",
        "last_quarter": "5", "waning_crescent": "8",
    }

    lucky_times = {
        "new": "6:00 – 8:00", "waxing_crescent": "10:00 – 12:00",
        "first_quarter": "14:00 – 16:00", "waxing_gibbous": "16:00 – 18:00",
        "full": "20:00 – 22:00", "waning_gibbous": "18:00 – 20:00",
        "last_quarter": "12:00 – 14:00", "waning_crescent": "8:00 – 10:00",
    }

    # Mood from moon phase + planets
    mood_map = {
        "new": "充满期待", "waxing_crescent": "稳步前行",
        "first_quarter": "跃跃欲试", "waxing_gibbous": "信心满满",
        "full": "情绪饱满", "waning_gibbous": "深沉内省",
        "last_quarter": "内敛自省", "waning_crescent": "安静平和",
    }

    # Compatibility: opposite sign (traditional astrology)
    compat_idx = (sign_idx + 6) % 12
    compatibility = SIGNS_EN[compat_idx]

    # Star rating based on real astrological factors
    rating = calculate_rating(planets_in_sign, mp, merc_retro)

    return {
        "current_date": d.strftime("%B %d, %Y"),
        "compatibility": compatibility.capitalize(),
        "lucky_time": lucky_times.get(mp, "12:00 – 14:00"),
        "lucky_number": lucky_numbers.get(mp, "6"),
        "color": lucky_colors.get(sign_id, "蓝色"),
        "date_range": "",  # frontend already has this
        "mood": mood_map.get(mp, "平和"),
        "description": description,
        "moon_phase": mp_icon,
        "mercury_retrograde": merc_retro,
        "sun_sign": SIGNS_EN[sun_idx],
        "planets_in_sign": [pcn for _, pcn, _ in planets_in_sign],
        "rating": rating,
    }


@app.route("/api/horoscope", methods=["POST", "GET"])
def api_horoscope():
    sign = request.args.get("sign", "aries").lower()
    day = request.args.get("day", "today").lower()

    if sign not in SIGNS_EN:
        return jsonify({"error": f"Unknown sign: {sign}"}), 400
    if day not in ("today", "tomorrow", "yesterday"):
        # Accept ISO date format
        try:
            date.fromisoformat(day)
        except ValueError:
            return jsonify({"error": f"Invalid day: {day}"}), 400

    data = build_horoscope(sign, day)
    return jsonify(data)


@app.route("/")
def index():
    return send_from_directory(".", "index.html")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    print("🌟 星座运势服务器启动中...")
    print(f"   前端: http://localhost:{port}")
    print(f"   API:  http://localhost:{port}/api/horoscope?sign=aries&day=today")
    app.run(host="0.0.0.0", port=port)
