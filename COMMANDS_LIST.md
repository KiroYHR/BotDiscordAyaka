# 🌸 Sổ Tay Lệnh Của Kamisato Ayaka

Dưới đây là danh sách toàn bộ các câu lệnh (Commands) mà Ayaka hiện đang hỗ trợ, được phân loại theo từng tính năng cụ thể. Cậu nhớ sử dụng dấu chấm than `!` ở trước mỗi lệnh nhé.

## 🗣️ 1. Giao Tiếp & Trò Chuyện (AI Chat)
- **Tag tên bot (`@Kamisato Ayaka <nội dung>`)**, **Reply** tin nhắn của Ayaka, hoặc **nhắn tin riêng (DM)**: Trò chuyện tự do với Ayaka kèm trí nhớ theo từng kênh.
- **`!reset`** (hoặc `!clear`): Xóa trí nhớ AI ở cuộc trò chuyện hiện tại để bắt đầu chủ đề mới.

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
- **`!daily`** (hoặc `!diemdanh`): Điểm danh hằng ngày nhận điểm Hảo Cảm và 160 Nguyên Thạch (+thưởng thú cưng).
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
- **`!reset_exp_all`** *(Quản trị viên)*: Đặt lại toàn bộ điểm EXP trên server.

## 🎮 5. Tra Cứu Game (HoyoLab)
- **`!gs <UID>`** (hoặc `!genshin`): Tra cứu thông tin người chơi Genshin Impact. (VD: `!gs 808480599`)
- **`!hsr <UID>`** (hoặc `!starrail`): Tra cứu vé thông hành Honkai: Star Rail.
- **`!zzz <UID>`** (hoặc `!zenless`): Tra cứu hồ sơ Zenless Zone Zero.

## 📚 6. AI Đọc Tài Liệu & Xử Lý Ảnh
- **`!askpdf [câu hỏi]`** (hoặc `!doc`, `!hoitailieu`): Đọc và phân tích tài liệu đính kèm (PDF, TXT, DOCX, CSV...).
- **`!summary [số tin]`** (hoặc `!tomtat`, `!hongbien`): Tóm tắt 5–200 tin nhắn gần nhất trong kênh (mặc định 50).
- **`!filter <blur|contour|emboss|bw>`** (hoặc `!boloc`): Áp dụng bộ lọc cho ảnh đính kèm.

## ⚙️ 7. Hệ Thống & Chào Mừng
- **`!ping`**: Kiểm tra độ trễ kết nối của Ayaka.
- **`!sysinfo`** (hoặc `!hardware`, `!status`): Kiểm tra trạng thái phần cứng của máy chủ (CPU, RAM, ổ cứng).
- **`!help`** (hoặc `!trogiup`, `!h`): Hiển thị menu hướng dẫn tương tác.
- **`!testwelcome`** *(Quản trị viên)*: Xem trước thiệp chào mừng thành viên mới tại kênh hiện tại.

---
*Lưu ý: Để sử dụng lệnh nhạc, cậu cần tham gia một kênh thoại trước. Với lệnh `!filter` và `!askpdf`, hãy đính kèm hoặc Reply tin nhắn có file/ảnh tương ứng.*
