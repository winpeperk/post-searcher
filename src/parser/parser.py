import json
import time
import os
import requests
from dotenv import load_dotenv

load_dotenv()

VK_TOKEN = os.getenv("VK_TOKEN")
if not VK_TOKEN:
    raise RuntimeError("VK_TOKEN не найден.")

API_VERSION = "5.199"
DOMAIN = "overhear"
TOTAL_POSTS = 10000
BATCH = 100


def fetch_wall_posts(domain: str, token: str, total: int, batch: int = 100):
    posts = []
    offset = 0

    while len(posts) < total:
        resp = requests.get(
            "https://api.vk.com/method/wall.get",
            params={
                "domain": domain,
                "count": batch,
                "offset": offset,
                "access_token": token,
                "v": API_VERSION,
            },
            timeout=10,
        ).json()

        if "error" in resp:
            print("Ошибка VK API:", resp["error"])
            break

        items = resp["response"]["items"]
        if not items:
            break

        for it in items:
            if it.get("is_pinned"):
                continue
            text = (it.get("text") or "").strip()
            if not text:
                continue
            posts.append(
                {
                    "id": it["id"],
                    "date": it["date"],
                    "text": text,
                    "url": f"https://vk.com/wall{it['owner_id']}_{it['id']}",
                }
            )

        print(f"Собрано постов: {len(posts)} (offset={offset})")

        offset += batch
        time.sleep(0.34)

    return posts[:total]


def main():
    posts = fetch_wall_posts(DOMAIN, VK_TOKEN, TOTAL_POSTS, BATCH)

    out_path = "./src/parser/vk_posts.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(posts, f, ensure_ascii=False, indent=2)

    print(f"Всего сохранено {len(posts)} постов в {out_path}")


if __name__ == "__main__":
    main()