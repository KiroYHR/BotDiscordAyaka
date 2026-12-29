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

Cầu nối `/v1/audio/speech` hỗ trợ sẵn **2 tầng tự động**:

1. **Tầng 1 — Fish Audio Ayaka Clone (Khuyên dùng, 0% GPU, giống Hayami Saori nhất):**
   - Đăng ký tài khoản miễn phí tại [fish.audio](https://fish.audio).
   - Tìm model giọng **Kamisato Ayaka** do cộng đồng chia sẻ → copy **Reference ID** trên URL.
   - Tạo API Key trong phần tài khoản → điền `FISH_AUDIO_API_KEY` và `FISH_AUDIO_AYAKA_REF_ID` vào Render Environment.
   - Fish Audio đọc rất chuẩn tiếng Nhật đúng chất Ayaka và giữ được âm sắc mềm mại khi đọc tiếng Việt!
2. **Tầng 2 — Edge-TTS (Mặc định sẵn có, miễn phí không giới hạn):**
   - Tự động nhận diện ngôn ngữ: câu tiếng Việt dùng `vi-VN-HoaiMyNeural` (nữ nhẹ nhàng, tinh chỉnh pitch/rate dịu dàng), câu tiếng Nhật dùng `ja-JP-NanamiNeural`.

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
