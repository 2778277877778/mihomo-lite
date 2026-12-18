"""Best-effort region detection for node names.

Mihomo reports proxy names exactly as the provider wrote them, so the UI has to
read the common conventions: flag emoji (🇭🇰), the Chinese/English region name,
or an ISO code prefix such as ``JP-Tokyo``.  When nothing matches we return a
neutral ``NET`` region rather than guessing a country.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from mihomo_lite.i18n import get_language

# code: (English, 中文)
REGIONS: dict[str, tuple[str, str]] = {
    "HK": ("Hong Kong", "中国香港"),
    "MO": ("Macao", "中国澳门"),
    "TW": ("Taiwan", "中国台湾"),
    "CN": ("Mainland China", "中国大陆"),
    "JP": ("Japan", "日本"),
    "KR": ("South Korea", "韩国"),
    "SG": ("Singapore", "新加坡"),
    "US": ("United States", "美国"),
    "CA": ("Canada", "加拿大"),
    "GB": ("United Kingdom", "英国"),
    "DE": ("Germany", "德国"),
    "FR": ("France", "法国"),
    "NL": ("Netherlands", "荷兰"),
    "AU": ("Australia", "澳大利亚"),
    "NZ": ("New Zealand", "新西兰"),
    "IN": ("India", "印度"),
    "ID": ("Indonesia", "印度尼西亚"),
    "MY": ("Malaysia", "马来西亚"),
    "TH": ("Thailand", "泰国"),
    "VN": ("Vietnam", "越南"),
    "PH": ("Philippines", "菲律宾"),
    "TR": ("Türkiye", "土耳其"),
    "RU": ("Russia", "俄罗斯"),
    "UA": ("Ukraine", "乌克兰"),
    "PL": ("Poland", "波兰"),
    "SE": ("Sweden", "瑞典"),
    "CH": ("Switzerland", "瑞士"),
    "IT": ("Italy", "意大利"),
    "ES": ("Spain", "西班牙"),
    "PT": ("Portugal", "葡萄牙"),
    "IE": ("Ireland", "爱尔兰"),
    "FI": ("Finland", "芬兰"),
    "NO": ("Norway", "挪威"),
    "DK": ("Denmark", "丹麦"),
    "AT": ("Austria", "奥地利"),
    "BE": ("Belgium", "比利时"),
    "CZ": ("Czechia", "捷克"),
    "RO": ("Romania", "罗马尼亚"),
    "GR": ("Greece", "希腊"),
    "AE": ("United Arab Emirates", "阿联酋"),
    "IL": ("Israel", "以色列"),
    "SA": ("Saudi Arabia", "沙特阿拉伯"),
    "ZA": ("South Africa", "南非"),
    "EG": ("Egypt", "埃及"),
    "NG": ("Nigeria", "尼日利亚"),
    "BR": ("Brazil", "巴西"),
    "AR": ("Argentina", "阿根廷"),
    "CL": ("Chile", "智利"),
    "MX": ("Mexico", "墨西哥"),
    "KZ": ("Kazakhstan", "哈萨克斯坦"),
    "PK": ("Pakistan", "巴基斯坦"),
    "BD": ("Bangladesh", "孟加拉国"),
    "LK": ("Sri Lanka", "斯里兰卡"),
    "MM": ("Myanmar", "缅甸"),
    "KH": ("Cambodia", "柬埔寨"),
    "LA": ("Laos", "老挝"),
    "BN": ("Brunei", "文莱"),
    "MN": ("Mongolia", "蒙古"),
    "NP": ("Nepal", "尼泊尔"),
    "QA": ("Qatar", "卡塔尔"),
    "KW": ("Kuwait", "科威特"),
    "HU": ("Hungary", "匈牙利"),
    "BG": ("Bulgaria", "保加利亚"),
    "HR": ("Croatia", "克罗地亚"),
    "RS": ("Serbia", "塞尔维亚"),
    "LT": ("Lithuania", "立陶宛"),
    "LV": ("Latvia", "拉脱维亚"),
    "EE": ("Estonia", "爱沙尼亚"),
    "IS": ("Iceland", "冰岛"),
}

_KEYWORD_TO_CODE: list[tuple[tuple[str, ...], str]] = [
    (("香港", "Hong Kong", "HongKong"), "HK"),
    (("澳门", "Macao", "Macau"), "MO"),
    (("台湾", "台灣", "Taiwan"), "TW"),
    (("日本", "Japan", "Tokyo", "Osaka"), "JP"),
    (("韩国", "韓國", "Korea", "Seoul"), "KR"),
    (("新加坡", "狮城", "Singapore"), "SG"),
    (("美国", "美國", "United States", "Los Angeles", "San Jose", "Seattle", "Chicago", "New York"), "US"),
    (("加拿大", "Canada", "Toronto", "Vancouver"), "CA"),
    (("英国", "英國", "United Kingdom", "London"), "GB"),
    (("德国", "德國", "Germany", "Frankfurt"), "DE"),
    (("法国", "法國", "France", "Paris"), "FR"),
    (("荷兰", "荷蘭", "Netherlands", "Amsterdam"), "NL"),
    (("澳大利亚", "澳洲", "Australia", "Sydney"), "AU"),
    (("新西兰", "New Zealand"), "NZ"),
    (("印度尼西亚", "印尼", "Indonesia", "Jakarta"), "ID"),
    (("印度", "India", "Mumbai"), "IN"),
    (("马来西亚", "馬來西亞", "Malaysia"), "MY"),
    (("泰国", "Thailand", "Bangkok"), "TH"),
    (("越南", "Vietnam", "Viet Nam"), "VN"),
    (("菲律宾", "Philippines", "Manila"), "PH"),
    (("土耳其", "Türkiye", "Turkey", "Istanbul"), "TR"),
    (("俄罗斯", "俄羅斯", "Russia", "Moscow"), "RU"),
    (("乌克兰", "Ukraine"), "UA"),
    (("波兰", "Poland"), "PL"),
    (("瑞典", "Sweden"), "SE"),
    (("瑞士", "Switzerland"), "CH"),
    (("意大利", "Italy", "Milan"), "IT"),
    (("西班牙", "Spain", "Madrid"), "ES"),
    (("葡萄牙", "Portugal"), "PT"),
    (("爱尔兰", "Ireland"), "IE"),
    (("芬兰", "Finland"), "FI"),
    (("挪威", "Norway"), "NO"),
    (("丹麦", "Denmark"), "DK"),
    (("奥地利", "Austria"), "AT"),
    (("比利时", "Belgium"), "BE"),
    (("捷克", "Czech"), "CZ"),
    (("罗马尼亚", "Romania"), "RO"),
    (("希腊", "Greece"), "GR"),
    (("阿联酋", "Dubai", "Emirates"), "AE"),
    (("以色列", "Israel"), "IL"),
    (("沙特", "Saudi"), "SA"),
    (("南非", "South Africa"), "ZA"),
    (("埃及", "Egypt"), "EG"),
    (("尼日利亚", "Nigeria"), "NG"),
    (("巴西", "Brazil", "São Paulo"), "BR"),
    (("阿根廷", "Argentina"), "AR"),
    (("智利", "Chile"), "CL"),
    (("墨西哥", "Mexico"), "MX"),
    (("哈萨克", "Kazakhstan"), "KZ"),
    (("巴基斯坦", "Pakistan"), "PK"),
    (("孟加拉", "Bangladesh"), "BD"),
    (("斯里兰卡", "Sri Lanka"), "LK"),
    (("缅甸", "Myanmar"), "MM"),
    (("柬埔寨", "Cambodia"), "KH"),
    (("老挝", "Laos"), "LA"),
    (("文莱", "Brunei"), "BN"),
    (("蒙古", "Mongolia"), "MN"),
    (("尼泊尔", "Nepal"), "NP"),
]

_ISO_PREFIX = re.compile(r"^\s*(?:[\[\(（【]\s*)?([A-Za-z]{2})(?=[\s\-_\]\)）】])\s*")


@dataclass(frozen=True)
class RegionInfo:
    code: str
    name: str
    emoji: str = ""

    @property
    def known(self) -> bool:
        return self.code in REGIONS


def _flag_code(text: str) -> tuple[str, str]:
    chars = [ch for ch in text if 0x1F1E6 <= ord(ch) <= 0x1F1FF]
    if len(chars) >= 2:
        code = chr(ord(chars[0]) - 0x1F1E6 + 65) + chr(ord(chars[1]) - 0x1F1E6 + 65)
        return code, chars[0] + chars[1]
    return "", ""


def region_info(name: str) -> RegionInfo:
    text = name or ""
    language = get_language()
    code, emoji = _flag_code(text)
    if code not in REGIONS:
        lowered = text.casefold()
        for keywords, candidate in _KEYWORD_TO_CODE:
            if any(keyword.casefold() in lowered for keyword in keywords):
                code = candidate
                break
    if code not in REGIONS:
        match = _ISO_PREFIX.match(text)
        if match and match.group(1).upper() in REGIONS:
            code = match.group(1).upper()
    if code in REGIONS:
        english, chinese = REGIONS[code]
        return RegionInfo(code=code, name=chinese if language == "zh" else english, emoji=emoji)
    return RegionInfo(code="NET", name="", emoji="")


def pretty_node_name(name: str) -> str:
    """Drop the leading flag emoji and extra spaces from a provider node name."""
    text = name or ""
    stripped = "".join(ch for ch in text if not (0x1F1E6 <= ord(ch) <= 0x1F1FF))
    stripped = stripped.strip()
    return stripped or text.strip()


def region_tint(code: str, dark: bool) -> tuple[str, str]:
    """Deterministic, low-saturation badge tint (background, foreground)."""
    palettes = [
        ("#2e5fb8", "#b9d6ff"),
        ("#2c7d74", "#a8efe0"),
        ("#6a56b8", "#d4c9ff"),
        ("#9a6524", "#ffd9a8"),
        ("#2f759c", "#b8e6ff"),
        ("#8a4a63", "#ffc8dc"),
    ]
    index = sum(ord(ch) for ch in (code or "NET")) % len(palettes)
    bg, fg = palettes[index]
    if dark:
        return bg, fg
    # Light theme: use a pale tinted background with a deep foreground.
    from PySide6.QtGui import QColor

    base = QColor(bg)
    pale = QColor(235 + (base.red() - 235) // 10, 240 + (base.green() - 240) // 10, 250)
    pale.setAlpha(255)
    return pale.name(), QColor(bg).darker(128).name()


__all__ = ["REGIONS", "RegionInfo", "pretty_node_name", "region_info", "region_tint"]
