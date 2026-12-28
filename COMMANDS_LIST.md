# 🌸 Sổ Tay Lệnh Của Kamisato Ayaka

Dưới đây là danh sách toàn bộ các câu lệnh (Commands) mà Ayaka hiện đang hỗ trợ, được phân loại theo từng tính năng cụ thể. Cậu nhớ sử dụng dấu chấm than `!` ở trước mỗi lệnh nhé.

## 🛠️ 1. Dịch Vụ Server & Hướng Dẫn Nhanh
- **`!poll <câu hỏi> | <lựa chọn 1> | <lựa chọn 2> [| ... tối đa 5]`** (hoặc `!binhchon`, `!vote`): Tạo bình chọn tương tác bằng nút bấm (nếu chỉ nhập câu hỏi sẽ mặc định Đồng ý / Không đồng ý).
- **`!remind <thời_gian> <nội_dung>`** (hoặc `!nhac`, `!hengio`): Đặt nhắc hẹn cá nhân bền vững (hỗ trợ `s`, `m`/`p`, `h`/`g`, `d`).
- **`!reminders`** (hoặc `!dsnhac`) & **`!delremind <id>`** (hoặc `!xoanhac`): Xem danh sách hoặc hủy nhắc hẹn cá nhân.
- **`!tempvoice [setup|off|status]`** (hoặc `!voicehub`): Quản lý kênh Hub tự tạo phòng thoại riêng (tự xóa khi trống).
- **`!vname <tên>`**, **`!vlimit <số>`**, **`!vlock`**, **`!vunlock`**: Chủ phòng thoại tạm tự đổi tên, giới hạn người hoặc khóa/mở phòng.
- **Tag `@Kamisato Ayaka <câu hỏi>`** / DM: Trợ lý Hybrid Kamisato Ayaka (có lá chắn an toàn Priority-0, đọc live ngữ cảnh đa server, trả lời tự nhiên về Server & HoYoverse bằng Groq/Cloudflare miễn phí + nhớ lịch sử `chat_history` và tự fallback về bộ NLP nội bộ khi chưa gắn key).

## 🎵 2. Trình Phát Nhạc (Music)
- **`!join`** (hoặc `!j`): Gọi Ayaka tham gia vào kênh thoại (Voice Channel) mà cậu đang có mặt.
- **`!play <từ khóa/link>`** (hoặc `!p`): Tìm kiếm và phát nhạc từ YouTube / link YouTube Music / SoundCloud. (VD: `!play nhạc lofi`)
- **`!ytm <từ khóa/link>`** (hoặc `!ytmusic`, `!ym`): Tìm và phát bản audio chính thức trên YouTube Music (Opus Passthrough / 192 kbps).
- **`!pause`**: Tạm dừng bài hát đang phát.
- **`!resume`**: Tiếp tục phát nhạc sau khi tạm dừng.
- **`!skip`** (hoặc `!s`): Bỏ qua bài hát hiện tại và chuyển sang bài tiếp theo trong hàng đợi.
- **`!stop`** (hoặc `!leave`, `!disconnect`): Dừng phát nhạc, xóa hàng đợi và rời khỏi kênh thoại.
- **`!lyrics`** (hoặc `!loibaihat`): Tìm lời bài hát cho ca khúc đang phát.

## 🌠 3. Gacha & Minigame
- **`!gacha [1|10]`** (hoặc `!quay`, `!roll`): Cầu nguyện nhân vật đa vũ trụ (Genshin Impact, Honkai: Star Rail, Zenless Zone Zero).
- **`!daily`** (hoặc `!diemdanh`): Điểm danh hằng ngày nhận 160 Nguyên Thạch (+thưởng thú cưng) và duy trì chuỗi Streak.
- **`!monthly`** (hoặc `!thang`): Nhận quà ưu đãi hằng tháng (1.600 Nguyên Thạch).
- **`!give @bạn <số_lượng>`** (hoặc `!tang`, `!chuyentien`): Tặng Nguyên Thạch cho bạn bè (tối đa **500 💎/tháng** cho mỗi người nhận khác nhau).
- **`!wheel <cược>`** (hoặc `!vongquay`, `!spin`): Vòng quay may mắn kèm GIF động (hệ số tới x5).
- **`!caro [@bạn] [cược]`** (hoặc `!xo`, `!tictactoe`): Chơi Cờ Caro 5×5 (thắng 4 ô liên tiếp) bằng nút bấm với bạn bè hoặc AI Ayaka.
- **`!coinflip <cược> [sấp/ngửa]`** (hoặc `!cf`, `!tungdongxu`): Tung đồng xu cược Nguyên Thạch.
- **`!rps <cược>`** (hoặc `!oantuti`): Chơi oẳn tù tì cược Nguyên Thạch cùng Ayaka.
- **`!trivia`** (hoặc `!dovui`): Trả lời câu hỏi HoYoverse nhận 50 Nguyên Thạch (mọi người trong kênh đều có thể tham gia).

## 🏆 4. Cấp Độ, Cửa Hàng & Bảng Xếp Hạng
- **`!rank [@user]`** (hoặc `!level`, `!capdo`): Tra cứu thẻ cấp độ (Rank Card) kèm nền theme & thú cưng đang trang bị.
- **`!shop`** (hoặc `!cuahang`, `!store`): Mở cửa hàng đổi nền thẻ `!rank`, thú cưng đồng hành và vật phẩm buff minigame.
- **`!buy <mã>`** (hoặc `!mua`): Mua vật phẩm trong cửa hàng.
- **`!bag`** (hoặc `!inventory`, `!tuido`): Xem túi đồ và các buff hiện có.
- **`!equip <mã>`** (hoặc `!trangbi`): Trang bị nền thẻ `!rank` hoặc thú cưng (`!equip none` để cất thú cưng).
- **Tương tác**: Nhận 5 EXP mỗi phút khi nhắn tin trên server; xem Bảng Xếp Hạng & Hồ Sơ đầy đủ trên Web Dashboard.

## 🎮 5. Tiện Ích HoYoverse & Xử Lý Ảnh
- **`!gs <UID>`** (hoặc `!genshin`): Tra cứu thông tin người chơi Genshin Impact. (VD: `!gs 808480599`)
- **`!hsr <UID>`** (hoặc `!starrail`): Tra cứu vé thông hành Honkai: Star Rail.
- **`!zzz <UID>`** (hoặc `!zenless`): Tra cứu hồ sơ Zenless Zone Zero.
- **`!giftcode [gs|hsr|zzz]`** (hoặc `!code`, `!redeem`): Xem Giftcode còn hạn kèm 3 nút chuyển game (`🌍 Genshin` / `🚂 HSR` / `📼 ZZZ`) và link đổi nhanh. Bot cũng **tự động quét mỗi 60 phút** và báo code mới vào `#code-game`.
- **`!hoyoreset`** (hoặc `!resetgame`, `!lichgame`): Đồng hồ đếm ngược Reset Ngày / Tuần / Tháng (server Asia).
- **`!filter <blur|contour|emboss|bw>`** (hoặc `!boloc`): Áp dụng bộ lọc cho ảnh đính kèm.

## ⚙️ 6. Hệ Thống & Chào Mừng
- **`!ping`**: Kiểm tra độ trễ kết nối của Ayaka.
- **`!sysinfo`** (hoặc `!hardware`, `!status`): Kiểm tra trạng thái phần cứng của máy chủ (CPU, RAM, ổ cứng).
- **`!help`** (hoặc `!trogiup`, `!h`): Hiển thị menu hướng dẫn tương tác.
- **`!testwelcome`** *(Chỉ chủ bot)*: Xem trước thiệp chào mừng thành viên mới tại kênh hiện tại.
- **`!testalarm [6am|10pm|all]`** *(Chỉ chủ bot)*: Gửi thử bản tin cố định 06:00 sáng hoặc 22:00 tối vào `#bản-tin-hiệp-hội-yashiro`.
- **`!checkcode`** *(Chỉ chủ bot)*: Quét kiểm tra Giftcode mới của cả 3 game (Genshin / HSR / ZZZ) ngay lập tức.

---
*Lưu ý: Để sử dụng lệnh nhạc, cậu cần tham gia một kênh thoại trước. Với lệnh `!filter`, hãy đính kèm hoặc Reply tin nhắn có ảnh tương ứng.*
