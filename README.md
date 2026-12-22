# Ball Rumble

Game bi đấu bi trực tuyến viết bằng Python. Mỗi hiệp bạn chọn 1 trong 3 viên bi ngẫu nhiên lấy từ kho của mình, ngắm hướng lăn, rồi xem bi tự đánh nhau. Hết 3 tim trước là thua.

![Màn hình đăng nhập](docs/dang_nhap.jpg)

| Trận đấu | Chọn nhân vật |
|---|---|
| ![Trận đấu](docs/tran_dau.jpg) | ![Chọn nhân vật](docs/nhan_vat.jpg) |

- **Môn học:** Lập trình Python và ứng dụng (IE430403), Trường Đại học Đồng Tháp
- **Nhóm:** Lê Minh Đương (0024416868, client) · Bùi Trọng Phúc (0024419471, server)

## Cách chơi
1. Mở `1_choi_game.bat` (lần đầu tự cài thư viện), đăng ký hoặc đăng nhập. Từ lần sau chỉ cần nhấp biểu tượng **Ball Rumble** ngoài màn hình nền.
2. Một người bấm **Tạo phòng, lấy mã** và gửi mã 4 số cho bạn.
3. Người kia nhập mã, bấm **Vào**. Hai máy ở hai mạng khác nhau vẫn chơi được, chỉ cần có Internet.

Máy của Đương là máy chủ nên phải đang mở game (hoặc `2_mo_may_chu.bat` nếu muốn mở máy chủ mà không chơi) thì người khác mới vào được.

## Có gì trong game
- **1 đấu 1, 2 đấu 2, ghép trận nhanh, đấu với máy.**
- **Giải đấu 4 người:** hai trận bán kết cùng lúc, hai người thắng vào chung kết, người thua ngồi xem trực tiếp. Vô địch thêm 200 xu và 1 hộp bi (khi có từ 2 người thật).
- **Nói chuyện bằng giọng nói** trong phòng bạn bè và giải đấu: bấm **M** để mở hoặc tắt mic. Mic luôn tắt lúc mới vào, máy chủ không lưu lại tiếng. Nên đeo tai nghe để khỏi vọng.
- **Lịch sử đấu:** 50 trận gần nhất với đối thủ, tỉ số, bi đã dùng, sát thương.
- 24 loại bi, mở hộp, nâng cấp, nhiệm vụ, xếp hạng, 10 nhân vật.

| Giải đấu | Lịch sử đấu |
|---|---|
| ![Giải đấu](docs/giai_dau.jpg) | ![Lịch sử đấu](docs/lich_su.jpg) |

Phím tắt: Space khóa hướng · T chat · M mic · F11 toàn màn hình · F3 xem tốc độ hình và độ trễ

## Cấu trúc
```
1_choi_game.bat    mở game
2_mo_may_chu.bat   mở máy chủ mà không chơi (chỉ máy của Đương cần)
logo.ico           biểu tượng của game
main.py            chạy game: python main.py · chạy máy chủ: python main.py server
client/            phần giao diện (Lê Minh Đương)
    app.py         logo mở đầu, đăng nhập, sảnh, kho bi, lịch sử, phòng chờ, bảng giải đấu
    match.py       trận đấu: chọn bi, ngắm, kết quả, trò chuyện
    arena.py       vẽ hộp đấu, bi lăn, kỹ năng, hiệu ứng
    gfx.py         cửa sổ, hình, chữ, nút bấm, âm thanh
    voice.py       trò chuyện bằng giọng nói: thu, nén, trộn, phát
    net.py         kết nối, đo độ trễ, nội suy chuyển động
server/            phần máy chủ (Bùi Trọng Phúc)
    game_server.py nhận kết nối, ghép trận, gửi dữ liệu
    room.py        các bước của một trận
    cup.py         giải đấu 4 người
    battle.py      vật lý và kỹ năng 24 loại bi
    database.py    tài khoản, hộp bi, xếp hạng (SQLite)
common/            dùng chung: config.py (số liệu của game), protocol.py (gói tin TCP, WebSocket, UDP)
tests/             test_server.py 28 bài kiểm thử · thu_internet.bat đấu thử một trận qua Internet
tools/             mã nguồn vẽ hình, logo và tạo âm thanh; build.py đóng lại thành assets.zip
docs/              ảnh chụp màn hình
assets.zip         hình, phông chữ, âm thanh
```

Tài khoản và nhật ký nằm ở thư mục `BallRumble_DuLieu` bên cạnh, tách khỏi mã nguồn.

Phông chữ Baloo 2 và Titan One theo giấy phép SIL OFL. Thư viện: pygame-ce.
