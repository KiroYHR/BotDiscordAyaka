> **🎆 Sự Kiện Chúc Mừng Năm Mới 2027 (Đã Lên Lịch Tự Động):**
> - [x] **Quà Chúc Mừng Năm Mới `00:00 01/01/2027 (UTC+7)` (`cogs/sys_cog.py`, `data/database.py`):** Tự động cộng **`+16.000 💎`** (100 lượt gacha) cho toàn bộ thành viên thật + user trong DB, khóa chống phát trùng qua bảng `event_rewards` (PostgreSQL RLS) và đăng lời chúc mừng năm mới 2027 vào `#bản-tin-hiệp-hội-yashiro`. Kèm lệnh chủ bot **`!newyear2027 [preview]`** và **`!grantall <số> [lý do]`**.
> - [x] **Keepalive chống ngủ Render (`.github/workflows/keepalive.yml`):** Workflow GitHub Actions chạy `GET /api/status` mỗi 10 phút (`timeout 60s`, retry 3 lần cách 20s) để tự đánh thức Render khi gặp `503 hibernate-wake-error`, hoạt động song song với UptimeRobot (`5m` email alerting).
> - [x] **Ứng dụng tự chủ `AstralAyaka` (`E:\DuAnCaNhan\AstralAyaka`) & Sửa VMD chống chèn tay:** Xây dựng app `.NET 10 WPF + WebView2 + Three.js VRM` thay thế AIRI Desktop (mã hóa API key bằng Windows DPAPI, chế độ Studio/Overlay/Click-Through `Ctrl+Alt+T`, Vision `Ctrl+Alt+S`, lip-sync 5 nguyên âm, cổng chờ `AstralLink` `:48730`); kiểm tra 3D FK sửa lỗi xuyên tay trên `Ayaka_Thinking_v6`, `Ayaka_Thinking_HalfBody_v2`, `Ayaka_LadyPose_v7`, `Ayaka_Bow_v3`, `Ayaka_Happy_v3`.
> - [x] **Nâng cấp Sinh Tồn Minecraft (`airi-minecraft` cục bộ):** Thêm `src/skills/survival.ts` (`autoGearUp`, `equipBestGear`, `smartSmelt`, `stashValuables`), nâng cấp tự rút lui + tự ăn/cầm đồ ở `bodyguard.ts` và playbook prompt sinh tồn.
>
> **🛡️ Giai Đoạn 19 (Hoàn Thành): Vá Toàn Bộ 6 Lỗ Hổng Bảo Mật Web, Phân Quyền Role (`!roleperms`) & Huy Hiệu Thành Tựu Kế Tên (`!nickbadge`)**
> - [x] **Vá bảo mật Web Dashboard (`web/web_dashboard.py`, `data/database.py`, `web/dashboard/gacha.js`):** Thêm OAuth2 `state` chống Login CSRF; `secrets.token_urlsafe(32)` + cookie `Secure` + tự hết hạn session DB sau **30 ngày**; HTTP Security Headers middleware (`nosniff`, `DENY`, `Referrer-Policy`, `Permissions-Policy`, `HSTS`); khóa `/api/channels`, `/api/schedules`, `/api/schedules/system` theo đăng nhập + quyền xem kênh (`view_channel`); giới hạn `POST`/`DELETE`/`test` lịch trình chỉ cho **Chủ & Quản Lý** (kèm Priority-0 Guardrail, trần 500 ký tự & tối đa 20 lịch/server); ẩn `primary_guild_id`/`history` của `/api/music` với khách; bỏ trường `id` công khai ở `/api/leaderboard`; và escape XSS toàn bộ dữ liệu trong `gacha.js`.
> - [x] **Phân quyền Role thực tế (`!roleperms` trong `cogs/role_cog.py`):** Chuẩn hóa quyền nền an toàn cho **`@everyone`**, quyền điều hành cho **`🍵 Quản Lý Phòng Trà`** (không `Administrator`), **`4 Role Game`** (`Mentionable` + ưu tiên nhẹ `Priority Speaker`/mời trong đúng phòng thoại game tương ứng), và hạn chế riêng **`🎭 Clone`** (bỏ qua kênh `bot_test`).
> - [x] **Huy hiệu Thành Tựu gắn ngay kế bên tên Discord (`!nickbadge` / `!syncnicks`):** Tự động gắn icon/danh hiệu (`🌱`/`⚔️`/`🌸`/`👑`) vào biệt danh khi lên mốc Level hoặc đổi `!title` (lưu lựa chọn `nick_badge_enabled` trong DB), tôn trọng giới hạn Discord với Chủ server/Role cao hơn bot kèm gợi ý copy nhanh.
>
> **🏷️ Giai Đoạn 18 (Hoàn Thành — Bản Tinh Gọn 18.1): 8 Role Cốt Lõi, Thành Tựu Max Lv.10 👑, Đổi Danh Hiệu Tự Do, Khóa Kênh, 3 Phòng Game HoYoverse & Bảo Mật Dashboard**
> - [x] **Bộ 8 Role cốt lõi (`cogs/role_cog.py` + `guild_roles` RLS):** `👑 Chủ Phòng Trà` *(duy nhất chủ server theo User ID)*, `🍵 Quản Lý Phòng Trà` (`!setmanager @K.Rio`), **`🎭 Clone`** (`!setclone`), 4 Role Game nhận Giftcode (**`Nhà Lữ Hành`**, **`Nhà Khai Phá`**, **`Người Kết Nối`**, **`Minecraft`**) và Role bot. Tách hẳn 4 mốc Level (`Lv.2` Tân Lữ Khách, `Lv.5` Hiệp Sĩ Inazuma, `Lv.8` Khách Quý Yashiro, `Lv.10` 👑 Đỉnh Phong Phòng Trà) thành **Thành Tựu trên `!rank` & Web Dashboard** (không tạo Role thừa) + lệnh **`!rolecleanup`** xóa 4 Role level cũ.
> - [x] **Mốc Max Lv.10 👑 & Đổi Danh Hiệu tự do (`!title`):** Kẹp trần `MAX_LEVEL = 10` trong `database.py` & `level_cog.py`, vẽ vương miện vàng vector trên thẻ `!rank`; đạt Lv.10 được tự do tạo/đổi `!title` **miễn phí**, dưới Lv.10 dùng `title_ticket` (1.600 💎 trong `!shop`) hoặc trừ thẳng 1.600 💎.
> - [x] **Khóa Kênh & Phân Nhóm 3 Game HoYoverse:** `!channelsetup` khóa `#bản-tin-hiệp-hội-yashiro` & `#code-game` chỉ bot nhắn tin; `!voicesetup [clean]` cập nhật 2 mục kênh thoại cha + 6 phòng thoại nhỏ (`🎵 Phòng Nghe Nhạc`, `🍵 Sảnh Trà Trò Chuyện` và 4 phòng game tách riêng **`🌍 Genshin Impact`**, **`🚂 Honkai: Star Rail`**, **`📼 Zenless Zone Zero`**, **`⛏️ Minecraft`**).
> - [x] **Bảo Mật Web Dashboard Theo Discord User ID:** `/api/status` chỉ trả thông số hệ thống nhạy cảm (`CPU/RAM/DB/Cogs/Ping/AIRI`) khi đăng nhập đúng **User ID** của chủ bot (`is_unified_owner`), ẩn hoàn toàn tab **Hệ Thống** & thẻ **Độ Trễ** với mọi tài khoản khác (kể cả trùng tên `Kiro`).
>
> **🌟 Giai Đoạn 17 (Hoàn Thành): Hệ Sinh Thái Nâng Cao — Playlist/History/Favorites/Autoplay, Trí Nhớ Dài Hạn, Minecraft Bodyguard/Waypoints, Web Music & Thiện Cảm**
> - [x] **Đợt 1 — Hệ thống List Nhạc & Fish Audio Failover (`cogs/music_cog.py`, `core/airi_actions.py`, `core/airi_bridge.py`):** Lazy-Queue cho link playlist & tìm list theo ca sĩ/chủ đề (`!playlist`, VD *"list nhạc của Đạt Ka"*), bảng `music_history` (`!history [play|top]`), bảng `music_favorites` (`!fav`, nút `❤️ Lưu`), chế độ **Autoplay/Radio** (`!autoplay`, nút `♾️ Radio`), lệnh `!queue`/`!shuffle`/`!loop`/`!volume`, mở rộng điều khiển giọng nói/Minecraft `discordMusic` lên **15 hành động**, và vá lỗi `HTTP 429` Fish Audio nhảy sang `s3-pro-free`.
> - [x] **Đợt 2 — Bộ Não AI, Trí Nhớ Dài Hạn & Web Search Nhẹ (`core/web_search.py`, `core/actions.py`, `core/concierge.py`, `cogs/server_cog.py`):** Bảng `user_memories` + lệnh `!remember`/`!memories`/`!forget` và nói tự nhiên (*"nhớ giúp tớ..."*, *"quên ... đi"*); mở rộng lệnh giọng nói AIRI 3D (nhắc hẹn, thời tiết `SysCog.get_weather_text`, giờ reset, giftcode sống, quay gacha, thiện cảm/tặng quà); tra cứu web gọn nhẹ qua DuckDuckGo Instant + Wikipedia VI/EN.
> - [x] **Đợt 3 — Đồng Hành Minecraft (`airi-minecraft`):** Chế độ Vệ Sĩ & tự ăn (`src/plugins/bodyguard.ts`), Nhớ tọa độ không dấu (`src/skills/waypoints.ts`), phản ứng chủ động tùy chọn (`src/plugins/proactive.ts`, mặc định tắt để giữ yên lặng), vá `itemInHand` đọc đúng `bot.heldItem`, mở rộng `discordMusic` 15 action + 6 tool mới.
> - [x] **Đợt 4 — Web Dashboard & Độ Thiện Cảm (`web/*`, `cogs/level_cog.py`, `data/shop_items.py`):** Điều khiển nhạc trực tiếp trên Web (Play/List/Đã nghe/Yêu thích/Pause/Skip/Stop/Shuffle/Loop/Radio/Volume/Lyrics/Queue), 5 mốc danh hiệu Thiện Cảm (`!affection`, `!gift` + `+5 ❤️` mỗi `!daily`), quản lý Trí nhớ dài hạn & tặng quà ngay trên Web Dashboard.
>
> **🌸 Giai Đoạn 15 (Hoàn Thành): Hồi Sinh Project AIRI (`v0.16.2`) + Cầu Nối Bộ Não & Giọng Nói Ayaka**
> - [x] **Cầu nối OpenAI-compatible (`/v1/*`) trên `BotDiscordAyaka` (`core/airi_bridge.py`):** Tích hợp `/v1/models`, `/v1/chat/completions` (SSE streaming + unified Ayaka Brain + Priority-0 Guardrail + Groq Llama 4 Vision + Tools pass-through cho Minecraft), `/v1/audio/speech` (Fish Audio Ayaka Clone → fallback `edge-tts` `vi-VN-HoaiMyNeural` / `ja-JP-NanamiNeural`) và `/v1/audio/transcriptions` (Groq Whisper `whisper-large-v3-turbo`), bảo vệ bằng `AIRI_API_KEY` fail-closed.
> - [x] **Bộ công cụ PC Gaming Companion (`companion/`, loại trừ khỏi Docker Render):** Script tải `AIRI-0.16.2-windows-x64-setup.exe`, phím tắt Vision + Voice (`Ctrl+Alt+S` / `Ctrl+Alt+V`), script cài `moeru-ai/airi-minecraft`, thẻ nhân vật Ayaka và hướng dẫn chuẩn bị model `.vrm` / Live2D tối ưu cho Intel Iris Xe.
>
> **🚀 Giai Đoạn 13 (Hoàn Thành): Chuyển Sang Bot Dịch Vụ Server (100% Không Dùng Gemini API)**
> - [x] **Gỡ bỏ hoàn toàn Gemini AI (`google-genai`, `ai_brain.py`, `prompts.py`, `rag_cog.py`):** Loại bỏ tình trạng Timeout/503/quota, thay bằng bộ hướng dẫn từ khóa siêu tốc khi tag `@Kamisato Ayaka` và báo thức thời tiết trực tiếp.
> - [x] **Bộ Tiện Ích Server không cần Role (`server_cog.py`):** `!poll` (bình chọn nút bấm), `!remind`/`!reminders`/`!delremind` (nhắc hẹn bền vững DB), `!tempvoice` + `!vname`/`!vlimit`/`!vlock`/`!vunlock` (phòng thoại tạm tự động), `!giftcode [gs|hsr|zzz]` & `!hoyoreset` (code & lịch reset HoYoverse).

# 🛣️ Lộ Trình Phát Triển (Roadmap) - Giai Đoạn 12 (**ĐÃ HOÀN THÀNH 100%**)

> **Tổng kết hoàn thành Giai đoạn 12:**
> - [x] **1. Chào mừng & Tạm biệt (`welcome_cog.py`):** Thiệp chào mừng & lời tạm biệt tự động.
> - [x] **2. Kinh Tế Nguyên Thạch & Cửa Hàng (`level_cog.py`, `shop_items.py`):** `!daily`, `!monthly`, `!give` (giới hạn 500 💎/tháng/mỗi người nhận), `!shop`, `!buy`, `!bag`, `!equip` với 6 theme thẻ `!rank`, 4 thú cưng đồng hành và 2 buff minigame.
> - [x] **3. Minigame (`minigame_cog.py`):** `!trivia` (100+ câu HoYoverse), `!coinflip`, `!rps`, `!wheel` (Vòng quay GIF động Pillow), `!caro` (5×5 Discord Buttons đấu bạn bè / AI Ayaka), tích hợp buff & thưởng thú cưng.
> - [x] **4. Thẻ Gacha HoYoverse (`gacha_cog.py`):** Roll x1/x10 đa vũ trụ (Genshin, HSR, ZZZ), Pity 4★/5★, đồng bộ Web Dashboard + tab **Hồ Sơ & Cửa Hàng** tuỳ biến tên & chủ đề nhân vật.

Dự án Web Đồng Hành (Companion) tạm thời được đóng băng do những giới hạn về tài nguyên đồ họa (Thiếu Model 3D/Sprite 2D chuẩn). Trong Giai đoạn 12, chúng ta sẽ quay trở lại tập trung phát triển các tính năng cốt lõi cho Bot Discord để mang lại những trải nghiệm thú vị và thiết thực nhất!

Dưới đây là các **Tính năng đã chốt** để triển khai cho Giai đoạn 12 dựa trên phản hồi của bạn. Chúng ta sẽ làm theo thứ tự ưu tiên:

## 1. Hệ Thống Quản Gia & Lời Chào (Welcome & Auto-Moderation) 🛡️
*Vì server ít người, chúng ta sẽ tập trung vào tính năng chào mừng.*
- **Gửi lời chào (Welcome):** Khi có thành viên mới, Ayaka sẽ gửi một tấm thiệp chào mừng tuyệt đẹp (có in tên và avatar của người đó) vào kênh chung.
- **Lời tạm biệt:** Gửi thông báo nhẹ nhàng khi có người rời server.

## 2. Hệ Thống Kinh Tế Cơ Bản (Mora Economy) 💰 
*Xây dựng tiền tệ để làm nền tảng cho Minigame. (thay mora thành nguyên thạch)*
- **Tiền tệ (Mora):** Kiếm được qua việc chat, điểm danh (`!daily`).
- **Cửa hàng (Shop):** Vì server không có Role, Mora sẽ dùng để mua:
  - Lượt vẽ tranh AI (Xem số 3).[tui không thích tranh AI lắm, có thể thay bằng các mục khác không?]
  - Tùy chỉnh màu sắc/hình nền cho thẻ `!rank`. [cái này thì được]
  - Mua vật phẩm buff hoặc thú cưng trong hệ thống Minigame (Xem số 4). [cái này thì được]
  - Chuyển Mora cho nhau (`!give`). [cái này thì được]

## 3. Minigame Giải Trí Trên Discord (Text-based) 🎲
*Sử dụng Mora từ hệ thống kinh tế để cá cược và chơi game.*
- **Đố vui (Trivia):** Câu hỏi trắc nghiệm nhanh, ai bấm nút đúng nhận nguyên thạch, phải liên quan đến các game mihoyo
- **Vòng quay may mắn / Tung đồng xu:** Cá cược Mora để nhân đôi hoặc mất trắng. [thật sự là làm được 1 cái vòng quay luôn hả]
- **Oẳn tù tì / Cờ Caro:** Tương tác trực tiếp bằng nút bấm.

## 4. Trình Tạo Ảnh AI (Image Generation API) 🎨 [do tui không thích tranh AI có thể làm thành chuyên mục thu thập thẻ bài character game random của nhà mihoyo kèm theo các sơ yếu lí lịch của nhân vật đó, lưu ý là random sẽ tốn nguyên thạch, có gacha x1 và x10, có thể là có các bậc sao SSR, SR, R tương ứng với độ hiếm của nhân vật, độ hiếm sẽ dựa trên doanh thu tổng của nhân vật và mức độ nổi tiếng của nhân vật, dựa vào đó sẽ chia bậc. hiện chưa có cách nào kiếm được nguyên thạch, nên mỗi ngày đăng nhập sẽ nhận 160, và cứ 100 lượt gacha thì sẽ được 1 char cấp bậc cao nhất ngẫu nhiên, sẽ phát 10 lượt gacha miễn phí mỗi tháng, sẽ liên kết với trang web đã làm để xem được các  thẻ nhân vật đã gacha ra]
*Giải đáp lo ngại: Tính năng này sẽ **không dùng FFmpeg** và **không tốn RAM**.*
- Bot sẽ kết nối với API bên thứ 3 (ví dụ Pollinations.ai). Mọi việc vẽ tranh nặng nhọc sẽ do máy chủ của API đó lo, Ayaka chỉ việc nhận link ảnh và gửi về Discord.
- Sẽ sử dụng cơ chế `defer()` để bot có thể suy nghĩ tới 15 phút mà không bị lỗi Timeout (Ứng phó giờ cao điểm).
- Có thể dùng Mora để mua lượt vẽ ảnh nhằm tránh spam.
