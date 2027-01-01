# 🌸 Báo Cáo Tổng Kết Dự Án: Kamisato Ayaka Bot

Đây là tài liệu tóm tắt chi tiết toàn bộ các tính năng và hệ thống mà chúng ta đã dày công xây dựng từ những viên gạch đầu tiên cho đến nay (Hoàn tất Giai đoạn 18).

---

## 🟢 Giai Đoạn 1: Nền Tảng Cốt Lõi (Core Features)
*Xây dựng hình hài và những kỹ năng cơ bản nhất cho Ayaka.*

- **Cấu trúc Module hóa (Cogs Architecture)**: Phân chia code thành các tệp riêng biệt để dễ quản lý (`music_cog`, `sys_cog`, `game_cog`, `image_cog`).
- **Trí tuệ nhân tạo (AI Chat)**: 
  - Tích hợp **Google Gemini Flash**.
  - Truyền prompt hệ thống để bot nhập vai hoàn hảo vào nhân vật Kamisato Ayaka (Genshin Impact).
- **Trình Phát Nhạc (Music Player)**: 
  - Sử dụng `yt-dlp` và `FFmpeg` để phát nhạc từ YouTube.
  - Các lệnh quản lý nhạc cơ bản: `!play`, `!skip`, `!stop`, `!pause`, `!resume`, `!join`.
- **Đa dụng (Utilities)**:
  - **Giám sát hệ thống**: Lệnh `!sysinfo` kiểm tra CPU, RAM máy chủ.
  - **Tra cứu Game (HoyoLab API)**: Các lệnh `!gs`, `!hsr`, `!zzz` để tra cứu thông tin thẻ người chơi.
  - **Xử lý hình ảnh AI**: Lệnh `!rmbg` (tách nền), `!filter` (áp dụng bộ lọc màu).

---

## 🟡 Giai Đoạn 2: AI Nâng Cao & RAG (Retrieval-Augmented Generation)
*Nâng cấp trí não, giúp Ayaka có thể đọc hiểu tài liệu phức tạp.*

- **Cập nhật SDK**: Tiên phong nâng cấp toàn bộ mã nguồn AI sang thư viện `google-genai` mới nhất của Google.
- **RAG - Đọc hiểu PDF (`rag_cog.py`)**: 
  - Tích hợp tính năng `!askpdf`.
  - Ayaka có thể đọc các tệp PDF do người dùng tải lên và trả lời các câu hỏi chuyên sâu dựa trên nội dung tệp.
- **Tóm Tắt Khung Chat (`!summary`)**: 
  - Khả năng đọc hàng trăm tin nhắn cũ trong kênh và tóm tắt lại với giọng điệu hài hước, dễ thương của một "bản tin thời sự".

---

## 🔵 Giai Đoạn 3: Tối Ưu Hóa & Trí Nhớ Vĩnh Cửu (Database & Gamification)
*Thay thế bộ nhớ tạm thời bằng cơ sở dữ liệu thực thụ và tăng tính tương tác.*

- **Tích hợp SQLite (`database.py`)**: 
  - Chuyển toàn bộ ngữ cảnh trò chuyện (Context) từ bộ nhớ RAM sang file cơ sở dữ liệu `ayaka_data.db`.
  - Đảm bảo Ayaka không bao giờ quên những gì cậu nói, kể cả khi bot bị khởi động lại hay mất điện.
- **Hệ Thống Cấp Độ (EXP & Leveling)**: 
  - Viết mới `level_cog.py`.
  - Người dùng nhắn tin sẽ tự động được cộng Kinh Nghiệm (EXP) và lên cấp.
  - Cung cấp lệnh `!rank` kèm theo thẻ hiển thị Cấp độ, tiến trình phần trăm dạng thanh (Progress Bar) siêu trực quan.

---

## 🟣 Giai Đoạn 4: Trải Nghiệm Hoàn Hảo (Lyrics & Anti-Crash)
*Giải quyết những vấn đề khó chịu nhất và hoàn thiện tính năng giải trí.*

- **Khiên Chống Quá Tải (Auto-Retry)**: 
  - Khắc phục triệt để lỗi `503 Service Unavailable` từ Google API.
  - Xây dựng vòng lặp ngầm tự động thử kết nối lại tối đa 3 lần với khoảng cách 2 giây. Người dùng sẽ không còn thấy tin nhắn báo lỗi khó chịu mà chỉ thấy bot gõ phím lâu hơn bình thường.
- **Đồng Bộ Lời Bài Hát (`!lyrics`)**: 
  - Tích hợp thành công Web API **LRCLIB** mã nguồn mở.
  - Gõ lệnh `!lyrics` để Ayaka tự động tìm kiếm tên bài hát đang phát và in lời bài hát trực tiếp lên Discord (không gây lỗi trên Windows như thư viện cũ).

---

## 🌐 Giai Đoạn 5: Web Dashboard (Giao Diện Quản Lý)
*Cửa sổ tâm hồn và trung tâm điều khiển của hệ thống.*

- **Xây dựng Web Server (`web_dashboard.py`)**: 
  - Khởi tạo hệ thống máy chủ nội bộ siêu tốc bằng thư viện bất đồng bộ `aiohttp` chạy ngầm (Port 928) song song cùng với bot Discord.
- **Giao Diện Độc Quyền (UI/UX)**: 
  - Thiết kế trang quản lý độc quyền mang phong cách của Tiểu Thư Kamisato (Màu Xanh Lục Lam dịu nhẹ, Background kính Glassmorphism, Chữ ký "Ayaka" bay bổng).
  - Áp dụng các kỹ thuật thiết kế bậc cao như Linear-gradient mask-image, Mix-blend-mode (Multiply) để khử viền sắc cạnh và hòa trộn model Ayaka hoàn hảo vào Background như một nghệ thuật.
- **Hiệu Ứng Bất Tận & Tâm Trạng (`app.js`)**: 
  - Giao diện tràn đầy "sức sống" nhờ hiệu ứng tuyết rơi (`❄️`) và hoa anh đào lả lướt (`🌸`) rơi tự do (được tạo ngẫu nhiên hoàn toàn bằng Javascript).
  - Tích hợp khu vực "Tâm trạng ngẫu nhiên": Cứ mỗi 10 giây, Ayaka sẽ đổi trạng thái cảm xúc (dùng kho Emoji độc quyền do người dùng cung cấp) kèm theo câu thoại tâm trạng cực kỳ dễ thương.
- **Giám Sát Tức Thời (Real-time Polling)**:
  - Tự động gọi API ngầm (`/api/status` và `/api/music`) mỗi 3 giây để lấy Độ trễ (Ping), số lượng User, số Server, và danh sách các bài nhạc Ayaka đang phát, cập nhật động lên Web mà không hề gây chớp giật trang.

---

## ☁️ Giai Đoạn 6: Đưa Ayaka Lên Đám Mây (Cloud Deployment) & Báo Thức
*Biến Ayaka thành một thực thể sống 24/7 độc lập hoàn toàn khỏi máy tính cá nhân.*

- **Cơ sở dữ liệu đám mây (Supabase PostgreSQL)**:
  - Nâng cấp từ SQLite cục bộ lên PostgreSQL trên Supabase.
  - Chỉnh sửa hệ thống Level (`level_cog`) và Ký ức (`ai_brain`) để lưu trữ dữ liệu an toàn, không bị mất khi Render khởi động lại.
- **Triển khai máy chủ Render (Web Service)**:
  - Chạy bot qua Docker trên nền tảng đám mây Render.
  - Sử dụng chiến thuật **UptimeRobot** "gõ cửa" Web Dashboard mỗi 5 phút để giữ cho bot không bao giờ bị tắt ngấm (Sleep state).
- **Sửa Lỗi Tương Thích & Bypass YouTube**:
  - Viết cơ chế Fallback: Tự động chuyển từ tìm nhạc trên YouTube sang **SoundCloud** khi gặp lỗi bị chặn IP máy chủ đám mây (403 Forbidden).
  - Khắc phục lỗi thiếu dữ liệu `ZoneInfo` trên môi trường Linux siêu nhẹ và thiết lập hệ thống định vị thời gian chuẩn xác bằng UTC+7.
- **Trợ lý Báo Thức (Scheduled Tasks)**:
  - Khởi tạo chức năng hẹn giờ `daily_greeting`. 
  - Đúng 6h sáng và 10h tối mỗi ngày, Ayaka sẽ tự sử dụng bộ não AI (Gemini) để viết một thông điệp dễ thương vào kênh `bản-tin-hiệp-hội-yashiro`.

---

## 📅 Giai Đoạn 7: Lập Trình Lịch Trình Qua Web (Web Scheduling & Resilience)
*Giao quyền quản lý thời gian và báo thức trực tiếp cho người dùng thông qua giao diện Web.*

- **Quản lý Lịch Trình Tùy Chỉnh**:
  - Xây dựng API và giao diện Web cho phép người dùng thêm/xóa lịch nhắc nhở tùy chỉnh (chọn máy chủ, kênh, giờ phút, lời nhắc, báo thời tiết).
  - Áp dụng kỹ thuật Glassmorphism Modal UI do tự thiết kế để thay thế hoàn toàn cảnh báo `alert` thô cứng của trình duyệt.
- **Tách biệt kịch bản thông minh**:
  - **Báo thức 6h sáng**: Cố định báo thức tổng hợp thời tiết 3 miền (Bắc-Trung-Nam) mỗi 6h sáng vào kênh bản tin.
  - **Nhắc nhở cá nhân**: Kích hoạt chính xác tới từng phút theo yêu cầu của người dùng, lược bỏ văn phong cố định ngày giờ để tập trung vào lời nhắc.
- **Độ tin cậy tuyệt đối (Resilience)**:
  - Bổ sung hệ thống **Tin nhắn dự phòng (Fallback)**: Đảm bảo báo thức luôn kêu đúng giờ bằng tin nhắn cơ bản kể cả khi Google AI bị sập hoàn toàn.
  - Bọc bảo vệ vòng lặp vô tận (Try-Catch Loop): Ngăn chặn nguy cơ vòng lặp đếm thời gian bị crash do mất kết nối Database.
  - Triển khai thuật toán **Exponential Backoff** cho `ai_brain` để lách qua giới hạn chặn băng thông (503/429) của máy chủ Google.

---

## 🎮 Giai Đoạn 8: Nâng Cấp Tương Tác & Hệ Thống Xếp Hạng (Gamification & UI)
*Biến bot thành một nhân vật có chiều sâu thông qua hệ thống thăng cấp và giao diện menu tiện lợi.*

- **Hệ thống Cấp Độ (Gamification)**:
  - Tích hợp cơ chế điểm kinh nghiệm (EXP) chống spam: Mỗi phút nhận 5 EXP cố định cho các tin nhắn thường.
  - Thuật toán lên cấp độ khó tăng dần: Mỗi cấp độ tiếp theo yêu cầu thêm 50 EXP (ví dụ: Lv1->2 cần 100, Lv2->3 cần 150, Lv3->4 cần 200).
  - Tích hợp Bảng Phong Thần trực tiếp vào **Web Dashboard** sử dụng SPA (Single Page Application) và thiết kế Glassmorphism để đồng bộ giao diện.
- **Menu Lựa Chọn Tương Tác (Dropdown UI)**:
  - Cải tiến lệnh `!help` thô sơ thành một Menu Dropdown tương tác hiện đại bằng `discord.ui.Select`.
- **Gợi Ý Âm Nhạc Bằng SoundCloud**:
  - Viết lại module Music để khắc phục triệt để lỗi giới hạn (Rate Limit) của YouTube. Sử dụng **SoundCloud** làm nền tảng tìm kiếm dự phòng và gợi ý bài hát tương tự.
  - Tích hợp danh sách "Bài Hát Tương Tự" (AutoPlay) trực tiếp vào Menu Dropdown giúp người dùng thêm nhanh 5 bài hát gợi ý.

---

## 🛠️ Giai Đoạn 9: Bảo Trì & Ổn Định Trí Nhớ Đám Mây
*Đảm bảo hệ thống vận hành hoàn hảo không gặp lỗi (Bugs) khi chuyển dịch môi trường.*

- **Sửa Lỗi Đồng Bộ Phiên Đăng Nhập (Sessions)**:
  - Khắc phục lỗi Cookie phiên đăng nhập của người dùng bị xóa sau mỗi lần Render khởi động lại bằng cách chuyển dữ liệu `SESSIONS` từ RAM sang bảng `web_sessions` trong PostgreSQL.
- **Quy Hoạch Cấu Trúc Mã Nguồn (Refactor)**:
  - Tách bạch cấu trúc bot thành các thư mục chuẩn mực: `core/`, `cogs/`, `web/`, và `data/` giúp dễ dàng quản lý hệ thống mã nguồn ngày càng khổng lồ.

---

## 🌸 Giai Đoạn 10: Trợ Lý Ảo Trên Web (Live2D/3D Web Companion) (Tạm Dừng)
*Mang Ayaka bước ra khỏi những dòng tin nhắn khô khan.*

- **Thiết Kế Không Gian Đồng Hành**:
  - Bổ sung Tab "Đồng Hành" vào giao diện Web với khả năng tải trực tiếp các mô hình tương tác (Live2D/3D).
  - Tích hợp tính năng Điểm Danh hằng ngày theo chuỗi tương tác (Streak).
- **Tạm Dừng & Gỡ Bỏ**: Do các vấn đề về CORS, hiệu năng và thiếu mô hình phù hợp, toàn bộ phần Đồng Hành Live2D/Pixel Art và chỉ số Độ Hảo Cảm đi kèm đã được gỡ bỏ hoàn toàn khỏi giao diện Web và lệnh `!daily`.

---

## 🎭 Giai Đoạn 11: Trợ Lý Ảo Trên Web & Minigame Pixel Art (Tạm Dừng)
*Khát vọng mang Ayaka bước ra khỏi những dòng tin nhắn khô khan.*

- **Khởi Khảo**: Ban đầu, chúng ta đã tiến hành thử nghiệm đưa các mô hình Live2D/3D (ThreeJS) và sau đó là tạo một Minigame RPG Pixel Art 2D (Sử dụng Tiled Map) lên giao diện Web Dashboard để người dùng có thể tương tác trực tiếp với Ayaka.
- **Tạm Dừng**: Do những khó khăn khách quan về việc thiết kế đồ họa (không có sẵn Model bản quyền, khó khăn trong việc tạo Sprite Sheet di chuyển 4 hướng đồng nhất bằng AI/phần mềm), toàn bộ dự án "Đồng Hành" (Companion) tạm thời được đóng băng và cất vào kho. 
- **Quyết Định**: Tab "Đồng Hành" trên Website đã được ẩn đi. Chúng ta sẽ quay trở lại với nó trong tương lai khi có đủ tài nguyên đồ họa. Hiện tại, Bot sẽ tập trung phát triển các tính năng tương tác thực tế và thú vị khác trên nền tảng Discord!

---

## 🌟 Giai Đoạn 12: Hệ Sinh Thái HoYoverse, Kinh Tế, Minigame, Âm Thanh Hi-Fi & Web Dashboard Toàn Diện (Hoàn Thành)
*Mở rộng toàn diện từ bot trò chuyện/nhạc thành một hệ sinh thái HoYoverse hoàn chỉnh trên cả Discord lẫn Web Dashboard.*

- **Thiệp Chào Mừng & Tạm Biệt (`welcome_cog.py`)**:
  - Tự động vẽ thiệp chào mừng `1100×400` bằng Pillow khi có thành viên mới (avatar tròn, vòng sáng, tên server, số thứ tự) và gửi thông báo khi có thành viên rời server; hỗ trợ `!testwelcome`.
- **Gacha Thẻ Nhân Vật HoYoverse (`gacha_cog.py`, `data/characters.json`)**:
  - Kho **275 nhân vật** đa vũ trụ (**Genshin Impact: 122**, **Honkai: Star Rail: 91**, **Zenless Zone Zero: 62**), hợp nhất Nhà Lữ Hành (`Aether`/`Lumine`) & Nhà Khai Phá (`Caelus`/`Stelle`), xếp bậc **L → SSR → SR → R**.
  - Hỗ trợ roll `!gacha 1` / `!gacha 10` và roll trực tiếp trên Web, bảo hiểm Pity 4★ (`10`) / 5★ (`100`), quy đổi hoàn trả Nguyên Thạch khi vượt mốc C6 (7 bản), và `asyncio.Lock` chống double-roll.
- **Kinh Tế Nguyên Thạch, Cửa Hàng & Thẻ `!rank` Đa Chủ Đề (`level_cog.py`, `data/shop_items.py`, `data/database.py`)**:
  - Điểm danh `!daily` (+160 💎 + chuỗi Streak + thưởng thú cưng) và quà tháng `!monthly` (+1.600 💎) trên Discord & Web.
  - Lệnh **`!give @bạn <số_lượng>`** với giao dịch PostgreSQL nguyên tử và khoá hạn mức **tối đa 500 💎 / tháng / mỗi người nhận khác nhau** chống spam.
  - Hệ thống Cửa Hàng **`!shop`**, **`!buy`**, **`!bag`**, **`!equip`**: **6 nền thẻ `!rank`** (*Đêm Tuyết Inazuma*, *Anh Đào Đền Narukami*, *Hải Đăng Tiết Liyue*, *Thủy Tinh Fontaine*, *Đoàn Tàu Astral HSR*, *New Eridu Neon ZZZ*), **4 thú cưng đồng hành** (*Taroumaru*, *Pom-Pom*, *Bangboo Eous*, *Tiên Linh Băng* — hiện huy hiệu trên thẻ `!rank` và cộng thưởng `!daily` / `!trivia`), cùng **2 vật phẩm buff** (*Bùa Hộ Mệnh* hoàn 50% cược khi thua, *Cỏ 4 Lá* +25% lời khi thắng).
- **Minigame Tương Tác & GIF Động (`minigame_cog.py`)**:
  - **`!trivia`**: Ngân hàng **100+ câu hỏi** chuẩn nguyên tác HoYoverse (Genshin, HSR, ZZZ, Honkai Impact 3rd) + thưởng thêm từ thú cưng.
  - **`!wheel <cược>`**: Vòng quay may mắn **ảnh GIF động 22 khung hình** vẽ bằng Pillow với 8 ô hệ số tới **JACKPOT x5**, tự kích hoạt buff và nút Chơi lại.
  - **`!caro [@bạn] [cược]`**: Bàn cờ **5×5 (25 Discord Buttons)** thắng 4 ô liên tiếp, hỗ trợ cả thách đấu bạn bè (có chấp nhận kèo cược) lẫn đấu solo với AI Ayaka.
  - **`!coinflip`** & **`!rps`**: Cược Nguyên Thạch tích hợp buff *Bùa Hộ Mệnh* & *Cỏ 4 Lá*.
- **Âm Thanh Hi-Fi & YouTube Music (`music_cog.py`)**:
  - Hỗ trợ giao thức mã hoá đầu cuối Voice **DAVE** (`davey`), Opus + FFmpeg.
  - Thêm lệnh **`!ytm <tên bài/link>`** dùng `ytmusicapi` ưu tiên bản audio chính thức trên YouTube Music; fallback tự động sang SoundCloud nếu bị chặn.
  - Cơ chế **Hybrid Opus Passthrough** (`FFmpegOpusAudio codec='copy'` giữ nguyên gói Opus gốc ở 100% âm lượng) kết hợp encoder **192 kbps `signal_type='music'`** khi giảm âm lượng hoặc phát MP3/AAC; khoá trần âm lượng 100% chống vỡ tiếng.
- **Web Dashboard Hoàn Chỉnh & Bảo Mật (`web/web_dashboard.py`, `web/dashboard/*`)**:
  - Bật **Row-Level Security (RLS)** cho toàn bộ 9 bảng PostgreSQL trên Supabase (`users`, `web_sessions`, `gacha_pity`, `gacha_inventory`, `chat_history`, `guild_config`, `scheduled_tasks`, `user_inventory`, `give_transfers`).
  - Vá rò rỉ thư mục `/data/` (chỉ mở `/data/characters.json`), bảo vệ toàn bộ endpoint ghi (`POST`/`DELETE`) bằng Discord OAuth2 session HTTP `401`, bổ sung `/logout`, `/favicon.ico`, Chế độ Sáng/Tối (`Dark Mode`), số liệu hệ thống live (`CPU/RAM`, `PostgreSQL`, `Opus`, `Uptime`).
  - Bổ sung 2 tab mới: **Sổ Tay Lệnh** (tìm kiếm + lọc + copy nhanh) và **Hồ Sơ & Cửa Hàng** (Streak, tên hiển thị tuỳ chỉnh, **8 chủ đề nhân vật Web**, mua & trang bị nền thẻ `!rank`/thú cưng/buff trực tiếp).
- **Clean Code & Kiến Trúc (`core/card_utils.py`, `core/ai_brain.py`)**:
  - Gộp logic vẽ thẻ PIL dùng chung (`draw_horizontal_gradient`, `composite_ayaka_art`, `draw_avatar_with_ring`), dùng chung `normalize_character_id()`, đồng bộ giờ AI sang **UTC+7**, đồng bộ [COMMANDS_LIST.md](file:///e:/DuAnCaNhan/AIDiscordBuild/COMMANDS_LIST.md) & [ROADMAP.md](file:///e:/DuAnCaNhan/AIDiscordBuild/ROADMAP.md), dọn sạch unused imports và chuẩn hoá type hints across 19 module Python.

---

## ⚡ Giai Đoạn 13: Gỡ Bỏ Gemini AI & Nâng Cấp Bot Dịch Vụ Server (Hoàn Thành)
*Chuyển trọng tâm từ AI chat tổng quát sang dịch vụ vận hành Server ổn định 100%, phản hồi tức thì, không phụ thuộc API AI hay hệ thống Role.*

- **Trợ Lý `@Kamisato Ayaka` Chuyên Server & HoYoverse (`core/concierge.py`, `core/bot.py`)**:
  - Loại bỏ `ai_brain.py`, `prompts.py`, `rag_cog.py` và `GEMINI_API_KEY` khỏi cấu hình khởi động (`core/config.py`, `requirements.txt`), tiết kiệm RAM trên Render và triệt tiêu lỗi Timeout/503/hết quota.
  - `@Kamisato Ayaka` nay tra cứu trực tiếp **dịch vụ/hướng dẫn Server** (tự động đọc trạng thái server, kênh bản tin, voice hub) và **kiến thức game HoYoverse** (275 nhân vật trong `data/characters.json`, 100+ mẩu cốt truyện nguyên tác, cơ chế Nhựa/Pity/Reset Asia trực tiếp) và lịch sự từ chối các câu hỏi ngoài phạm vi.
- **Lịch Trình & Báo Thức Tự Động (`cogs/sys_cog.py`, `web/web_dashboard.py`)**:
  - Vòng lặp kiểm tra mỗi 20 giây (chống trôi phút), khôi phục **nhắc nhở đi ngủ lúc 22:00 tối (UTC+7)** song song với **chào buổi sáng & thời tiết lúc 06:00 sáng** gửi vào `#bản-tin-hiệp-hội-yashiro`.
  - Hỗ trợ kiểm tra trạng thái kênh và bấm **Gửi thử** trực tiếp trên Web Dashboard (`/#schedule`) hoặc lệnh chủ bot `!testalarm`.
- **Gỡ Bỏ Hảo Cảm & Nâng Cấp Hồ Sơ / Cửa Hàng (`web/dashboard/*`, `cogs/level_cog.py`)**:
  - Tách tab **Hồ Sơ & Cửa Hàng** thành 2 mục con rõ ràng (**Hồ Sơ & Đang Trang Bị** vs **Cửa Hàng Nguyên Thạch**), hiển thị thú cưng đang đồng hành trên Sidebar Web, bộ trang bị live, nút lọc danh mục và huy hiệu thú cưng sắc nét trên thẻ `!rank`.
- **Bộ Tiện Ích Server Tự Động (`cogs/server_cog.py`)**:
  - **Bình chọn tương tác (`!poll`)**: Tạo bình chọn tới 5 lựa chọn với nút bấm và thanh phần trăm thời gian thực.
  - **Nhắc hẹn cá nhân (`!remind`, `!reminders`, `!delremind`)**: Lưu bền vững trong bảng `reminders` (PostgreSQL + RLS), chạy vòng lặp kiểm tra mỗi 15 giây và ping đúng giờ.
  - **Phòng thoại tự động (`!tempvoice setup`, `!vname`, `!vlimit`, `!vlock`, `!vunlock`)**: Tự tạo phòng riêng khi thành viên vào kênh Hub, trao quyền cho chủ phòng và tự xoá khi phòng trống — hoàn toàn không cần chia Role.
  - **Tiện ích HoYoverse (`!giftcode [gs|hsr|zzz]`, `!hoyoreset`)**: Lấy Giftcode đang hoạt động kèm link đổi chính thức và đồng hồ đếm ngược Reset Ngày / Tuần / Tháng (Asia 03:00 UTC+7).

---

## 🌸 Giai Đoạn 14: Hiện Thực Hóa Nhân Vật Kamisato Ayaka (Hybrid AI + Lá Chắn Priority-0 + Multi-Fallback Weather) (Hoàn Thành)
*Khôi phục cảm giác nhân vật sống động kiểu Petit Planet trên Render 512MB RAM với 0 đồng, không dùng lại Gemini API.*

- **Lá Chắn An Toàn & Phạm Vi Priority-0 (`core/guardrails.py`)**:
  - Chạy **đầu tiên** trước mọi bộ dò từ khóa và trước AI; chặn 7 nhóm cấm: `prompt_injection`, `politics_war`, `religion`, `nsfw_18`, `violence_selfharm`, `gambling_scam`, `homework_coding` (gồm cả bẫy từ khóa `vote`/`mua`/`quay`/`code` và từ có dấu tiếng Việt).
  - Trả lời từ chối nhẹ nhàng theo nhiều biến thể lời thoại đúng chất Tiểu thư Hiệp Hội Yashiro + hậu kiểm đầu ra LLM chống rò rỉ chỉ thị hệ thống.
- **Ngữ Cảnh Live Đa Máy Chủ (`core/server_context.py`)**:
  - Tự động thu thập tên server, chủ server/admin, số người online thực tế qua `fetch_guild(with_counts=True)` (cache 60s, không cần Presence Intent), danh sách kênh kèm mục đích (`#gacha`, `#code-game`, `#bản-tin-...`), voice hub & nhạc đang phát.
  - Trả lời tự nhiên các câu hỏi người mới (`mình mới vào làm gì trước?`), tìm kênh, chủ server, người online — sẵn sàng mở rộng đa server.
- **Hybrid Free LLM + Trí Nhớ `chat_history` (`core/llm_client.py`, `data/database.py`, `core/concierge.py`)**:
  - Gọi thẳng REST qua `aiohttp` (+0 MB RAM cài đặt mới): ưu tiên **Groq Free Tier** (`llama-3.3-70b-versatile`, tự đổi `llama-3.1-8b-instant` khi `429`), dự phòng **Cloudflare Workers AI**, và tự fallback mượt về **Local NLP nâng cấp** (có smalltalk thân thiện).
  - Tái sử dụng bảng `chat_history` (PostgreSQL + RLS) nhớ 5–6 lượt gần nhất theo cặp channel/user.
  - Trang Web Dashboard (`/api/status`) hiển thị động chế độ AI đang chạy.
- **Thời Tiết Đa Nguồn Dự Phòng (`cogs/sys_cog.py`)**:
  - Gom 4 điểm TP.HCM thành **1 batch request Open-Meteo**, bổ sung chuỗi dự phòng **OpenWeatherMap → Open-Meteo → MET Norway (`api.met.no`) → `wttr.in` → cache 3 giờ**.
- **Unit Test Tự Động (`tests/test_phase14.py`)**:
  - Bao phủ đầy đủ: hỏi tự nhiên đa server, HoYoverse & Hybrid LLM failover, chặn 100% Priority-0 & chống false-positive, chuỗi fallback thời tiết, và tự động báo Giftcode mới vào `#code-game` (quét nhẹ mỗi 60 phút + bảng `seen_giftcodes` RLS + 3 nút đổi game + tra cứu live qua `@Ayaka`).

---

## 🎀 Giai Đoạn 15: Hồi Sinh Project AIRI (`v0.16.2`) + Cầu Nối Bộ Não & Giọng Nói Ayaka (Hoàn Thành)
*Hợp nhất 1 nhân vật Kamisato Ayaka duy nhất giữa Discord và overlay 2D/3D lúc chơi game trên Windows mà vẫn giữ an toàn tuyệt đối cho Render 512MB RAM.*

- **Cầu Nối OpenAI-Compatible (`core/airi_bridge.py`, `core/llm_client.py`, `web/web_dashboard.py`)**:
  - `GET /v1/models` & `POST /v1/chat/completions` (hỗ trợ cả JSON lẫn SSE streaming): chạy **Lá chắn Priority-0** trước tiên, định tuyến **Multimodal Screen Vision** (`meta-llama/llama-4-scout-17b-16e-instruct` / `maverick` / `qwen3.8-27b`), **Tools pass-through** (AIRI recipe cards / Minecraft Mineflayer), hoặc **Unified Ayaka Brain** (dùng chung ký ức `chat_history`, Wiki live `Danica`/`Anastasya`, phiên bản game `getGameBranches`, Giftcode sống).
  - `POST /v1/audio/speech`: tầng 1 **Fish Audio Ayaka Clone** (0% GPU) → tầng 2 **`edge-tts`** (`vi-VN-HoaiMyNeural` / `ja-JP-NanamiNeural`, tự nhận diện ngôn ngữ và làm sạch markdown/URL/tag Discord).
  - `POST /v1/audio/transcriptions`: proxy **Groq Whisper** (`whisper-large-v3-turbo`).
  - Bảo mật **fail-closed** (`AIRI_API_KEY` trống trả `HTTP 503`, sai token trả `HTTP 401`) kèm CORS chuẩn cho Electron/WebView và tăng giới hạn upload `client_max_size=12 MB` cho ảnh màn hình.
- **Bộ Công Cụ PC Gaming Companion (`companion/`, đã loại trừ khỏi `.dockerignore`)**:
  - [install_airi.ps1](file:///e:/DuAnCaNhan/AIDiscordBuild/companion/install_airi.ps1): tải trình cài chính chủ `AIRI-0.16.2-windows-x64-setup.exe`.
  - [game_vision_hotkey.py](file:///e:/DuAnCaNhan/AIDiscordBuild/companion/game_vision_hotkey.py): phím tắt nền siêu nhẹ (`Ctrl+Alt+S` chụp màn hình hỏi nhanh, `Ctrl+Alt+V` chụp màn hình + micro 5s → Whisper → Vision → phát giọng nói Ayaka qua Windows WPF MediaPlayer).
  - [minecraft_setup.ps1](file:///e:/DuAnCaNhan/AIDiscordBuild/companion/minecraft_setup.ps1): cài `moeru-ai/airi-minecraft` vào `E:\DuAnCaNhan\Minecraft\airi-minecraft` kết nối thẳng vào cổng `/v1` của Ayaka.
  - [ayaka_character_card.json](file:///e:/DuAnCaNhan/AIDiscordBuild/companion/ayaka_character_card.json) & [SETUP_GUIDE.md](file:///e:/DuAnCaNhan/AIDiscordBuild/companion/SETUP_GUIDE.md): thẻ nhân vật đồng bộ, hướng dẫn chuyển MMD `.pmx` → `.vrm` / Live2D tối ưu cho Intel Iris Xe và kích hoạt Fish Audio voice clone.
- **Unit Test Tự Động (`tests/test_phase15_airi.py`)**:
  - Tổng cộng **36/36 test PASS** (bao phủ Giai đoạn 14 & 15): auth fail-closed, CORS preflight, guardrail cả khi đính kèm ảnh, SSE streaming, Vision routing, Tools pass-through, TTS cleanup/fallback, Anime Vietsub dub và Whisper proxy.

---

## ✨ Giai Đoạn 16: Clean Code, VMD Ôm Sát Giáp + 5 Cảm Xúc, Giọng Nói Điều Khiển Discord & AIRI WS Bridge (Hoàn Thành)
*Hoàn thiện độ liền mạch "1 Bộ Não — 3 Cơ Thể" (Discord ↔ AIRI Desktop 3D ↔ Minecraft) và chuẩn hóa sẵn sàng đa máy chủ.*

- **Clean Code & Chuẩn Hóa Đa Server**:
  - Khử tên server cứng (`Phòng Trà Inazuma`) khỏi prompt AI (`core/llm_client.py`), welcome/smalltalk (`core/concierge.py`), và refusal (`core/guardrails.py`).
  - Bảo vệ các API lịch trình (`POST`/`DELETE` `/api/schedules`, `POST /api/schedules/test`) bằng kiểm tra thành viên server / `DISCORD_OWNER_ID` (trả `HTTP 403` cho người ngoài server).
  - Sửa `FISH_AUDIO_MODEL=s2.1-pro-free` trong `.env.example`, bổ sung `DISCORD_OWNER_ID` & `PRIMARY_GUILD_ID`, sửa kiểu trả về `fetch_lyrics() -> Optional[str]` (`cogs/music_cog.py`).
- **Sửa VMD Ôm Sát Giáp, Chống Lỗi Mắt & Zoom Nửa Thân (`companion/generate_ayaka_vmd.py`)**:
  - Tạo bộ VMD mới (loại bỏ morph nhắm mắt chồng chéo `まばたき`/`笑い`/`なごみ` để chớp mắt tự nhiên) + preset nửa thân cố định **`Ayaka_Thinking_HalfBody_v1.vmd`** (khắc phục reset camera khi khởi động AIRI Desktop).
  - Bổ sung 5 cử chỉ 1 lần (30/30 khớp ngón `１/２/３` + morph chung): `Ayaka_Bow_v2`, `Ayaka_Curious_v2`, `Ayaka_Happy_v2`, `Ayaka_Nod_v1`, `Ayaka_Surprised_v1`.
- **Ra Lệnh Discord Bằng Giọng Nói, Ký Ức Hợp Nhất & 1 Nguồn Nhạc YouTube Music (`core/airi_actions.py`, `core/airi_bridge.py`, `cogs/music_cog.py`)**:
  - Bóc sạch block `\n[Context]\n...` của AIRI Desktop v0.16.2 và hỗ trợ ra lệnh tự nhiên (`"mở bài sóng gió"`, `"mở giúp tớ bài ... trong discord nha"`, `!daily`, `!monthly`, xem Nguyên Thạch/Level/Pity, online/voice, đặt báo thức Discord với `channel_id` thật).
  - Đồng bộ **1 nguồn duy nhất YouTube Music**: lấy lời đồng bộ LRC (`ytmusicapi.get_lyrics(timestamps=True)`) từ đúng `videoId` đang phát, trả qua `/v1/music/now-playing` kèm `YOUTUBE_COOKIES_B64` an toàn trên Render và ưu tiên bản gốc khi fallback SoundCloud (`scsearch8` + siết lệch thời lượng).
  - Hợp nhất trí nhớ `ayaka:unified:<owner_id>` giữa Discord và AIRI 3D cho riêng chủ bot (các thành viên khác vẫn cô lập theo kênh/người dùng).
- **Minecraft Companion Yên Lặng & Đồng Bộ `LyricsPlus` 3D (`airi-minecraft`, `ServerMinecraft`)**:
  - Triển khai `AiriWsClient` chuẩn SuperJSON + auth token + heartbeat cho AIRI Desktop v0.16.2; **gỡ bỏ hoàn toàn tường thuật Minecraft** (`spawn`/`death`/máu thấp/chat) để Ayaka 3D không làm phiền khi chơi.
  - Khóa quyền chủ nhân (`BOT_OWNER=Kiro`, `BOT_PRIVATE_CHAT=true` chỉ whisper), chặn rò rỉ Hán tự, mod server-side `ayaka-keepinv-1.0.0.jar`, launcher 1 chạm `GoiAyakaMinecraft.bat`, và `DiscordLyricsBridge` (bù trễ RTT 500ms + ghi sẵn `<hash>.lrc` khớp chuẩn SHA-1 vào `LyricsPlus` `cache-v5`).
- **Kiểm Thử Tự Động**:
  - **`51/51`** unit test Python (`tests/test_phase14.py`, `tests/test_phase15_airi.py`, `tests/test_phase16.py`) & **`11/11`** unit test offline `airi-minecraft` (`ayaka-fixes.test.ts`).

---

## 🌟 Giai Đoạn 17: Hệ Sinh Thái Nâng Cao (Playlist, Trí Nhớ Dài Hạn, Minecraft Bodyguard/Waypoints, Web Music & Thiện Cảm) (Hoàn Thành)
*Hoàn thiện trọn bộ 4 đợt nâng cấp xuyên suốt Discord Bot, AIRI 3D, Minecraft Companion và Web Dashboard — vẫn giữ cực nhẹ cho Render 512MB RAM.*

- **Đợt 1 — Hệ Thống List Nhạc & Vá Fish Audio `429` (`data/database.py`, `cogs/music_cog.py`, `core/airi_actions.py`, `core/airi_bridge.py`):**
  - Thêm 2 bảng PostgreSQL (bật RLS): `music_history` (lưu lượt nghe & số lần phát) và `music_favorites` (list yêu thích riêng từng user).
  - Áp dụng **Lazy-Queue**: chỉ giải mã trước bài đầu để nhạc lên nhanh (~2s), các bài còn lại giữ metadata nhẹ trong hàng đợi.
  - Hỗ trợ đầy đủ: link playlist YouTube/YTMusic, tìm list theo ca sĩ/chủ đề (`!playlist`), lịch sử đã nghe (`!history [play|top]`), yêu thích (`!fav`, nút `❤️ Lưu`), **Autoplay/Radio** (`!autoplay`, nút `♾️ Radio`), `!queue`, `!shuffle`, `!loop`, `!volume`.
  - Mở rộng `control_discord_music()` và `execute_airi_discord_action()` lên **15 hành động nhạc**; sửa `_synthesize_fish_audio()` tự nhảy `s2.1-pro-free` → `s3-pro-free` khi gặp `HTTP 429` mà không đánh dấu chết model.
- **Đợt 2 — Trí Nhớ Dài Hạn, Voice AIRI Mở Rộng & Web Search Nhẹ (`core/web_search.py`, `core/actions.py`, `core/concierge.py`, `cogs/sys_cog.py`, `cogs/server_cog.py`):**
  - Thêm bảng `user_memories` (RLS, chống trùng, giới hạn 25 mục/user), lệnh `!remember`/`!memories`/`!forget`, helper nói tự nhiên `handle_memory_command()` (chạy sau Priority-0 Guardrail) và nạp tự động vào prompt AI.
  - Mở rộng giọng nói AIRI 3D: đặt/xem nhắc hẹn, hỏi thời tiết theo thành phố (`SysCog.get_weather_text()`), giờ reset HoYoverse, giftcode sống, quay Gacha (`1`/`10` nháy), xem Thiện Cảm & tặng quà.
  - Tạo `core/web_search.py` tra cứu nhanh bằng DuckDuckGo Instant Answer + Wikipedia VI/EN (cache 15 phút, 0 gói ngoài).
- **Đợt 3 — Đồng Hành Minecraft (`airi-minecraft`):**
  - Tạo `src/plugins/bodyguard.ts` (tự vệ đánh quái thù địch quanh chủ nhân/bot + tránh Creeper + tự ăn ưu tiên đồ hồi nhiều), `src/skills/waypoints.ts` (nhớ/dẫn đường tọa độ hỗ trợ tiếng Việt không dấu), `src/plugins/proactive.ts` (cảnh báo máu thấp, trời tối, nhặt khoáng sản hiếm — mặc định tắt `BOT_PROACTIVE_MODE=false` để giữ yên lặng).
  - Vá `generateStatusPrompt()` đọc đúng `bot.heldItem` thật; mở rộng `discordMusic` lên 15 action + 6 tool mới (`saveWaypoint`, `goToWaypoint`, `listWaypoints`, `deleteWaypoint`, `setBodyguardMode`, `setProactiveMode`).
- **Đợt 4 — Web Dashboard & Hệ Thống Độ Thiện Cảm (`data/shop_items.py`, `cogs/level_cog.py`, `web/web_dashboard.py`, `web/dashboard/*`):**
  - Thêm danh mục `AYAKA_GIFTS` (4 món quà), 5 mốc `AFFECTION_TIERS` & `get_affection_tier()`, lệnh `!affection`/`!gift`, tự cộng `+5 ❤️` mỗi lần `!daily`, và nạp mốc thiện cảm vào prompt AI.
  - Web Dashboard nâng cấp `GET /api/music`, thêm `POST /api/music/control`, `POST /api/affection/gift`, `POST/DELETE /api/memories`: điều khiển nhạc đầy đủ, khung lời bài hát, danh sách Lịch sử & Yêu thích 1 chạm, panel Độ Thiện Cảm + Quà tặng và quản lý Trí nhớ dài hạn.

---

## 🏷️ Giai Đoạn 18: Hệ Thống 8 Role Cốt Lõi, Thành Tựu Max Lv.10 👑, Khóa Kênh & Bảo Mật Dashboard (Hoàn Thành — Bản 18.1)
*Tinh gọn đúng nhu cầu Phòng Trà Inazuma, bỏ 4 Role mốc level thừa để nhường quyền đổi danh hiệu tự do ở Lv.10, chia rõ 3 phòng game HoYoverse và bảo vệ Dashboard bằng Discord User ID.*

- **Cơ Sở Dữ Liệu & Danh Mục (`data/database.py`, `data/shop_items.py`):**
  - Bảng `guild_roles` (bật RLS + fallback RAM), thêm cột `custom_title` & `custom_title_role_id` trên `users`.
  - Giới hạn trần **`MAX_LEVEL = 10`** với 4 **Thành Tựu** chỉ hiển thị trên `!rank` / `!myrole` / Web (`LEVEL_ACHIEVEMENTS`: `Lv.2` Tân Lữ Khách, `Lv.5` Hiệp Sĩ Inazuma, `Lv.8` Khách Quý Yashiro, `Lv.10` 👑 Đỉnh Phong Phòng Trà) và thêm vật phẩm **`title_ticket` (1.600 💎)** trong `!shop`.
- **Module Role Tinh Gọn (`cogs/role_cog.py`, đăng ký trong `core/bot.py`):**
  - Giữ gọn **8 Role cốt lõi**: `👑 Chủ Phòng Trà` *(duy nhất chủ server theo User ID)*, `🍵 Quản Lý Phòng Trà` (`!setmanager @K.Rio`), Role bot, 4 Role Game nhận Giftcode màu trong suốt (**`Nhà Lữ Hành`**, **`Nhà Khai Phá`**, **`Người Kết Nối`**, **`Minecraft`**) và **`🎭 Clone`** (`!setclone`).
  - **`!rolecleanup`** (`!donrole` — *chỉ Chủ*): xóa sạch 4 Role mốc level cũ thừa khỏi Discord và dọn mapping DB.
  - **`!title <tên> [#màu]`**: tự do tạo/đổi Role danh hiệu riêng (miễn phí ở Lv.10 👑; dưới Lv.10 dùng 1 `title_ticket` hoặc `1.600 💎`; có kiểm tra chặn mạo danh quản trị & Priority-0 Guardrail).
  - **`!channelsetup`**: khóa `#bản-tin-hiệp-hội-yashiro` & `#code-game` chỉ bot nhắn tin.
  - **`!voicesetup [clean]`**: cập nhật 2 mục kênh thoại cha + 6 phòng thoại nhỏ (`🎧 KHU VỰC THOẠI & NHẠC`: `🎵 Phòng Nghe Nhạc`, `🍵 Sảnh Trà Trò Chuyện`; `🎮 PHÒNG CHƠI GAME`: tách rõ 3 game HoYoverse **`🌍 Genshin Impact`**, **`🚂 Honkai: Star Rail`**, **`📼 Zenless Zone Zero`** & **`⛏️ Minecraft`**); tự đổi tên phòng cũ `⛏️ Phòng Minecraft` → `⛏️ Minecraft`, tự gỡ `🌍 Phòng HoYoverse` khi trống, thêm `clean` để dọn tùy chọn `➕ Tạo Phòng Thoại` & `🔇 Treo Máy (AFK)`.
- **Thẻ `!rank` Vương Miện 👑 (`cogs/level_cog.py`):** Khi đạt `Lv.10 MAX`, vẽ **vương miện vàng vector Pillow** trên vòng avatar, badge `Lv. 10 MAX`, thanh EXP vàng kim `MAX` và hiển thị `custom_title` / thành tựu.
- **Bảo Mật Dashboard & Icon UI (`web/web_dashboard.py`, `web/dashboard/index.html`, `web/dashboard/app.js`):**
  - So khớp chủ bot tuyệt đối bằng **Discord Snowflake User ID** (`is_unified_owner`), không bao giờ theo tên hiển thị; ẩn hoàn toàn tab **Hệ Thống**, thẻ **Độ Trễ** và mọi thông số nhạy cảm (`CPU/RAM/DB/Cogs/AIRI`) với người dùng thường / chưa đăng nhập (kể cả trùng tên `Kiro`).
  - Bổ sung `achievement` vào `/api/me`, đồng bộ badge `👑 Lv. 10 MAX` trên Sidebar & tab Hồ Sơ, và sửa icon nút `Phát List` (`fa-list-ul`).

---

## 🛡️ Giai Đoạn 19: Vá Toàn Bộ 6 Lỗ Hổng Bảo Mật Web, Phân Quyền Role (`!roleperms`) & Huy Hiệu Thành Tựu Kế Tên (Hoàn Thành)
*Gia cố bảo mật thực tế cho Web Dashboard, phân cấp quyền rõ ràng giữa 8 Role cốt lõi và hiển thị thành tựu ngay kế bên tên trong Discord.*

- **Bảo Mật Web Dashboard (`web/web_dashboard.py`, `data/database.py`, `web/dashboard/app.js`, `web/dashboard/gacha.js`):**
  - Middleware HTTP Security Headers trên mọi response & redirect (`X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `HSTS` khi HTTPS).
  - OAuth2 `/login` & `/callback` bổ sung `state` (so khớp `hmac.compare_digest` chống Login CSRF), `secrets.token_urlsafe(32)`, cookie `Secure`, ẩn lỗi thô và tự hết hạn session sau **30 ngày** ở DB (`is_session_expired`).
  - Khóa `/api/channels` (lọc theo quyền `view_channel` để giấu `#bot_test` với thành viên thường), `/api/schedules`, `/api/schedules/system` (HTTP `401` khi chưa đăng nhập), ẩn `primary_guild_id`/`history` trong `/api/music` với khách, và bỏ trường `id` công khai khỏi `/api/leaderboard`.
  - Siết `POST`/`DELETE`/`test` lịch trình chỉ cho **Chủ Phòng Trà hoặc Quản Lý Phòng Trà** (`_user_can_manage_schedules`, chặn `Clone`/thành viên thường bằng HTTP `403`), bọc Priority-0 Guardrail, trần 500 ký tự & tối đa 20 lịch/server.
  - Escape HTML chống XSS cho toàn bộ thẻ/modal trong `gacha.js?v=6`.
- **Phân Quyền Role Chuẩn (`!roleperms` trong `cogs/role_cog.py`):**
  - Chuẩn hóa **`@everyone`** (tắt `@everyone`/`@here`, `TTS`, tạo thread tự do, quản trị), **`🍵 Quản Lý Phòng Trà`** (bật đủ quyền điều hành, tắt `Administrator`), **4 Role Game** (quyền gốc sạch + `Mentionable` nhận Giftcode + ưu tiên `Priority Speaker`/mời trong đúng phòng thoại game tương ứng) và **`🎭 Clone`** (tắt tạo link mời, `@everyone`, thread, TTS, file/embed & soundboard; bỏ qua kênh `bot_test`).
- **Huy Hiệu Thành Tựu Ngay Kế Bên Tên (`!nickbadge`, `!syncnicks`, `users.nick_badge_enabled`):**
  - Tự động gắn icon/danh hiệu (`🌱`/`⚔️`/`🌸`/`👑`) vào biệt danh Discord khi lên mốc Level (`cogs/level_cog.py`) hoặc đổi `!title`, giới hạn 32 ký tự, chống trùng lặp, cho phép từng người bật/tắt (`!nickbadge [icon|full|off]`) và xử lý mượt giới hạn Discord với Chủ server/Role cao hơn bot.

- **Sự Kiện Chúc Mừng Năm Mới 2027 (`cogs/sys_cog.py`, `data/database.py`):**
  - Bảng `event_rewards` (PostgreSQL RLS) khóa phát quà 1 lần duy nhất; tự động phát **`+16.000 💎` (100 lượt gacha)** cho toàn bộ thành viên thật + user trong DB vào **`00:00 01/01/2027 (UTC+7)`** và gửi thiệp **Chúc Mừng Năm Mới 2027** (thuần năm mới dương lịch) vào `#bản-tin-hiệp-hội-yashiro`. Kèm lệnh chủ bot **`!newyear2027 [preview]`** & **`!grantall <số> [lý do]`**.
- **Keepalive Render Bằng GitHub Actions (`.github/workflows/keepalive.yml`):**
  - Chạy `GET https://botdiscordayaka.onrender.com/api/status` mỗi 10 phút (`timeout 60s`, retry 3 lần cách 20s) để tự đánh thức Render khi dính `503 hibernate-wake-error` (khắc phục giới hạn `HEAD` + timeout `30s` của UptimeRobot gói Free).
- **AstralAyaka Desktop, Chống Chèn Tay VMD & Nâng Cấp Sinh Tồn Minecraft:**
  - App **`E:\DuAnCaNhan\AstralAyaka`** (`.NET 10 WPF + WebView2 + React 19 + Three.js + @pixiv/three-vrm`): thay thế hoàn toàn AIRI Desktop, mã hóa API key bằng Windows DPAPI, sẵn cổng `127.0.0.1:48730` chờ nối `AstralLink` mobile.
  - Sửa chèn tay trên `companion/generate_ayaka_vmd.py` kèm bộ kiểm tra khoảng hở 3D Forward Kinematics (`Ayaka_Thinking_v6`, `Ayaka_Thinking_HalfBody_v2`, `Ayaka_LadyPose_v7`, `Ayaka_Bow_v3`, `Ayaka_Happy_v3`).
  - Nâng cấp sinh tồn Minecraft cục bộ tại `E:\DuAnCaNhan\Minecraft\airi-minecraft` (`autoGearUp`, `equipBestGear`, `smartSmelt`, `stashValuables`, bodyguard rút lui khi máu thấp).

---

## 📁 Kiến Trúc Thư Mục Hiện Tại

- `main.py`: Điểm khởi chạy Bot Discord.
- `core/`: `bot.py` (khởi tạo Bot & Cogs + unified owner memory), `guardrails.py` (lá chắn Priority-0 & hậu kiểm đầu ra), `server_context.py` (ngữ cảnh live đa server), `web_search.py` (tra cứu DuckDuckGo Instant + Wikipedia nhẹ), `actions.py` (báo thức, gợi ý nhạc & trí nhớ tự nhiên), `llm_client.py` (Groq/Cloudflare + Vision + Tools + Whisper + JP dub), `airi_actions.py` (15 action nhạc + giọng nói điều khiển Discord từ AIRI 3D), `airi_bridge.py` (cầu nối OpenAI-compatible `/v1/*` cho Project AIRI), `concierge.py` (pipeline Hybrid Ayaka + fallback nội bộ), `config.py` (cấu hình env), `card_utils.py` (helper vẽ thẻ Pillow + font `Be Vietnam Pro`).
- `cogs/`: `music_cog.py` (Lazy-Queue, playlist, history, favorites, autoplay, YTMusic LRC), `sys_cog.py` (báo thức 06:00 & 22:00, thời tiết đa nguồn + `get_weather_text`, lịch trình, `!help`, `!sysinfo`, `!testalarm`), `server_cog.py` (`!poll`, `!remind`, `!remember`/`!memories`/`!forget`, `!tempvoice`, `!giftcode`, `!hoyoreset`), `role_cog.py` (8 Role cốt lõi, 4 Role Game nhận Giftcode, Persistent Panel, `!title`, `!rolecleanup`, `!channelsetup`, `!voicesetup [clean]`), `game_cog.py` (HoyoLab), `image_cog.py` (`!filter`, `!rmbg`), `level_cog.py` (`!rank` vương miện Lv.10 MAX, `!daily`, `!monthly`, `!give`, `!shop`, `!buy`, `!bag`, `!equip`, `!affection`, `!gift`), `gacha_cog.py`, `welcome_cog.py`, `minigame_cog.py` (`!trivia`, `!coinflip`, `!rps`, `!wheel`, `!caro`).
- `data/`: `database.py` (Supabase PostgreSQL pool + RLS + `music_history`/`music_favorites`/`user_memories`/`guild_roles`/`chat_history` + transactions + reminders), `shop_items.py` (danh mục theme/pet/buff/quà thiện cảm/web themes), `characters.json` (275 nhân vật HoYoverse).
- `web/`: `web_dashboard.py` (aiohttp API & OAuth2 + `/api/music/control`, `/api/affection/gift`, `/api/memories` + mount `/v1/*` AIRI bridge) + `dashboard/` (`index.html`, `style.css`, `app.js`, `gacha.js`).
- `companion/`: Công cụ desktop Windows cho Project AIRI (`install_airi.ps1`, `airi_ws_client.py`, `game_vision_hotkey.py`, `generate_ayaka_vmd.py`, `local_tts_proxy.py`, `reset_airi_window.ps1`, `minecraft_setup.ps1`, `ayaka_character_card.json`, `SETUP_GUIDE.md` — loại trừ khỏi Docker Render).
- `tests/`: `test_phase14.py`, `test_phase15_airi.py`, `test_phase16.py`, `test_phase17.py` & `test_phase18_roles.py` (unit test tự động cho Giai đoạn 14–18).

---

> **🚀 Tổng Kết**: Từ một bot Discord cơ bản ban đầu, Kamisato Ayaka đã hoàn thiện trọn vẹn **18 Giai đoạn** thành một hệ thống **1 Bộ Não — 3 Cơ Thể (Discord Bot + AIRI Desktop 3D + Minecraft Companion)** chạy 24/7 trên Render (512MB RAM) và PostgreSQL Supabase! 🌸❄️
