"""Rebuild gamemaker/emojis/emojis.json.gz: Microsoft's Fluent emoji pictures with their English and Korean names.

Needs two unpacked npm packages (both MIT License), @iconify-json/fluent-emoji-flat and emojibase-data:
    python tools/make_emojis.py path/to/fluent/package path/to/emojibase/package
"""
import gzip
import json
import re
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "gamemaker" / "emojis" / "emojis.json.gz"
LEFT_OUT = {"middle-finger"}

# What teachers call them, where that is not one of the names that come with the emojis.
ALSO = {
    "red-apple": "apple", "soccer-ball": "football", "automobile": "car", "person-walking": "walk, walking",
    "person-running": "run, running", "person-swimming": "swim, swimming", "high-speed-train": "fast train",
    "wrapped-gift": "present, gift", "t-shirt": "shirt, clothes", "television": "tv", "mobile-phone": "phone, smartphone",
    "teacher": "teacher", "student": "student", "health-worker": "doctor, nurse, 의사, 간호사", "cook": "chef, cook",
    "farmer": "farmer", "firefighter": "fireman, fire fighter", "police-officer": "policeman, police",
    "person-in-bed": "sleep, sleeping, go to bed", "beaming-face-with-smiling-eyes": "happy", "crying-face": "sad, cry",
    "angry-face": "angry", "tired-face": "tired", "fearful-face": "scared", "hot-face": "hot", "cold-face": "cold",
    "sun": "sunny", "cloud": "cloudy", "cloud-with-rain": "rain, rainy, raining", "wind-face": "wind, windy",
    "cloud-with-snow": "snow, snowy, snowing", "cloud-with-lightning-and-rain": "storm, stormy",
    "cooked-rice": "rice", "glass-of-milk": "milk", "cup-with-straw": "juice, drink",
    "cut-of-meat": "meat, beef, steak", "poultry-leg": "chicken leg", "hot-beverage": "coffee, tea", "soft-ice-cream": "ice cream",
    "cooking": "fried egg, cooking", "graduation-cap": "graduation", "backpack": "bag, schoolbag, school bag",
    "straight-ruler": "ruler", "jeans": "trousers, pants", "running-shoe": "shoes, shoe, sneakers",
    "womans-clothes": "blouse", "billed-cap": "cap, hat", "house": "home, house", "bookmark": "bookmark",
    "blue-book": "book", "open-book": "read, reading", "writing-hand": "write, writing", "artist-palette": "paint, art, painting",
    "microphone": "sing, singing", "man-dancing": "dance, dancing", "leopard": "leopard, cheetah", "rat": "rat",
    "cow": "cow", "ox": "ox, bull", "chicken": "chicken", "rooster": "rooster", "baby-chick": "chick", "ewe": "sheep",
    "blossom": "flower", "deciduous-tree": "tree", "full-moon": "moon", "water-wave": "sea, wave, ocean",
    "nose": "nose", "mouth": "mouth", "foot": "foot, feet", "raised-hand": "hand", "leg": "leg", "eye": "eye",
    "potable-water": "tap water", "droplet": "water", "motorcycle": "motorbike", "airplane": "plane, aeroplane",
    "helicopter": "helicopter", "umbrella": "umbrella", "chair": "chair", "bed": "bed", "stethoscope": "doctor's",
    "hospital": "hospital", "school": "school", "baby": "baby", "old-man": "grandfather, grandpa",
    "old-woman": "grandmother, grandma", "ping-pong": "table tennis",
    "shallow-pan-of-food": "paella", "spaghetti": "pasta, noodles", "steaming-bowl": "ramen, noodle soup",
    "potato": "potato", "eyes": "look, eyes", "ear": "ear", "game-die": "dice", "kick-scooter": "scooter",
    "laptop": "computer, laptop", "sponge": "sponge", "video-game": "play games, game", "books": "books, library",
    "department-store": "department store, shop", "sneezing-face": "sneeze", "thermometer": "thermometer",
    "face-with-thermometer": "sick, ill, fever", "yawning-face": "sleepy", "hamburger": "burger",
    "curry-rice": "curry", "bento-box": "lunch", "fork-and-knife": "eat, eating", "birthday-cake": "cake, birthday",
    "jack-o-lantern": "halloween", "snowman": "snowman, winter", "maple-leaf": "autumn, fall", "cherry-blossom": "spring",
    "chocolate-bar": "chocolate", "pot-of-food": "soup, stew", "metro": "subway, underground", "fire-engine": "fire truck",
    "astonished-face": "surprised", "unamused-face": "bored", "coat": "jacket", "convenience-store": "store",
    "flexed-biceps": "arm, strong", "national-park": "park", "airplane-departure": "airport",
    "beach-with-umbrella": "beach, summer", "world-map": "map", "globe-showing-asia-australia": "earth, world",
}


def main():
    fluent, base = Path(sys.argv[1]), Path(sys.argv[2])

    def load(path):
        return json.loads(path.read_text(encoding="utf-8"))
    pictures = load(fluent / "icons.json")
    names = load(fluent / "chars.json")
    korean = {e["hexcode"]: e for e in load(base / "ko" / "data.json")}
    codes = [load(base / "en" / "shortcodes" / f"{kind}.json") for kind in ("github", "emojibase")]
    out, unknown = [], set(ALSO)
    for e in load(base / "en" / "data.json"):
        name = next((names[c] for c in (e["hexcode"].lower(), e["hexcode"].lower().replace("-fe0f", "")) if c in names), None)
        if not name or name in LEFT_OUT or name not in pictures["icons"]:
            continue
        unknown.discard(name)
        short = []
        for table in codes:
            found = table.get(e["hexcode"], [])
            short += [found] if isinstance(found, str) else found
        also = [*filter(None, ALSO.get(name, "").split(", ")), *(re.sub(r"\d+$", "", s).replace("_", " ") for s in short)]
        ko = korean.get(e["hexcode"], {})
        icon = pictures["icons"][name]
        out.append({"id": name, "name": e["label"], "ko": ko.get("label", ""),
                    # the last word of '빨간 사과' (red apple) is what a teacher types
                    "loose": [ko["label"].split()[-1]] if " " in ko.get("label", "") else [],
                    "also": [a for a in dict.fromkeys(also) if a != e["label"]],
                    "tags": e.get("tags", []) + ko.get("tags", []), "svg": icon["body"],
                    **({"size": icon["width"]} if icon.get("width", 32) != 32 else {})})
    print(len(out), "emojis; not found:", sorted(unknown))
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_bytes(gzip.compress(json.dumps(out, ensure_ascii=False, separators=(",", ":")).encode(), 9, mtime=0))


if __name__ == "__main__":
    main()
