"""Hằng số, danh sách bi và bảng kinh tế dùng chung cho server và client của Ball Rumble."""

from __future__ import annotations

import os

# Dữ liệu người chơi để riêng ngoài thư mục code, nhờ vậy nộp cả thư mục code mà không lộ tài khoản.
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(os.path.dirname(ROOT), "BallRumble_DuLieu")


def data(name: str) -> str:
    """Đường dẫn một file dữ liệu; tự tạo thư mục khi cần."""
    os.makedirs(DATA, exist_ok=True)
    return os.path.join(DATA, name)


GAME_NAME = "Ball Rumble"
VERSION = "1.1"

# ---- mạng
PORT = 5090                              # TCP / WebSocket và UDP dùng chung số cổng
DISCOVERY_PORT = 5091                    # UDP broadcast tìm máy chủ trong LAN
TUNNEL = "ball-pc"                       # tên đường hầm Cloudflare trên máy chủ
HOST_MARK = "may_chu"               # máy nào có file này là máy chủ: mở game thì tự mở luôn đường Internet
DISCOVERY_MAGIC = b"BALLRUMBLE?1"
PUBLIC_SERVER = "ball.mingdcode.cloud"     # tên miền để chơi qua Internet (Cloudflare Tunnel)
MAX_PACKET = 256 * 1024
IDLE_TIMEOUT = 20.0

# ---- vòng lặp
TICK = 30                                # số ảnh chụp gửi đi mỗi giây
DT = 1.0 / TICK
SUBSTEPS = 2                             # mỗi nhịp chia nhỏ để bi không xuyên qua nhau
INTERP_DELAY = 0.10                      # client vẽ trễ 100 ms để nội suy mượt

# ---- trận đấu
HEARTS = 3                               # mỗi người 3 tim, thua một hiệp mất 1 tim
MAX_ROUNDS = 9
PICK_TIME = 20.0                         # chọn 1 trong 3 bi ngẫu nhiên lấy từ kho của mình
AIM_TIME = 12.0                          # kéo chuột ngắm hướng lăn rồi khóa
COUNTDOWN = 3.2
ROUND_TIME = 60.0
STORM_AT = 25.0                          # từ giây này mọi đòn mạnh dần và cả hai cùng mất máu
ROUND_END_TIME = 5.0
RESULT_TIME = 25.0
QUEUE_BOT_AFTER = 10.0                   # chờ quá lâu thì ghép với máy
MAX_ROOMS = 40
MODES = {"1v1": "1 đấu 1", "2v2": "2 đấu 2", "cup": "Giải đấu"}

# ---- giải đấu 4 người: hai trận bán kết cùng lúc, hai người thắng vào chung kết, người thua ngồi xem
CUP_WAIT = 7.0                           # xem bảng đấu trước mỗi vòng
CUP_RESULT = 6.0                         # xem kết quả từng trận trong giải
CUP_PODIUM = 25.0
CUP_PRIZE = {1: 200, 2: 100}             # xu thưởng thêm cho vô địch, á quân; chỉ có một người thật thì còn một nửa
HISTORY_KEEP = 50                        # mỗi tài khoản lưu bấy nhiêu trận gần nhất

# ---- trò chuyện bằng giọng nói (chỉ trong phòng bạn bè)
VOICE_RATE = 16000                       # mẫu mỗi giây, một kênh
VOICE_CHUNK = 512                        # mỗi gói 32 ms
VOICE_PER_SEC = 45                       # gửi nhanh hơn mức này là bất thường, máy chủ bỏ bớt

# ---- sàn đấu vuông có tường bao (nhìn từ trên, đơn vị mét)
HALF = 8.0
BALL_R = 1.0
HP_SHOW = 5.0                            # máu hiện trên bi = máu trong phép tính / 5 (cỡ 90–145)
START_X = 5.2

# ---- độ hiếm
RARITY = {
    "common": dict(name="Thường", color="#9FB3C8", box=52.0, refund=20),
    "rare": dict(name="Hiếm", color="#38BDF8", box=30.0, refund=40),
    "epic": dict(name="Sử thi", color="#C084FC", box=13.0, refund=90),
    "legend": dict(name="Huyền thoại", color="#FBBF24", box=4.0, refund=250),
    "myth": dict(name="Thần thoại", color="#FB4D6D", box=1.0, refund=600),
}
RARITIES = list(RARITY)


def _b(name, rarity, color, hp, atk, speed, skill, desc, cd=0.0, mass=1.0, title=""):
    return dict(name=name, rarity=rarity, color=color, hp=hp, atk=atk, speed=speed, skill=skill, desc=desc, cd=cd, mass=mass,
                title=title)


# hp: máu, atk: sát thương mỗi lần va chạm, speed: tốc độ lăn (m/s), cd: hồi kỹ năng (giây)
BALLS = {
    "sat": _b("Bi Sắt", "common", "#AEB9C7", 715, 43, 8.6, "Giáp thép", "Nặng, húc văng đối thủ và giảm 15% sát thương nhận vào", mass=1.8),
    "gai": _b("Bi Gai", "common", "#7BC74D", 655, 43, 9.0, "Phản đòn", "Trả lại 35% sát thương va chạm cho kẻ đâm vào"),
    "caosu": _b("Bi Cao Su", "common", "#FF7AB6", 615, 43, 9.4, "Càng nảy càng đau", "Mỗi lần nảy tường tăng 18% sát thương cho cú đâm kế tiếp"),
    "rau": _b("Bi Rau Má", "common", "#4ADE80", 625, 39, 9.0, "Mát lành", "Tự hồi 1,8 máu mỗi giây"),
    "phitieu": _b("Bi Phi Tiêu", "common", "#94A3B8", 465, 27, 9.6, "Phi tiêu", "Ném một phi tiêu nảy tường về phía đối thủ", 1.3),
    "nuocda": _b("Bi Nước Đá", "common", "#7DD3FC", 715, 45, 9.0, "Lạnh cóng", "Va chạm làm đối thủ chậm lại, đâm bi đang chậm đau thêm 45%"),

    "ot": _b("Bi Ớt", "rare", "#EF4444", 545, 35, 10.0, "Đường lửa", "Để lại vệt lửa, ai cán qua sẽ bị bỏng", 0.34),
    "noc": _b("Bi Nọc Rắn", "rare", "#A3E635", 650, 29, 9.4, "Ngấm độc", "Mỗi va chạm cộng một lớp độc, tối đa 6 lớp"),
    "lienthanh": _b("Bi Liên Thanh", "rare", "#F59E0B", 480, 27, 9.0, "Xả đạn", "Bắn liền 7 viên đạn về phía đối thủ", 3.0),
    "min": _b("Bi Mìn", "rare", "#64748B", 470, 29, 9.2, "Rải mìn", "Thả mìn trên đường lăn, đối thủ chạm vào là nổ", 2.1),
    "rua": _b("Bi Mai Rùa", "rare", "#22A06B", 650, 42, 8.4, "Rụt mai", "Mai cứng chặn hoàn toàn sát thương trong 1,5 giây", 5.0, 1.4),
    "namcham": _b("Bi Nam Châm", "rare", "#F43F5E", 620, 41, 9.0, "Hút lại", "Hút đối thủ về phía mình, cú đâm lúc hút đau gấp rưỡi", 4.0),

    "dia": _b("Bi Đỉa", "epic", "#BE123C", 555, 42, 9.6, "Hút máu", "Hồi máu bằng 65% sát thương va chạm gây ra"),
    "set": _b("Bi Sét", "epic", "#FACC15", 455, 26, 9.8, "Sét đánh", "Phóng tia sét trúng ngay đối thủ và làm tê liệt", 2.6),
    "laser": _b("Bi Tia Sáng", "epic", "#22D3EE", 605, 34, 8.8, "Quét laser", "Quét một tia laser quanh mình", 4.4),
    "phanthan": _b("Bi Phân Thân", "epic", "#A78BFA", 665, 42, 9.4, "Đẻ bi con", "Khi còn 70% và 35% máu, tách ra hai bi con cùng đánh"),
    "bongdem": _b("Bi Bóng Đêm", "epic", "#6D5BD0", 595, 42, 9.8, "Áp sát", "Biến mất rồi hiện ra sau lưng đối thủ, đâm một cú cực mạnh", 3.8),
    "vetinh": _b("Bi Vệ Tinh", "epic", "#60A5FA", 565, 31, 9.0, "Ba vệ tinh", "Ba quả cầu nhỏ bay quanh, quệt trúng đối thủ liên tục"),

    "hoden": _b("Bi Hố Đen", "legend", "#7C3AED", 455, 29, 9.0, "Hố đen", "Mở hố đen hút và nghiền mọi đối thủ bên trong", 5.6),
    "rong": _b("Bi Rồng Lửa", "legend", "#FB6A2C", 450, 30, 9.4, "Cầu lửa", "Phun cầu lửa đuổi theo mục tiêu rồi phát nổ", 2.9),
    "baotuyet": _b("Bi Bão Tuyết", "legend", "#BAE6FD", 630, 39, 9.0, "Đóng băng", "Tỏa vòng băng giá, đóng băng đối thủ trong 1 giây", 4.8),
    "dongho": _b("Bi Đồng Hồ", "legend", "#EAB308", 560, 40, 9.4, "Quay ngược", "Trả máu của mình về 3 giây trước và làm chậm đối thủ", 6.0),

    "thienthach": _b("Bi Thiên Thạch", "myth", "#F97316", 680, 41, 9.4, "Mưa thiên thạch", "Gọi ba thiên thạch rơi xuống chỗ đối thủ", 4.4),
    "phuonghoang": _b("Bi Phượng Hoàng", "myth", "#FF8A1F", 440, 33, 9.8, "Tái sinh", "Va chạm gây bỏng. Lần đầu hết máu thì nổ tung và sống lại"),
}
BALL_IDS = list(BALLS)
STARTERS = ("sat", "caosu", "phitieu", "gai")

# ---- hợp nhất bi trùng để lên cấp
LEVEL_COPIES = (1, 2, 4, 8, 16)          # tổng số bản cần có để đạt cấp 1..5
LEVEL_BONUS = 0.03                       # mỗi cấp thêm 3% máu và sát thương

# ---- xu, ngọc và hộp bi (tất cả kiếm trong game, không dùng tiền thật)
START_COINS, START_GEMS = 300, 10
BOX_PRICE = 150
BOX10_PRICE = 1350
REROLL_GEMS = 2                          # đổi 3 bi khác trong lúc chọn, mỗi hiệp một lần
PITY = {"epic": 10, "legend": 50}        # chậm nhất bấy nhiêu hộp phải có bi từ bậc này trở lên
COINS_WIN, COINS_LOSE = 100, 20
XP_WIN, XP_LOSE = 50, 25
LEVEL_GEMS = 3                           # lên cấp người chơi: tặng một hộp bi và 3 ngọc
DAILY = (150, 200, 250, 300, 350, 400, 600)   # quà điểm danh 7 ngày liên tiếp
QUESTS = {
    "play": dict(name="Chơi 5 trận", goal=5, coins=100, gems=1),
    "win": dict(name="Thắng 3 trận", goal=3, coins=100, gems=1),
    "friend": dict(name="Đấu với bạn bè 1 trận", goal=1, coins=100, gems=2),
}
GIFTS = ((5, 50), (15, 75), (30, 100), (60, 175))        # quà online: (phút chơi trong ngày, xu)
FINISHERS = {                            # hiệu ứng khi bi của mình kết liễu đối thủ, mua bằng xu
    "lua": dict(name="Lửa đỏ", price=0, colors=("#FF8A3D", "#FF4B2B", "#FFD166")),
    "sen": dict(name="Hoa sen", price=400, colors=("#FF8FC7", "#FFC2E2", "#FFF1F8")),
    "phaogiay": dict(name="Pháo giấy", price=400, colors=("#FB4D6D", "#FBBF24", "#38BDF8", "#4ADE80")),
    "bang": dict(name="Băng vỡ", price=700, colors=("#BAE6FD", "#7DD3FC", "#FFFFFF")),
    "ngocluc": dict(name="Lục bảo", price=700, colors=("#34D399", "#A7F3D0", "#10B981")),
    "nganha": dict(name="Ngân hà", price=1200, colors=("#A78BFA", "#F0ABFC", "#60A5FA", "#FFFFFF")),
}
TROPHY_WIN, TROPHY_LOSE, TROPHY_BOT = 25, -15, 8

# ---- nhân vật chibi đứng hai bên hộp đấu
LOOKS = ("Tí", "Mai", "Đạt", "Bông", "Khoa", "Ngân", "Tám", "Vy", "Đương", "Phúc")
LOOK_ORDER = (8, 9, 0, 1, 2, 3, 4, 5, 6, 7)       # thứ tự hiện trong bảng chọn: hai tác giả đứng đầu
LOOK_LETTER = (8, 9)                              # áo có in chữ nên không lật gương

NAME_MIN, NAME_MAX, PASS_MIN, CHAT_MAX = 3, 16, 6, 120
TEAM_COLORS = ("#38BDF8", "#FB4D6D")


def level_of(copies: int) -> int:
    return sum(copies >= n for n in LEVEL_COPIES)


def stat_scale(level: int) -> float:
    return 1 + LEVEL_BONUS * max(0, level - 1)


def xp_need(level: int) -> int:
    """Kinh nghiệm cần để từ cấp người chơi này lên cấp kế tiếp."""
    return 80 + 40 * level


def by_rarity(r: str) -> list:
    return [k for k, b in BALLS.items() if b["rarity"] == r]
