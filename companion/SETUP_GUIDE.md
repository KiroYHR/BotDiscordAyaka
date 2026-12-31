# 🌸 Hướng Dẫn Thiết Lập Project AIRI & Kamisato Ayaka Gaming Companion (Giai Đoạn 15)

Toàn bộ phần giao diện nhân vật 2D/3D chạy trực tiếp trên **máy Windows của cậu** (không làm nặng Render 512 MB), còn bộ não, nhìn màn hình (Vision), nghe mic (Whisper) và đọc giọng nói (TTS) đi qua cầu nối bảo mật `/v1/*` của `BotDiscordAyaka` — giúp **1 nhân vật Ayaka thống nhất** giữa Discord và lúc chơi game!

---

## 1. Bật cầu nối `/v1/*` trên Render (1 phút)

Vào **Render Dashboard → `BotDiscordAyaka` → Environment**, thêm biến:

| Biến | Giá trị | Bắt buộc? |
| :--- | :--- | :---: |
| `AIRI_API_KEY` | Tự đặt 1 chuỗi bí mật mạnh (vd: `ayaka-airi-...`) | **Có** |
| `FISH_AUDIO_API_KEY` | API key từ [fish.audio](https://fish.audio) (nếu muốn giọng giống Ayaka nhất) | Tùy chọn |
| `FISH_AUDIO_AYAKA_REF_ID` | Reference ID model **Kamisato Ayaka** trên Fish Audio | Tùy chọn |

> Nếu không đặt `AIRI_API_KEY`, cổng `/v1/*` tự khóa an toàn (`HTTP 503`).

Kiểm tra nhanh sau khi Render deploy xong: mở `https://botdiscordayaka.onrender.com/api/status` — thấy `"airi_bridge_enabled": true` là thành công!

---

## 2. Cài Project AIRI Desktop (`v0.16.2`) & Kết nối bộ não Ayaka

1. Mở PowerShell tại thư mục dự án và chạy:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\companion\install_airi.ps1
   ```
   Script sẽ tự tải bộ cài chính chủ `AIRI-0.16.2-windows-x64-setup.exe` vào `companion\downloads\` và hỏi trước khi mở cài đặt.
2. Mở **AIRI Desktop → Settings → Providers**, điền **Base URL** `https://botdiscordayaka.onrender.com/v1` và **API Key** là `AIRI_API_KEY` ở Bước 1 cho cả 3 mục:
   - **Chat / LLM (OpenAI Compatible):** Model `ayaka-companion` (hoặc `ayaka-gaming-fast` để trả lời ngắn gọn khi đang giao tranh).
   - **Speech-to-Text / Hearing (OpenAI Compatible):** Model `whisper-large-v3-turbo`.
   - **Text-to-Speech / Speech (OpenAI Compatible):** Voice `ayaka-vi` (tiếng Việt) hoặc `ayaka-ja` (tiếng Nhật).
3. Copy **System Prompt** & **First Message** từ file [`ayaka_character_card.json`](./ayaka_character_card.json) vào phần **Character / Persona** của AIRI.
4. Bật chế độ cửa sổ nổi **Stage Tamagotchi** (always-on-top, nền trong suốt) và đặt ở góc dưới màn hình.
5. **Mẹo tối ưu cho Intel Iris Xe + 16 GB RAM:** Tắt hiệu ứng bóng đổ nặng/bloom trong cài đặt hiển thị của AIRI, chọn FPS overlay ~30 fps khi đang chơi Genshin/HSR/ZZZ.

---

## 3. Chuẩn bị Model 3D VRM & 2D Live2D Kamisato Ayaka

### Link tải Model Kamisato Ayaka đã xác minh (29/12/2026)
- **VRoid Hub `.vrm` tải trực tiếp (VRM 0.0, cần đăng nhập pixiv ID):**
  - *Kamisato Ayaka* bởi **Madoka-Senpai** (1,146 likes, 2,014 lượt dùng, cho phép dùng Avatar/chỉnh sửa, cấm tái phân phối):
    `https://hub.vroid.com/en/characters/5655583429329289333/models/6815724219876931242`
- **APlayBox chính chủ (HoYoverse / 观海子, MMD `.pmx`):**
  - Bản gốc: `https://www.aplaybox.com/details/model/4Df5bmpQvE78`
  - Bản *Springbloom Missive*: `https://www.aplaybox.com/details/model/QNJd4qIUf1iL`
- **Mirror cộng đồng MediaFire đã xác minh nút Download (`.pmx` chuyển sang `.vrm` qua Blender):**
  - Bản gốc (`5.59 MB`, `.rar`): `https://www.mediafire.com/file/3trrzt6u2cjoqy2/Kamisato_Ayaka_by_%25E8%25A7%2582%25E6%25B5%25B7%25E5%25AD%2590.rar/file` *(bài gốc: `https://www.deviantart.com/mmddistributionisle/art/MMD-Genshin-Impact---Kamisato-Ayaka-MMD-Download-916209842`)*
  - Bản *Springbloom Missive* (`5.77 MB`, `.zip`): `https://www.mediafire.com/file/9q6biyi9cyze22l/Kamisato_Ayaka_-_Springbloom_Missive.zip/file` *(bài gốc: `https://www.deviantart.com/mifsfantasy/art/MMD-Ayaka-Springbloom-Missive-Model-DL-945798906`)*

### Cách A: Model 3D `.vrm` (khuyên dùng cho AIRI — biểu cảm & nhép miệng đẹp nhất)
Vì bản quyền HoYoverse không cho phép phân phối lại file `.vrm` chính thức, cậu hãy tự tải và chuyển đổi từ model MMD chính thức (miễn phí, hợp lệ cho mục đích cá nhân phi thương mại):
1. Tìm & tải model **Kamisato Ayaka MMD** (bản gốc hoặc trang phục *Springbloom Missive*, định dạng `.pmx`) trên DeviantArt / BowlRoll / kênh MMD chính thức của cộng đồng Genshin.
2. Cài **Blender LTS** (miễn phí) + 2 add-on miễn phí:
   - **MMD Tools** (nhập file `.pmx` vào Blender)
   - **VRM Add-on for Blender** (xuất file `.vrm`)
3. Quy trình chuyển nhanh:
   - Import `.pmx` bằng MMD Tools → xóa vật lý váy thừa nặng nếu cần.
   - Giảm kích thước texture xuống **1024×1024** để chạy mượt trên **Intel Iris Xe** (~15–25k tam giác).
   - Map xương sang chuẩn **Humanoid** (Head, Neck, Chest, Spine, Hips, Arms, Legs).
   - Gán biểu cảm / blendshape lip-sync (`A`, `I`, `U`, `E`, `O`, `Blink`, `Joy`, `Sad`).
   - Export thành `KamisatoAyaka.vrm` vào thư mục `companion/models/` (đã được `.gitignore` bỏ qua, không lộ lên GitHub).
4. Trong **AIRI Desktop → Settings → Modules → Avatar**, kéo thả file `KamisatoAyaka.vrm` vào là Ayaka xuất hiện ngay!

### Cách B: Model 2D Live2D (nhẹ GPU nhất khi chơi game nặng)
- Nếu có file Live2D `.model3.json` của Ayaka (nén `.zip`), thả thẳng vào mục **Live2D** của AIRI Desktop. Live2D ăn GPU ít hơn VRM nên phù hợp khi chơi Genshin ở mức đồ họa cao.

---

## 4. Nâng cấp giọng nói giống Kamisato Ayaka (Hayami Saori) nhất có thể

Cầu nối `/v1/audio/speech` hỗ trợ sẵn **3 tầng tự động**:

1. **Tầng 1 — Fish Audio Ayaka Clone (giống Hayami Saori nhất, 0% GPU):**
   - Model tiếng Nhật tốt nhất đã xác minh: **`神里綾華`** (1,502+ creators) — `reference_id`: **`28f7be0f887044ae8921fb47f3b71aa6`** (`https://fish.audio/m/28f7be0f887044ae8921fb47f3b71aa6/`)
   - Model tiếng Anh nhiều lượt dùng nhất: `reference_id`: **`2c32246692bd454d891585c85233bc72`**
   - *Lưu ý chi phí:* Fish Audio giao diện web miễn phí 8,000 credits/tháng, nhưng **API `/v1/tts` tính phí Pay-as-you-go riêng** (\$15 / 1M UTF-8 bytes). Nếu muốn dùng, đăng nhập Fish Audio → lấy `FISH_AUDIO_API_KEY` + điền 2 biến lên Render Environment.
2. **Tầng 2 — Edge-TTS (Microsoft Neural `vi-VN-HoaiMyNeural` / `ja-JP-NanamiNeural`, miễn phí vô hạn):**
   - Vì IP datacenter đám mây của Render đôi khi bị Microsoft chặn WebSocket, tớ đã kèm sẵn **[local_tts_proxy.py](./local_tts_proxy.py)** chạy ngay từ IP nhà trên Windows (0% GPU):
     ```powershell
     .venv\Scripts\python.exe .\companion\local_tts_proxy.py
     ```
     Trong **AIRI Desktop → Text-to-Speech (OpenAI Compatible)**, điền `http://127.0.0.1:5055/v1` (API Key tùy ý, Voice `ayaka-vi` hoặc `ayaka-ja`) là có ngay giọng Neural mượt 100%!
3. **Tầng 3 — Google TTS Fallback trên Render:**
   - Tự động kích hoạt nếu gọi thẳng `https://botdiscordayaka.onrender.com/v1/audio/speech` mà Edge-TTS trên Render bị chặn.

---

## 5. Hỗ trợ trực tiếp lúc chơi game (Screen Vision + Voice + Minecraft)

### A. Phím tắt Vision + Voice cho Genshin / HSR / ZZZ / mọi game PC
Cài gói nhẹ riêng trên Windows (không ảnh hưởng Render):
```powershell
pip install -r .\companion\requirements-desktop.txt
Copy-Item .\companion\companion.env.example .\companion\companion.env
# Điền AIRI_API_KEY thật vào companion\companion.env
python .\companion\game_vision_hotkey.py
```
Phím tắt khi đang chơi game (không cần Alt-Tab):
- **`Ctrl+Alt+S`**: Chụp màn hình game hiện tại → Ayaka phân tích đội hình / câu đố / boss → đọc câu trả lời bằng giọng nói.
- **`Ctrl+Alt+V`**: Chụp màn hình + thu micro 5 giây → Groq Whisper nghe câu hỏi → Ayaka trả lời bằng giọng nói.
- **`Ctrl+Alt+Q`**: Tắt công cụ.

Test nhanh không cần mở mic:
```powershell
python .\companion\game_vision_hotkey.py --test-screen "Đội hình này nên build thế nào?" --no-audio
python .\companion\game_vision_hotkey.py --speak "Xin chào Nhà Lữ Hành, Ayaka đã sẵn sàng đồng hành!"
```

### B. Mời Ayaka vào chơi chung Minecraft (`ServerMinecraft` / `Server_Cobblemon_1211`)
Chạy script thiết lập tự động (sẽ cài vào `E:\DuAnCaNhan\Minecraft\airi-minecraft`, giữ sạch repo bot):
```powershell
powershell -ExecutionPolicy Bypass -File .\companion\minecraft_setup.ps1 -AiriApiKey "YOUR_AIRI_API_KEY"
```
Sau đó mở server Minecraft (hoặc **Open to LAN**, sửa `BOT_PORT` trong `.env.local`) và chạy:
```powershell
cd E:\DuAnCaNhan\Minecraft\airi-minecraft
pnpm dev
```
Trong game có thể dùng `#help`, `#follow`, hoặc chat tự nhiên với `KamisatoAyaka`!

---

## 6. Nâng cấp Giai đoạn 16 (Điều khiển Discord bằng giọng nói, WS Bridge, Wake Word & 9 `.vmd`)

### A. Bộ 9 file chuyển động `.vmd` (đã sửa tay ôm sát giáp & thêm 5 cảm xúc)
Vào **AIRI Desktop → `▶ Hoạt ảnh`**, xóa bản cũ (`Ayaka_Thinking_v3.vmd`, `Ayaka_LadyPose_v4.vmd`) rồi nhập bộ mới trong `companion/models/`:
- **Idle lặp kín (8s):** `Ayaka_Thinking_v4.vmd` (suy tư ôm sát giáp ngực), `Ayaka_LadyPose_v5.vmd` (trà đạo so le 2 tay ôm sát giáp), `Ayaka_Gentle_v3.vmd`.
- **Cử chỉ 1 lần:** `Ayaka_Wave_v3.vmd`, `Ayaka_Happy_v1.vmd`, `Ayaka_Curious_v1.vmd`, `Ayaka_Surprised_v1.vmd`, `Ayaka_Bow_v1.vmd`, `Ayaka_Nod_v1.vmd`.

### B. Đồng bộ ký ức Discord ↔ AIRI 3D & Ra lệnh Discord bằng giọng nói
Đặt thêm 2 biến tùy chọn trên **Render Dashboard → Environment**:
- `DISCORD_OWNER_ID`: ID tài khoản Discord của cậu (bật Developer Mode → chuột phải avatar → Copy User ID).
- `PRIMARY_GUILD_ID`: ID server chính cậu dùng với AIRI 3D (để trống bot tự chọn server đầu tiên).

Sau đó cậu có thể nói trực tiếp với Ayaka 3D:
- *"Điểm danh giúp tớ"* / *"Nhận quà tháng"*
- *"Tớ còn bao nhiêu nguyên thạch / pity?"*
- *"Bật bài Lofi chill trên Discord"* / *"Qua bài nhạc"* / *"Tạm dừng nhạc"* / *"Tắt nhạc Discord"*
- *"Trên Discord có ai online không?"* / *"Nhắc tớ 30 phút nữa đánh boss"*

### C. Đẩy Screen Vision & Nhắc uống nước/Nhựa thẳng vào cửa sổ AIRI 3D (`ws://127.0.0.1:6121/ws`)
1. Trong **AIRI Desktop → Cài Đặt → Server Channel**, sao chép token (nếu AIRI yêu cầu xác thực — xem thêm trong `%APPDATA%\ai.moeru.airi\server-channel-config.json`).
2. Dán vào `AIRI_WS_TOKEN=` trong cả `companion/companion.env` và `E:\DuAnCaNhan\Minecraft\airi-minecraft\.env.local`.
3. Kiểm tra nhanh kết nối WS:
   ```powershell
   .venv\Scripts\python.exe .\companion\game_vision_hotkey.py --push-airi "Xin chào Ayaka!"
   ```
4. Khi chạy `game_vision_hotkey.py`, bấm `Ctrl+Alt+S` / `Ctrl+Alt+V` sẽ tự đẩy kết quả Vision thẳng sang **Ayaka 3D** (nhép miệng + giọng Nhật Vietsub). Hệ thống nền cũng nhắc uống nước/nghỉ mắt mỗi **60 phút** và nhắc kiểm tra Nhựa lúc **21:30** & **02:30** (thêm `--no-reminders` hoặc `--local-audio` nếu muốn tắt).

### D. Bật Từ đánh thức (`Wake Word` — *"Ayaka ơi!"*)
1. Vào **AIRI Desktop → Cài Đặt → Thính giác (Nghe) → Từ đánh thức (Wake Word)**.
2. Chọn đúng micro đầu vào, bật chế độ **VAD / Từ đánh thức** và nhập từ khóa ngắn rõ ràng (ví dụ: `Ayaka` hoặc `Ayaka ơi`).
3. Mẹo: Đặt ngưỡng mic vừa đủ tránh tiếng quạt/phím cơ kích hoạt nhầm; nếu gặp lỗi tải mô hình offline thì kiểm tra kết nối mạng ở lần bật đầu tiên.

### E. Đồng bộ `airi-minecraft` → AIRI 3D
Từ Giai đoạn 16–17, `airi-minecraft` giữ **chế độ yên lặng mặc định** (`BOT_PROACTIVE_MODE=false`, `BOT_PROACTIVE_VOICE=false`) để Ayaka 3D không tự bình luận làm phiền khi chơi. Cậu có thể bật/tắt bất cứ lúc nào trong `.env.local` hoặc chat riêng với bot!

---

## 7. Nâng cấp Giai đoạn 17 (List Nhạc, Trí Nhớ, Vệ Sĩ & Waypoints Minecraft)

### A. Các biến môi trường mới cho `E:\DuAnCaNhan\Minecraft\airi-minecraft\.env.local`
- `BOT_WAYPOINTS_FILE=waypoints.json`: file lưu các tọa độ đã nhớ (hỗ trợ tên tiếng Việt không dấu).
- `BOT_BODYGUARD_DEFAULT=true`: tự động đánh quái thù địch quanh chủ nhân/bot và tự ăn đồ ăn tốt khi đói/mất máu.
- `BOT_BODYGUARD_RANGE=8`: tầm bảo vệ (4–24 block).
- `BOT_PROACTIVE_MODE=false`: bật `true` để bot whisper nhắc khi máu thấp, trời sắp tối, hoặc nhặt được kim cương/ngọc lục bảo/netherite (có cooldown chống spam).
- `BOT_PROACTIVE_VOICE=false`: bật `true` nếu muốn đẩy các cảnh báo chủ động đó sang giọng nói AIRI 3D.

### B. Các câu nói mẫu trong Minecraft & AIRI 3D
- **Nhạc Discord (15 hành động):** *"Mở list nhạc của Đạt Ka"*, *"Phát những bài đã từng nghe"*, *"Mở list yêu thích"*, *"Lưu bài này vào yêu thích"*, *"Bật chế độ radio"*, *"Trộn hàng đợi"*, *"Lặp bài này"*, *"Giảm âm lượng nhạc"*, *"Hàng đợi có bài gì?"*.
- **Waypoints Minecraft:** *"Nhớ chỗ này là nhà"*, *"Dẫn tớ về nhà"*, *"Danh sách tọa độ"*, *"Xóa tọa độ nhà"*.
- **Vệ sĩ & Chủ động:** *"Tắt/Bật chế độ vệ sĩ"*, *"Tắt tự ăn"*, *"Bật cảnh báo chủ động"*.
- **Trí nhớ, Thời tiết, Gacha & Thiện cảm (AIRI 3D):** *"Nhớ giúp tớ là tớ thích trà xanh"*, *"Cậu nhớ gì về tớ?"*, *"Thời tiết Sài Gòn thế nào?"*, *"Quay gacha 10 nháy"*, *"Tặng cậu bánh Sakura Mochi"*.
