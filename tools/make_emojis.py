"""Rebuild gamemaker/emojis/emojis.json.gz: pictures for the first words that children and language learners get.

Most are Microsoft's Fluent emojis (MIT License), from the unpacked npm package @iconify-json/fluent-emoji-flat.  The
colours and the shapes are drawn here, so that all colours look alike, and all shapes too.
    python tools/make_emojis.py path/to/fluent/package
"""
import gzip
import json
import math
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "gamemaker" / "emojis" / "emojis.json.gz"

# A line is: English words | Korean words | the name of the emoji, when it is not the first English word.
# The first word is the name; the others are found too.
WORDS = {
    "animals": """
dog, puppy | 개, 강아지
cat, kitten | 고양이
rabbit, bunny | 토끼
mouse | 쥐, 생쥐
hamster | 햄스터
squirrel, chipmunk | 다람쥐 | chipmunk
hedgehog | 고슴도치
cow | 소, 젖소
bull, ox | 황소 | ox
pig | 돼지
sheep | 양 | ewe
goat | 염소
horse | 말
donkey | 당나귀
chicken, hen | 닭, 암탉
rooster | 수탉
chick | 병아리 | front-facing-baby-chick
duck | 오리
goose | 거위
turkey | 칠면조
bear | 곰
polar bear | 북극곰
panda | 판다
koala | 코알라
tiger | 호랑이
lion | 사자
leopard, cheetah | 표범, 치타
elephant | 코끼리
giraffe | 기린
zebra | 얼룩말
monkey | 원숭이
gorilla | 고릴라
hippo, hippopotamus | 하마 | hippopotamus
rhino, rhinoceros | 코뿔소 | rhinoceros
camel | 낙타 | two-hump-camel
kangaroo | 캥거루
fox | 여우
wolf | 늑대
deer | 사슴
raccoon | 너구리
otter | 수달
sloth | 나무늘보
bat | 박쥐
bird | 새
owl | 부엉이, 올빼미
eagle | 독수리
penguin | 펭귄
parrot | 앵무새
swan | 백조
flamingo | 홍학, 플라밍고
peacock | 공작
frog | 개구리
turtle, tortoise | 거북이, 거북
snake | 뱀
lizard | 도마뱀
crocodile, alligator | 악어
dinosaur, t-rex | 공룡 | t-rex
fish | 물고기
shark | 상어
whale | 고래
dolphin | 돌고래
seal | 물개, 바다표범
octopus | 문어
squid | 오징어
jellyfish | 해파리
crab | 게
lobster | 바닷가재
shrimp, prawn | 새우
butterfly | 나비
bee, honeybee | 벌, 꿀벌 | honeybee
ladybug, ladybird | 무당벌레 | lady-beetle
ant | 개미
spider | 거미
snail | 달팽이
caterpillar | 애벌레 | bug
beetle | 딱정벌레
grasshopper, cricket | 메뚜기, 귀뚜라미 | cricket
worm | 지렁이, 벌레
mosquito | 모기
fly | 파리
""",
    "feelings": """
happy, glad | 행복해요, 행복한, 기쁜, 행복 | grinning-face-with-smiling-eyes
sad | 슬퍼요, 슬픈, 슬픔 | crying-face
angry, mad | 화났어요, 화난 | angry-face
scared, afraid | 무서워요, 무서운 | fearful-face
surprised | 놀랐어요, 놀란 | astonished-face
tired | 피곤해요, 피곤한 | weary-face
sleepy | 졸려요, 졸린 | yawning-face
bored | 지루해요, 지루한, 심심해요 | unamused-face
excited | 신나요, 신난 | star-struck
worried | 걱정돼요, 걱정하는 | worried-face
nervous | 긴장돼요, 긴장한 | anxious-face-with-sweat
shy | 수줍어요, 수줍은 | smiling-face
embarrassed | 부끄러워요, 부끄러운, 창피해요 | flushed-face
confused | 헷갈려요, 혼란스러운 | confused-face
disappointed | 실망했어요, 실망한 | disappointed-face
calm, relaxed | 편안해요, 편안한 | relieved-face
okay, ok, fine | 괜찮아요, 좋아요 | slightly-smiling-face
silly | 장난스러워요, 장난스러운 | zany-face
love, in love | 사랑해요, 사랑 | smiling-face-with-heart-eyes
hungry | 배고파요, 배고픈 | face-savoring-food
sick, ill | 아파요, 아픈 | face-with-thermometer
hurt | 다쳤어요, 다친 | face-with-head-bandage
dizzy | 어지러워요, 어지러운 | face-with-spiral-eyes
hot | 더워요, 더운 | hot-face
cold | 추워요, 추운 | cold-face
""",
    "body parts": """
head, face | 머리, 얼굴 | child
eye | 눈
eyes | 두 눈
ear | 귀
nose | 코
mouth, lips | 입, 입술
tooth, teeth | 이, 치아, 이빨
tongue | 혀
arm | 팔 | flexed-biceps
hand | 손 | raised-hand
finger | 손가락 | index-pointing-up
leg | 다리
foot, feet | 발
bone | 뼈
""",
    "food": """
apple | 사과 | red-apple
banana | 바나나
orange | 오렌지, 귤 | tangerine
grapes, grape | 포도
strawberry | 딸기
watermelon | 수박
melon | 멜론
peach | 복숭아
pear | 배
pineapple | 파인애플
cherry, cherries | 체리 | cherries
lemon | 레몬
mango | 망고
kiwi | 키위 | kiwi-fruit
blueberries, blueberry | 블루베리
tomato | 토마토
carrot | 당근
potato | 감자
corn | 옥수수 | ear-of-corn
onion | 양파
cucumber | 오이
broccoli | 브로콜리
mushroom | 버섯 | brown-mushroom
bread | 빵
rice | 밥 | cooked-rice
noodles, spaghetti, pasta | 국수, 스파게티, 파스타 | spaghetti
soup | 수프, 국 | bowl-with-spoon
salad | 샐러드 | green-salad
egg | 달걀, 계란
cheese | 치즈 | cheese-wedge
butter | 버터
meat | 고기 | cut-of-meat
chicken, chicken leg | 닭고기, 치킨 | poultry-leg
sandwich | 샌드위치
hamburger, burger | 햄버거
pizza | 피자
hot dog | 핫도그
french fries, fries, chips | 감자튀김
pancakes, pancake | 팬케이크
ice cream | 아이스크림
cake, birthday cake | 케이크 | birthday-cake
cookie, biscuit | 쿠키, 과자
donut, doughnut | 도넛 | doughnut
chocolate | 초콜릿 | chocolate-bar
candy, sweets | 사탕
popcorn | 팝콘
honey | 꿀 | honey-pot
milk | 우유 | glass-of-milk
juice | 주스 | beverage-box
water | 물 | droplet
tea, green tea | 차, 녹차 | teacup-without-handle
coffee | 커피 | hot-beverage
""",
    "simple objects": """
book | 책 | closed-book
notebook | 공책, 노트
pencil | 연필
pen | 펜, 볼펜
crayon | 크레용
paintbrush, brush | 붓
paint, paints | 물감 | artist-palette
ruler | 자 | straight-ruler
scissors | 가위
paper | 종이 | page-facing-up
bag, backpack, schoolbag, school bag | 가방, 책가방 | backpack
map | 지도 | world-map
globe | 지구본 | globe-showing-asia-australia
magnifying glass | 돋보기 | magnifying-glass-tilted-left
calendar | 달력 | tear-off-calendar
newspaper | 신문
computer, laptop | 컴퓨터, 노트북 | laptop
phone, cell phone, mobile phone | 전화기, 휴대폰 | mobile-phone
camera | 카메라, 사진기
tv, television | 텔레비전 | television
radio | 라디오
clock | 시계 | three-oclock
alarm clock | 알람 시계
watch | 손목시계
door | 문
window | 창문
chair | 의자
bed | 침대
sofa, couch | 소파 | couch-and-lamp
mirror | 거울
light, light bulb | 전등, 전구 | light-bulb
flashlight, torch | 손전등
candle | 양초, 촛불
toilet | 변기, 화장실
bathtub, bath | 욕조
shower | 샤워기, 샤워
soap | 비누
toothbrush | 칫솔
sponge | 스펀지
broom | 빗자루
bucket | 양동이
basket | 바구니
trash can, bin, garbage can | 쓰레기통 | wastebasket
key | 열쇠
lock | 자물쇠 | locked
box | 상자 | package
letter, envelope | 편지, 봉투 | envelope
umbrella | 우산
bell | 종
spoon | 숟가락
fork and knife | 포크와 나이프
knife | 칼 | kitchen-knife
chopsticks | 젓가락
plate | 접시 | fork-and-knife-with-plate
teapot | 주전자, 찻주전자
hammer | 망치
saw | 톱 | carpentry-saw
ladder | 사다리
magnet | 자석
shirt, t-shirt | 셔츠, 티셔츠 | t-shirt
pants, trousers, jeans | 바지, 청바지 | jeans
shorts | 반바지
dress | 원피스, 드레스
coat, jacket | 코트, 외투
socks | 양말
shoes, shoe, sneakers | 신발, 운동화 | running-shoe
boots, boot | 부츠, 장화 | womans-boot
hat | 모자 | womans-hat
cap | 야구 모자 | billed-cap
gloves | 장갑
scarf | 목도리
glasses | 안경
sunglasses | 선글라스
ring | 반지
crown | 왕관
ball, soccer ball, football | 공, 축구공 | soccer-ball
basketball | 농구공
teddy bear | 곰 인형
robot | 로봇
balloon | 풍선
kite | 연
dice | 주사위 | game-die
puzzle | 퍼즐 | puzzle-piece
present, gift | 선물 | wrapped-gift
drum | 북
guitar | 기타
piano | 피아노 | musical-keyboard
violin | 바이올린
trumpet | 트럼펫
coin | 동전
money | 돈 | dollar-banknote
medicine | 약 | pill
bandage | 반창고 | adhesive-bandage
thermometer | 온도계
car | 자동차, 차 | automobile
bus | 버스
taxi | 택시
truck | 트럭 | delivery-truck
bicycle, bike | 자전거 | bicycle
motorcycle, motorbike | 오토바이
train | 기차 | locomotive
airplane, plane, aeroplane | 비행기
helicopter | 헬리콥터
boat, sailboat | 배, 돛단배 | sailboat
ship | 큰 배 | ship
rocket | 로켓
ambulance | 구급차
fire truck, fire engine | 소방차 | fire-engine
police car | 경찰차
tractor | 트랙터
""",
}

TAGS = {"animals": "동물", "feelings": "감정", "body parts": "몸", "colours": "colors, 색, 색깔", "shapes": "모양, 도형",
        "food": "음식", "simple objects": "things, 물건"}

COLOURS = """
red | 빨간색, 빨강 | f8312f
orange | 주황색, 주황 | ff822d
yellow | 노란색, 노랑 | fcd53f
green | 초록색, 초록, 녹색 | 00a651
light blue, sky blue | 하늘색 | 6fd3ff
blue | 파란색, 파랑 | 0074ba
purple, violet | 보라색, 보라 | 8d3fc4
pink | 분홍색, 분홍 | ff8ac4
brown | 갈색 | 7d4533
black | 검은색, 검정 | 1c1c1c
white | 흰색, 하얀색, 하양 | ffffff
gray, grey | 회색 | 9b9b9b
"""

SHAPES = """
circle | 동그라미, 원
square | 정사각형, 네모
triangle | 세모, 삼각형
rectangle | 직사각형
oval | 타원
diamond | 마름모
star | 별, 별 모양
heart | 하트
pentagon | 오각형
hexagon | 육각형
octagon | 팔각형
semicircle, half circle | 반원
crescent | 초승달 모양
cross | 십자 모양
arrow | 화살표
cube | 정육면체
"""


def corners(n: int, radius=14.0, turn=-90.0, inner=0.0, cy=16.0) -> str:
    """The path of a shape with n equal sides, or of a star when it has an inner radius."""
    count = n * 2 if inner else n
    points = [(16 + r * math.cos(a), cy + r * math.sin(a)) for i in range(count)
              for r, a in [(inner if inner and i % 2 else radius, math.radians(turn + 360 / count * i))]]
    return "M" + "L".join(f"{x:.2f} {y:.2f}" for x, y in points) + "z"


def shape(name: str) -> str:
    d = {
        "circle": "M2 16a14 14 0 1 0 28 0a14 14 0 1 0-28 0z", "square": "M4 4h24v24H4z", "rectangle": "M1.5 8h29v16h-29z",
        "triangle": corners(3, 16, cy=19), "oval": "M1.5 16a14.5 9.5 0 1 0 29 0a14.5 9.5 0 1 0-29 0z",
        "diamond": "M16 1.500L27 16L16 30.500L5 16z", "star": corners(5, 15, inner=6.2, cy=17),
        "heart": "M16 29C6 21.5 2 16.5 2 11C2 6.5 5.3 3.5 9.2 3.500C12 3.5 14.6 5 16 7.600C17.4 5 20 3.5 22.8 3.5"
                 "C26.7 3.5 30 6.5 30 11C30 16.5 26 21.5 16 29z",
        "pentagon": corners(5, 15, cy=17), "hexagon": corners(6, 14.5, 0), "octagon": corners(8, 15, 22.5),
        "semicircle": "M1.5 23a14.5 14.5 0 0 1 29 0z", "crescent": "M21 2.500A14 14 0 1 0 21 29.500A15.5 15.5 0 0 1 21 2.500z",
        "cross": "M11.5 3h9v8.500H29v9h-8.500V29h-9v-8.500H3v-9h8.500z", "arrow": "M2 12h14V5l14 11l-14 11v-7H2z",
    }
    if name == "cube":
        return '<path fill="#5cc8f7" d="M16 2L28 9L16 16L4 9z"/><path fill="#00a6ed" d="M4 9L16 16V30L4 23z"/>' \
               '<path fill="#0074ba" d="M28 9L16 16V30L28 23z"/>'
    return f'<path fill="#00a6ed" d="{d[name]}"/>'


def splash(colour: str) -> str:
    """A blot of paint."""
    blobs = [(16, 16, 9.5), (8, 9.5, 4), (16.5, 6, 3.6), (24.5, 9.5, 3.8), (26.5, 18, 3.4), (22, 25, 4), (13, 26, 3.6),
             (6, 19.5, 4), (3.6, 4.6, 1.6), (29.4, 27.4, 1.7), (4.4, 28, 1.4)]

    def circles(more: float, fill: str) -> str:
        return f'<g fill="#{fill}">' + "".join(f'<circle cx="{x}" cy="{y}" r="{r + more:.2f}"/>' for x, y, r in blobs) + "</g>"
    return circles(0, "8a8a8a") + circles(-.7, colour) if colour == "ffffff" else circles(0, colour)


def lines(text: str):
    for line in text.strip().splitlines():
        english, korean, *last = (part.strip() for part in line.split("|"))
        yield english.split(", "), korean.split(", "), last[0] if last else ""


def main():
    icons = json.loads((Path(sys.argv[1]) / "icons.json").read_text(encoding="utf-8"))["icons"]
    out, missing = [], []

    def add(group: str, name: str, english: list, korean: list, svg: str) -> None:
        out.append({"id": name, "group": group, "name": english[0], "ko": korean[0], "also": english[1:] + korean[1:],
                    "svg": svg})
    for group, text in WORDS.items():
        for english, korean, name in lines(text):
            name = name or english[0].replace(" ", "-")
            icon = icons.get(name)
            if not icon or icon.get("width", 32) != 32:
                missing.append(name)
                continue
            add(group, name, english, korean, icon["body"])
        if group == "body parts":
            for english, korean, colour in lines(COLOURS):
                add("colours", "colour-" + english[0].replace(" ", "-"), english, korean, splash(colour))
            for english, korean, _ in lines(SHAPES):
                add("shapes", "shape-" + english[0], english, korean, shape(english[0]))
    twice = sorted({e["id"] for e in out if sum(o["id"] == e["id"] for o in out) > 1})
    if missing or twice:
        sys.exit(f"Not found: {missing}  Twice: {twice}")
    for e in out:
        e["tags"] = [e["group"], *TAGS[e["group"]].split(", ")]
    print(len(out), "emojis")
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_bytes(gzip.compress(json.dumps(out, ensure_ascii=False, separators=(",", ":")).encode(), 9, mtime=0))


if __name__ == "__main__":
    main()
