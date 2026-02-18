# main.py
import requests
import json
import re
import time
import random
import logging
from typing import List, Dict, Optional

# ---------------------------- Настройки ----------------------------
USERNAME = "mrtgbot"
PASSWORD = "qwerty37"
PROXY = {"http": "http://user245341:rcf51s@84.32.24.236:2989", "https": "http://user245341:rcf51s@84.32.24.236:2989"}
#PROXY = "http://user245341:rcf51s@84.32.24.236:2989"

import requests

try:
    r = requests.get("https://api.ipify.org?format=json", proxies=PROXY, timeout=15)
    print("IP:", r.text)
except Exception as e:
    print("Ошибка:", e)

q()
TARGET_USERNAME = "target_trainer_username"  # профиль фитнес-тренера
KEYWORDS = ["тренер", "онлайн", "фитнес"]
FOLLOWERS_PAGE_SIZE = 50
REQUEST_DELAY = (1, 3)  # секундами, для случайных пауз

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[logging.FileHandler("instagram_scraper.log"), logging.StreamHandler()]
)

# ---------------------------- Авторизация ----------------------------
def login(username: str, password: str, proxies: dict) -> requests.Session:
    session = requests.Session()
    session.proxies.update(proxies)
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0 Safari/537.36",
        "Referer": "https://www.instagram.com/accounts/login/"
    })
    logging.info("Получаем csrf токен...")
    res = session.get("https://www.instagram.com/accounts/login/", timeout=10)
    csrf = res.cookies.get("csrftoken")
    session.headers.update({"X-CSRFToken": csrf})

    logging.info("Входим в Instagram...")
    login_data = {"username": username, "password": password}
    login_res = session.post(
        "https://www.instagram.com/accounts/login/ajax/",
        data=login_data,
        timeout=10
    )
    login_res.raise_for_status()
    if login_res.json().get("authenticated"):
        logging.info("Вход успешен")
        session.headers.update({"X-CSRFToken": login_res.cookies.get("csrftoken")})
        return session
    else:
        raise Exception("Ошибка авторизации! Проверьте логин/пароль.")

# ---------------------------- Получение user_id ----------------------------
def get_user_id(session: requests.Session, username: str) -> str:
    url = f"https://www.instagram.com/{username}/?__a=1"
    res = session.get(url, timeout=10)
    res.raise_for_status()
    data = res.json()
    user_id = data["graphql"]["user"]["id"]
    logging.info(f"User ID {username} = {user_id}")
    return user_id

# ---------------------------- Сбор подписчиков ----------------------------
def get_followers(session: requests.Session, user_id: str) -> List[Dict]:
    followers = []
    has_next = True
    after = None
    query_hash = "c76146de99bb02f6415203be841dd25a"  # стабильный hash для followers

    while has_next:
        variables = {"id": user_id, "first": FOLLOWERS_PAGE_SIZE, "after": after}
        params = {"query_hash": query_hash, "variables": json.dumps(variables)}
        res = session.get("https://www.instagram.com/graphql/query/", params=params, timeout=10)
        res.raise_for_status()
        data = res.json()
        edges = data["data"]["user"]["edge_followed_by"]["edges"]
        for edge in edges:
            followers.append(edge["node"]["username"])
        page_info = data["data"]["user"]["edge_followed_by"]["page_info"]
        has_next = page_info["has_next_page"]
        after = page_info.get("end_cursor")
        logging.info(f"Собрано {len(followers)} подписчиков. has_next={has_next}")
        time.sleep(random.uniform(*REQUEST_DELAY))
    return followers

# ---------------------------- Получение данных профиля ----------------------------
def fetch_profile(session: requests.Session, username: str) -> Dict:
    url = f"https://www.instagram.com/{username}/?__a=1"
    res = session.get(url, timeout=10)
    res.raise_for_status()
    user = res.json()["graphql"]["user"]
    profile = {
        "username": user["username"],
        "full_name": user["full_name"],
        "biography": user["biography"],
        "followers_count": user["edge_followed_by"]["count"],
        "external_url": user.get("external_url")
    }
    return profile

# ---------------------------- Фильтрация по ключевым словам ----------------------------
def filter_profiles(profiles: List[Dict], keywords: List[str]) -> List[Dict]:
    filtered = []
    for profile in profiles:
        bio = profile.get("biography", "").lower()
        full_name = profile.get("full_name", "").lower()
        if any(k in bio or k in full_name for k in keywords):
            filtered.append(profile)
    logging.info(f"После фильтрации осталось {len(filtered)} профилей")
    return filtered

# ---------------------------- Извлечение Telegram ----------------------------
def extract_telegram(text: str) -> Optional[str]:
    patterns = [
        re.compile(r"(?:t\.me/|telegram\.me/)([A-Za-z0-9_]+)", re.IGNORECASE),
        re.compile(r"@([A-Za-z0-9_]{5,})")
    ]
    for pat in patterns:
        match = pat.search(text)
        if match:
            return match.group(1)
    return None

def get_telegram(profile: Dict) -> Optional[str]:
    tg = None
    if profile.get("biography"):
        tg = extract_telegram(profile["biography"])
    if not tg and profile.get("external_url"):
        try:
            res = requests.get(profile["external_url"], timeout=10)
            if res.status_code == 200:
                tg = extract_telegram(res.text)
        except Exception as e:
            logging.warning(f"Ошибка при обходе external_url {profile['external_url']}: {e}")
    return tg

# ---------------------------- Основной процесс ----------------------------
def main():
    session = login(USERNAME, PASSWORD, PROXY)
    trainer_id = get_user_id(session, TARGET_USERNAME)
    followers_usernames = get_followers(session, trainer_id)
    
    profiles = []
    processed_usernames = set()
    for uname in followers_usernames:
        if uname in processed_usernames:
            continue
        try:
            profile = fetch_profile(session, uname)
            processed_usernames.add(uname)
            profiles.append(profile)
            logging.info(f"Обработан профиль: {uname}")
            time.sleep(random.uniform(*REQUEST_DELAY))
        except Exception as e:
            logging.error(f"Ошибка при fetch_profile {uname}: {e}")
    
    filtered_profiles = filter_profiles(profiles, KEYWORDS)

    # Извлекаем Telegram
    leads = []
    for profile in filtered_profiles:
        tg = get_telegram(profile)
        lead = {
            "instagram": profile["username"],
            "full_name": profile["full_name"],
            "followers_count": profile["followers_count"],
            "telegram": tg
        }
        leads.append(lead)
        logging.info(f"Лид: {lead}")
    
    # Сохраняем результат
    with open("leads.json", "w", encoding="utf-8") as f:
        json.dump(leads, f, ensure_ascii=False, indent=2)
    logging.info(f"Собрано {len(leads)} лидов. Результат сохранён в leads.json")

if __name__ == "__main__":
    main()
