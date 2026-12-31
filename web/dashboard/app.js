function escapeHtml(str) {
    return String(str || '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

function formatDurationSec(seconds) {
    const sec = Math.max(0, Math.floor(Number(seconds) || 0));
    if (!sec) return '';
    const h = Math.floor(sec / 3600);
    const m = Math.floor((sec % 3600) / 60);
    const s = sec % 60;
    if (h > 0) return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

function formatUptime(seconds) {
    const total = Math.max(0, Math.floor(Number(seconds) || 0));
    const d = Math.floor(total / 86400);
    const h = Math.floor((total % 86400) / 3600);
    const m = Math.floor((total % 3600) / 60);
    if (d > 0) return `${d}d ${h}h ${m}m`;
    if (h > 0) return `${h}h ${m}m`;
    return `${m}m`;
}

// --- Danh mục Sổ Tay Lệnh ---
const COMMANDS_CATALOG = [
    { cmd: '!poll <câu hỏi> | A | B', aliases: '!binhchon, !vote', cat: 'server', catLabel: 'Dịch Vụ Server', desc: 'Tạo bảng bình chọn tương tác bằng nút bấm (tối đa 5 lựa chọn).' },
    { cmd: '!remind <tg> <nội dung>', aliases: '!nhac, !hengio', cat: 'server', catLabel: 'Dịch Vụ Server', desc: 'Đặt nhắc hẹn cá nhân bền vững qua DB (vd: !remind 30m Ăn cơm).' },
    { cmd: '!reminders / !delremind <id>', aliases: '!dsnhac, !xoanhac', cat: 'server', catLabel: 'Dịch Vụ Server', desc: 'Xem danh sách hoặc hủy lời nhắc cá nhân đang chờ.' },
    { cmd: '!tempvoice [setup|off|status]', aliases: '!voicehub, !kenhthoai', cat: 'server', catLabel: 'Dịch Vụ Server', desc: 'Quản lý kênh Hub tự động mở phòng thoại riêng khi bấm vào.' },
    { cmd: '!vname / !vlimit / !vlock', aliases: '!vunlock, Phòng thoại', cat: 'server', catLabel: 'Dịch Vụ Server', desc: 'Chủ phòng thoại tạm tự đổi tên, giới hạn người hoặc khóa/mở phòng.' },
    { cmd: '@Kamisato Ayaka <câu hỏi>', aliases: 'Reply / DM', cat: 'server', catLabel: 'Dịch Vụ Server', desc: 'Hỏi đáp nhanh về dịch vụ Server và kiến thức game HoYoverse (nhân vật, cơ chế, cốt truyện).' },

    { cmd: '!join', aliases: '!j', cat: 'music', catLabel: 'Âm Nhạc', desc: 'Mời Ayaka tham gia kênh thoại bạn đang đứng.' },
    { cmd: '!play <tên bài/link>', aliases: '!p', cat: 'music', catLabel: 'Âm Nhạc', desc: 'Tìm kiếm và phát nhạc (hoặc link playlist) từ YouTube / YouTube Music / SoundCloud.' },
    { cmd: '!playlist <ca sĩ/chủ đề/link>', aliases: '!pl, !list, !mix', cat: 'music', catLabel: 'Âm Nhạc', desc: 'Phát list nhạc theo ca sĩ (vd: Đạt Ka), chủ đề chill hoặc link playlist (Lazy-Queue).' },
    { cmd: '!history [play|top]', aliases: '!lichsu, !danghe', cat: 'music', catLabel: 'Âm Nhạc', desc: 'Xem hoặc phát trộn lại những bài đã từng nghe trong server.' },
    { cmd: '!fav [add|play|remove]', aliases: '!yeuthich', cat: 'music', catLabel: 'Âm Nhạc', desc: 'Lưu bài đang phát, xem, xóa hoặc phát list nhạc Yêu thích.' },
    { cmd: '!autoplay', aliases: '!radio, !ap', cat: 'music', catLabel: 'Âm Nhạc', desc: 'Bật/tắt Radio tự động phát bài cùng gu trên YouTube Music khi hết hàng đợi.' },
    { cmd: '!queue / !shuffle / !loop / !volume', aliases: '!q, !tron, !vol', cat: 'music', catLabel: 'Âm Nhạc', desc: 'Xem hàng đợi, trộn nhạc, đổi chế độ lặp (off/one/all) và chỉnh âm lượng (10–100%).' },
    { cmd: '!ytm <tên bài/link>', aliases: '!ytmusic, !ym', cat: 'music', catLabel: 'Âm Nhạc', desc: 'Tìm và phát bản audio chính thức trên YouTube Music (Opus Passthrough / 192 kbps).' },
    { cmd: '!pause / !resume', aliases: 'Nút ⏯️', cat: 'music', catLabel: 'Âm Nhạc', desc: 'Tạm dừng hoặc tiếp tục phát bản nhạc hiện tại.' },
    { cmd: '!skip', aliases: '!s', cat: 'music', catLabel: 'Âm Nhạc', desc: 'Bỏ qua bài đang phát để chuyển sang bài kế tiếp trong hàng đợi.' },
    { cmd: '!stop', aliases: '!leave, !disconnect', cat: 'music', catLabel: 'Âm Nhạc', desc: 'Dừng phát nhạc, xóa hàng đợi và rời khỏi kênh thoại.' },
    { cmd: '!lyrics', aliases: '!loibaihat', cat: 'music', catLabel: 'Âm Nhạc', desc: 'Tra cứu lời bài hát đang phát.' },
    { cmd: '!remember / !memories / !forget', aliases: '!nho, !trinho, !quen', cat: 'server', catLabel: 'Dịch Vụ Server', desc: 'Lưu, xem hoặc xóa trí nhớ dài hạn của Ayaka về cậu (đồng bộ Discord ↔ AIRI 3D).' },
    { cmd: '!rolesetup [all|staff|game|clone]', aliases: '!setuprole, !taorole', cat: 'server', catLabel: 'Dịch Vụ Server', desc: 'Tạo/gắn bộ 8 Role cốt lõi: Chủ Phòng Trà, Quản Lý, 4 Role Game (Giftcode) & Clone (mốc Level chỉ là Thành Tựu).' },
    { cmd: '!roleperms', aliases: '!phanquyen, !setupperms', cat: 'server', catLabel: 'Dịch Vụ Server', desc: 'Tự áp bộ phân quyền chuẩn cho @everyone, Quản Lý Phòng Trà, 4 Role Game & hạn chế cho Clone.' },
    { cmd: '!setmanager / !setclone @user', aliases: '!quanly, !clone', cat: 'server', catLabel: 'Dịch Vụ Server', desc: 'Bổ nhiệm Quản Lý Phòng Trà (chỉ Chủ) hoặc gắn nhãn tài khoản phụ Clone.' },
    { cmd: '!title <tên> [#màu]', aliases: '!danhhieu, !doititle', cat: 'level', catLabel: 'Cấp Độ', desc: 'Tự do đổi Danh Hiệu riêng (miễn phí ở Lv.10 👑, hoặc 1 vé title_ticket / 1.600 💎).' },
    { cmd: '!nickbadge [icon|full|off]', aliases: '!huyhieu, !ganicon', cat: 'level', catLabel: 'Cấp Độ', desc: 'Bật/tắt tự động gắn icon thành tựu (🌱/⚔️/🌸/👑) ngay kế bên tên Discord (nickname).' },
    { cmd: '!syncnicks [icon|full]', aliases: '!gandanhhieu, !syncbadge', cat: 'server', catLabel: 'Dịch Vụ Server', desc: 'Đồng bộ huy hiệu thành tựu kế bên tên cho toàn bộ thành viên trong server.' },
    { cmd: '!channelsetup / !voicesetup [clean]', aliases: '!khoakenh, !setupvoice', cat: 'server', catLabel: 'Dịch Vụ Server', desc: 'Khóa #bản-tin & #code-game chỉ bot nhắn tin; tạo 2 mục thoại & chia 3 phòng game HoYoverse + Minecraft.' },
    { cmd: '!rolepanel / !rolestatus / !myrole / !rolecleanup', aliases: '!bangrole, !xemrole, !donrole', cat: 'server', catLabel: 'Dịch Vụ Server', desc: 'Bảng nút 4 Role Game, xem trạng thái, xem thành tựu Level hoặc xóa 4 Role level cũ thừa.' },
    { cmd: '!affection / !gift <mã>', aliases: '!thiencam, !tangqua', cat: 'gacha', catLabel: 'Gacha & Quà', desc: 'Xem Độ Thiện Cảm với Ayaka và tặng quà bằng Nguyên Thạch.' },

    { cmd: '!gacha [1|10]', aliases: '!quay, !roll', cat: 'gacha', catLabel: 'Gacha & Quà', desc: 'Cầu nguyện nhân vật đa vũ trụ (Genshin, HSR, ZZZ) với tỉ lệ L/SSR/SR/R.' },
    { cmd: '!daily', aliases: '!diemdanh', cat: 'gacha', catLabel: 'Gacha & Quà', desc: 'Điểm danh hằng ngày nhận 160 Nguyên Thạch (+thưởng thú cưng) & giữ chuỗi, reset 03:00.' },
    { cmd: '!monthly', aliases: '!thang', cat: 'gacha', catLabel: 'Gacha & Quà', desc: 'Nhận quà ưu đãi hằng tháng (+1.600 Nguyên Thạch).' },
    { cmd: '!give @bạn <số>', aliases: '!tang, !chuyentien', cat: 'gacha', catLabel: 'Gacha & Quà', desc: 'Tặng Nguyên Thạch cho bạn bè (tối đa 500 💎/tháng/mỗi người nhận).' },
    { cmd: '!shop', aliases: '!cuahang, !store', cat: 'gacha', catLabel: 'Gacha & Quà', desc: 'Mở cửa hàng mua nền thẻ !rank, thú cưng đồng hành và buff minigame.' },
    { cmd: '!buy <mã>', aliases: '!mua', cat: 'gacha', catLabel: 'Gacha & Quà', desc: 'Mua vật phẩm, thú cưng hoặc nền thẻ !rank từ cửa hàng.' },
    { cmd: '!bag / !equip <mã>', aliases: '!tuido, !trangbi', cat: 'gacha', catLabel: 'Gacha & Quà', desc: 'Xem túi đồ hoặc trang bị nền thẻ !rank / thú cưng (`!equip none` để cất pet).' },

    { cmd: '!wheel <cược>', aliases: '!vongquay, !spin', cat: 'minigame', catLabel: 'Minigame', desc: 'Quay vòng quay may mắn GIF động với hệ số thưởng lên tới x5!' },
    { cmd: '!caro [@bạn] [cược]', aliases: '!xo, !tictactoe', cat: 'minigame', catLabel: 'Minigame', desc: 'Chơi Cờ Caro 5×5 (thắng 4 ô liên tiếp) bằng nút bấm với bạn bè hoặc AI Ayaka.' },
    { cmd: '!coinflip <cược> [sấp/ngửa]', aliases: '!cf, !tungdongxu', cat: 'minigame', catLabel: 'Minigame', desc: 'Tung đồng xu cược Nguyên Thạch để nhân đôi hoặc mất cược.' },
    { cmd: '!rps <cược>', aliases: '!oantuti', cat: 'minigame', catLabel: 'Minigame', desc: 'Chơi Kéo - Búa - Bao cược Nguyên Thạch cùng Ayaka.' },
    { cmd: '!trivia', aliases: '!dovui', cat: 'minigame', catLabel: 'Minigame', desc: 'Đố vui kiến thức HoYoverse (30 giây), người trả lời đúng đầu tiên nhận 50 💎.' },

    { cmd: '!rank [@user]', aliases: '!level, !capdo', cat: 'level', catLabel: 'Cấp Độ', desc: 'Hiển thị thẻ cấp độ PIL kèm thứ hạng, EXP và số Nguyên Thạch.' },

    { cmd: '!gs <UID>', aliases: '!genshin', cat: 'hoyolab', catLabel: 'HoyoLab', desc: 'Tra cứu hồ sơ người chơi Genshin Impact từ HoYoLAB.' },
    { cmd: '!hsr <UID>', aliases: '!starrail', cat: 'hoyolab', catLabel: 'HoyoLab', desc: 'Tra cứu vé thông hành Honkai: Star Rail từ HoYoLAB.' },
    { cmd: '!zzz <UID>', aliases: '!zenless', cat: 'hoyolab', catLabel: 'HoyoLab', desc: 'Tra cứu hồ sơ Proxy Zenless Zone Zero từ HoYoLAB.' },
    { cmd: '!giftcode [gs|hsr|zzz]', aliases: '!code, !redeem', cat: 'hoyolab', catLabel: 'HoyoLab', desc: 'Xem danh sách Giftcode HoYoverse còn hạn kèm link đổi nhanh.' },
    { cmd: '!hoyoreset', aliases: '!resetgame, !lichgame', cat: 'hoyolab', catLabel: 'HoyoLab', desc: 'Đồng hồ đếm ngược Reset Ngày / Tuần / Tháng server Asia (03:00 UTC+7).' },

    { cmd: '!filter <blur|contour|emboss|bw>', aliases: '!boloc', cat: 'system', catLabel: 'Tiện Ích', desc: 'Áp dụng bộ lọc hình ảnh cho ảnh đính kèm hoặc ảnh được reply.' },
    { cmd: '!ping', aliases: 'Độ trễ', cat: 'system', catLabel: 'Tiện Ích', desc: 'Kiểm tra độ trễ kết nối hiện tại của bot.' },
    { cmd: '!sysinfo', aliases: '!hardware, !status', cat: 'system', catLabel: 'Tiện Ích', desc: 'Xem thông số CPU, RAM, ổ cứng và hệ điều hành máy chủ.' },
    { cmd: '!newyear2027 [preview] / !grantall <số>', aliases: '!nammoi2027, !phatqua (Chủ)', cat: 'system', catLabel: 'Tiện Ích', desc: 'Xem đếm ngược & thiệp Quà Chúc Mừng Năm Mới 2027 (+16.000 💎) & phát quà toàn server.' },
    { cmd: '!help', aliases: '!trogiup, !h', cat: 'system', catLabel: 'Tiện Ích', desc: 'Mở bảng hướng dẫn tương tác trực tiếp ngay trên Discord.' },
];

let cmdState = { category: 'all', query: '' };

window.setCommandCategory = function(cat) {
    cmdState.category = cat;
    document.querySelectorAll('#commands-category-filters .filter-btn').forEach(btn => {
        btn.classList.toggle('active', btn.getAttribute('data-cat') === cat);
    });
    window.renderCommands();
};

window.onCommandSearch = function(query) {
    cmdState.query = (query || '').trim().toLowerCase();
    window.renderCommands();
};

window.copyCommand = function(cmdText, btn) {
    const cleanCmd = cmdText.split(' ')[0].replace(/[<\[].*/, '');
    if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(cleanCmd).then(() => {
            if (btn) {
                const old = btn.innerHTML;
                btn.innerHTML = '<i class="fa-solid fa-check"></i> Đã chép';
                setTimeout(() => { btn.innerHTML = old; }, 1400);
            }
        }).catch(() => {});
    }
};

window.renderCommands = function() {
    const grid = document.getElementById('commands-grid');
    if (!grid) return;

    const filtered = COMMANDS_CATALOG.filter(item => {
        if (cmdState.category !== 'all' && item.cat !== cmdState.category) return false;
        if (cmdState.query) {
            const hay = `${item.cmd} ${item.aliases} ${item.desc} ${item.catLabel}`.toLowerCase();
            if (!hay.includes(cmdState.query)) return false;
        }
        return true;
    });

    if (filtered.length === 0) {
        grid.innerHTML = `
            <div class="empty-state" style="grid-column: 1 / -1;">
                <i class="fa-solid fa-ghost"></i>
                <p>Không tìm thấy lệnh nào phù hợp.</p>
            </div>`;
        return;
    }

    grid.innerHTML = filtered.map(item => `
        <div class="command-card glass">
            <div class="command-card-head">
                <span class="cmd-code">${escapeHtml(item.cmd)}</span>
                <button class="btn-copy-cmd" type="button" data-cmd="${escapeHtml(item.cmd)}" onclick="copyCommand(this.dataset.cmd, this)">
                    <i class="fa-solid fa-copy"></i> Copy
                </button>
            </div>
            <div class="cmd-aliases">Lệnh tắt / Phân loại: <strong>${escapeHtml(item.aliases)}</strong></div>
            <div class="cmd-desc">${escapeHtml(item.desc)}</div>
            <span class="cmd-cat-tag">${escapeHtml(item.catLabel)}</span>
        </div>
    `).join('');
};

// --- Theme Sáng / Tối ---
function applyTheme(isDark) {
    document.body.classList.toggle('dark-mode', isDark);
    const root = document.documentElement;
    if (isDark) {
        root.style.removeProperty('--bg-dark');
        root.style.removeProperty('--accent-text');
    } else if (window.latestProfileData && typeof window.applyCharacterTheme === 'function') {
        window.applyCharacterTheme(window.latestProfileData.character || 'ayaka');
    }
    const icon = document.getElementById('theme-toggle-icon');
    const text = document.getElementById('theme-toggle-text');
    if (icon) icon.className = isDark ? 'fa-solid fa-sun' : 'fa-solid fa-moon';
    if (text) text.textContent = isDark ? 'Chế Độ Sáng' : 'Chế Độ Tối';
}

window.toggleTheme = function() {
    const nextDark = !document.body.classList.contains('dark-mode');
    applyTheme(nextDark);
    try {
        localStorage.setItem('ayaka_theme', nextDark ? 'dark' : 'light');
    } catch (e) {}
};

// --- Khởi tạo chính ---
document.addEventListener('DOMContentLoaded', () => {
    try {
        if (localStorage.getItem('ayaka_theme') === 'dark') {
            applyTheme(true);
        }
    } catch (e) {}

    async function fetchStatus() {
        try {
            const response = await fetch('/api/status');
            const data = await response.json();

            const guildEl = document.getElementById('guild-count');
            const userEl = document.getElementById('user-count');
            const pingEl = document.getElementById('ping-value');
            const uptimeStr = formatUptime(data.uptime_seconds);
            const uptimeEl = document.getElementById('uptime-value');
            const botNameEl = document.getElementById('bot-name');

            if (guildEl) guildEl.textContent = data.guilds;
            if (userEl) userEl.textContent = data.users;
            if (uptimeEl) uptimeEl.textContent = uptimeStr;
            if (botNameEl) botNameEl.textContent = data.bot_name;

            if (data.is_owner) {
                if (pingEl && data.latency != null) pingEl.textContent = data.latency + ' ms';
                const sysModel = document.getElementById('sys-model');
                const sysDb = document.getElementById('sys-db');
                const sysUptime = document.getElementById('sys-uptime');
                const sysCogs = document.getElementById('sys-cogs');
                const sysRes = document.getElementById('sys-resources');
                const sysVoice = document.getElementById('sys-voice');

                if (sysModel) sysModel.textContent = data.model_name || 'Dịch Vụ Server ⚡ (No-AI)';
                if (sysDb) sysDb.textContent = data.db_connected ? 'PostgreSQL Đã Kết Nối ✅' : 'Chế độ RAM (Chưa kết nối DB) ⚠️';
                if (sysUptime) sysUptime.textContent = uptimeStr;
                if (sysCogs) sysCogs.textContent = `${data.cogs_count ?? '--'} module`;
                if (sysRes) sysRes.textContent = `CPU ${data.cpu_percent ?? '--'}% • RAM ${data.ram_used_mb ?? '--'} MB (${data.ram_percent ?? '--'}%)`;
                if (sysVoice) sysVoice.textContent = data.opus_loaded ? 'Opus Sẵn Sàng 🎵' : 'Opus Chưa Nạp ⚠️';
            }
        } catch (error) {
            console.error('Lỗi khi lấy trạng thái:', error);
        }
    }

    let currentMusicHTML = '';
    let currentHistoryHTML = '';
    let currentFavsHTML = '';
    let webLyricsOpen = false;

    window.toggleWebLyrics = function() {
        webLyricsOpen = !webLyricsOpen;
        const box = document.getElementById('web-lyrics-box');
        if (box) box.style.display = webLyricsOpen ? 'block' : 'none';
    };

    window.sendWebMusicControl = async function(action, query = '', guildId = '') {
        try {
            const res = await fetch('/api/music/control', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ action, query, guild_id: guildId || window.latestPrimaryGuildId || '' }),
            });
            if (res.status === 401) {
                window.showLoginRequiredModal('điều khiển phát nhạc Discord');
                return;
            }
            const data = await res.json();
            if (!data.ok && data.message) {
                window.showModal('Thông Báo 🎵', data.message);
            } else if (['play', 'playlist', 'history', 'favorites', 'favorite_current', 'remove_favorite'].includes(action) && data.message) {
                window.showModal('Âm Nhạc Discord 🎵', data.message);
            }
            fetchMusic();
        } catch (err) {
            window.showModal('Lỗi', 'Không thể kết nối máy chủ để điều khiển nhạc.');
        }
    };

    window.sendWebMusicFromInput = function(action) {
        const inp = document.getElementById('web-music-query');
        const q = inp ? inp.value.trim() : '';
        if (!q) {
            window.showModal('Thông Báo', 'Cậu hãy nhập tên bài hát, ca sĩ hoặc link playlist trước nhé!');
            return;
        }
        window.sendWebMusicControl(action, q);
    };

    function renderMusicMiniList(containerId, items, mode) {
        const el = document.getElementById(containerId);
        if (!el) return '';
        if (!items || items.length === 0) {
            return mode === 'fav'
                ? '<p class="music-empty-mini">Chưa có bài yêu thích (bấm ❤️ Lưu khi đang phát nhạc).</p>'
                : '<p class="music-empty-mini">Chưa có bài hát nào trong lịch sử.</p>';
        }
        return items.slice(0, 10).map(it => {
            const url = String(it.webpage_url || it.title || '');
            const sub = it.artist ? ` — ${escapeHtml(it.artist)}` : '';
            const countBadge = mode === 'history' && it.play_count ? `<span class="track-badge">${it.play_count} lượt</span>` : '';
            const removeBtn = mode === 'fav'
                ? `<button type="button" class="btn-mini-danger" data-url="${escapeHtml(url)}" onclick="sendWebMusicControl('remove_favorite', this.dataset.url)" title="Xóa">🗑️</button>`
                : '';
            return `
                <div class="music-mini-row">
                    <div class="music-mini-meta">
                        <strong>${escapeHtml(it.title || 'Bài hát')}</strong>${sub} ${countBadge}
                    </div>
                    <div class="music-mini-btns">
                        <button type="button" class="btn-mini-play" data-url="${escapeHtml(url)}" onclick="sendWebMusicControl('play', this.dataset.url)" title="Phát ngay">▶️</button>
                        ${removeBtn}
                    </div>
                </div>
            `;
        }).join('');
    }

    async function fetchMusic() {
        try {
            const response = await fetch('/api/music');
            const data = await response.json();
            if (data.primary_guild_id) window.latestPrimaryGuildId = data.primary_guild_id;

            const musicContainer = document.getElementById('music-container');
            if (!musicContainer) return;

            let newHTML = '';
            if (data.playing && data.tracks.length > 0) {
                data.tracks.forEach(track => {
                    const dur = formatDurationSec(track.duration);
                    const pos = formatDurationSec((track.position_ms || 0) / 1000);
                    const pct = track.duration_ms > 0 ? Math.min(100, Math.max(0, Math.round((track.position_ms / track.duration_ms) * 100))) : 0;
                    const sourceLabels = {
                        ytmusic: 'YouTube Music',
                        youtube: 'YouTube',
                        soundcloud: 'SoundCloud',
                    };
                    const sourceName = sourceLabels[track.source] || track.source || '';
                    const sourceBadge = sourceName ? `<span class="track-badge">${escapeHtml(sourceName)}</span>` : '';
                    const audioModeBadge = track.audio_mode ? `<span class="track-badge">${escapeHtml(track.audio_mode)}</span>` : '';
                    const loopLabels = ['Lặp: Tắt', '🔂 1 Bài', '🔁 Hàng Đợi'];
                    const loopLabel = loopLabels[Number(track.loop_mode) || 0] || 'Lặp: Tắt';
                    const queueInfo = track.queue_count > 0 ? `<span><i class="fa-solid fa-list"></i> +${track.queue_count} bài chờ</span>` : '';
                    const durInfo = dur ? `<span><i class="fa-solid fa-clock"></i> ${pos || '00:00'} / ${dur}</span>` : '';
                    const thumbHTML = track.thumbnail
                        ? `<img src="${escapeHtml(track.thumbnail)}" alt="Cover" class="track-thumb" onerror="this.style.display='none'">`
                        : `<div class="track-icon"><i class="fa-solid fa-music"></i></div>`;
                    const gid = escapeHtml(track.guild_id || '');
                    const queueItemsHtml = (track.queue || []).slice(0, 6).map(q =>
                        `<li><strong>${q.index}.</strong> ${escapeHtml(q.clean_title || q.title)}${q.artist ? ` — <em>${escapeHtml(q.artist)}</em>` : ''}</li>`
                    ).join('');
                    const lyricsHtml = track.plain_lyrics
                        ? `<pre class="web-lyrics-pre">${escapeHtml(track.plain_lyrics)}</pre>`
                        : '<p class="music-empty-mini">Chưa có lời đồng bộ cho bản phối này.</p>';

                    newHTML += `
                        <div class="track-item track-item-expanded">
                            <div class="track-main-row">
                                ${thumbHTML}
                                <div class="track-info">
                                    <h4>${escapeHtml(track.clean_title || track.title)}</h4>
                                    <div class="track-meta">
                                        <span><i class="fa-solid fa-server"></i> ${escapeHtml(track.server)}</span>
                                        ${durInfo}
                                        ${queueInfo}
                                        ${sourceBadge}
                                        ${audioModeBadge}
                                    </div>
                                    <div class="music-progress-track">
                                        <div class="music-progress-fill" style="width: ${pct}%;"></div>
                                    </div>
                                </div>
                            </div>
                            <div class="music-control-row">
                                <button type="button" class="btn-music-ctrl" onclick="sendWebMusicControl('${track.is_paused ? 'resume' : 'pause'}', '', '${gid}')">${track.is_paused ? '▶️ Tiếp tục' : '⏸️ Tạm dừng'}</button>
                                <button type="button" class="btn-music-ctrl" onclick="sendWebMusicControl('skip', '', '${gid}')">⏭️ Qua bài</button>
                                <button type="button" class="btn-music-ctrl danger" onclick="sendWebMusicControl('stop', '', '${gid}')">⏹️ Dừng</button>
                                <button type="button" class="btn-music-ctrl" onclick="sendWebMusicControl('shuffle', '', '${gid}')">🔀 Trộn</button>
                                <button type="button" class="btn-music-ctrl" onclick="sendWebMusicControl('loop', '', '${gid}')">${loopLabel}</button>
                                <button type="button" class="btn-music-ctrl ${track.autoplay ? 'active' : ''}" onclick="sendWebMusicControl('autoplay', '', '${gid}')">♾️ Radio: ${track.autoplay ? 'Bật' : 'Tắt'}</button>
                                <button type="button" class="btn-music-ctrl" onclick="sendWebMusicControl('favorite_current', '', '${gid}')">❤️ Lưu</button>
                                <button type="button" class="btn-music-ctrl" onclick="sendWebMusicControl('volume', '-10', '${gid}')">🔉</button>
                                <span class="music-vol-label">${Number(track.volume ?? 100)}%</span>
                                <button type="button" class="btn-music-ctrl" onclick="sendWebMusicControl('volume', '+10', '${gid}')">🔊</button>
                                <button type="button" class="btn-music-ctrl" onclick="toggleWebLyrics()">📜 Lời bài hát</button>
                            </div>
                            <div id="web-lyrics-box" class="web-lyrics-box" style="display: ${webLyricsOpen ? 'block' : 'none'};">${lyricsHtml}</div>
                            ${queueItemsHtml ? `<div class="web-queue-box"><strong>Sắp phát:</strong><ul>${queueItemsHtml}</ul></div>` : ''}
                        </div>
                    `;
                });
            } else {
                newHTML = `
                    <div class="empty-state">
                        <i class="fa-solid fa-compact-disc"></i>
                        <p>Không có âm điệu nào đang được gảy...</p>
                    </div>
                `;
            }

            if (currentMusicHTML !== newHTML) {
                musicContainer.innerHTML = newHTML;
                currentMusicHTML = newHTML;
            }

            const histEl = document.getElementById('music-history-list');
            const newHist = renderMusicMiniList('music-history-list', data.history || [], 'history');
            if (histEl && currentHistoryHTML !== newHist) {
                histEl.innerHTML = newHist;
                currentHistoryHTML = newHist;
            }

            const favEl = document.getElementById('music-favorites-list');
            const newFavs = renderMusicMiniList('music-favorites-list', data.favorites || [], 'fav');
            if (favEl && currentFavsHTML !== newFavs) {
                favEl.innerHTML = newFavs;
                currentFavsHTML = newFavs;
            }
        } catch (error) {
            console.error('Lỗi khi lấy thông tin nhạc:', error);
        }
    }

    const moods = [
        'Đang rất háo hức 🌸',
        'Hơi bối rối một chút... ❄️',
        'Vui vẻ như ngày hội mùa hè 🎆',
        'Đang tập trung suy nghĩ 📚',
        'Cảm thấy bình yên 🍵',
        'Muốn ăn Sakura Mochi 🍡',
        'Muốn gặp nhà lữ hành 🗡️',
        'Hơi xấu hổ một chút 😳',
        'Nhớ nhà 🎐',
    ];

    function updateMood() {
        const num = Math.floor(Math.random() * 8) + 1;
        const filename = num === 1 ? 'AyakaEmoji.jpg' : `AyakaEmoji${num}.jpg`;
        const randomMoodText = moods[Math.floor(Math.random() * moods.length)];

        const moodImg = document.getElementById('mood-avatar');
        const moodText = document.getElementById('mood-text');

        if (moodImg && moodText) {
            const newSrc = `/assets/emojis/${filename}`;
            moodImg.style.opacity = 0;
            moodText.style.opacity = 0;
            setTimeout(() => {
                moodImg.src = newSrc;
                moodText.textContent = randomMoodText;
                moodImg.style.opacity = 1;
                moodText.style.opacity = 1;
            }, 300);
        }
    }

    const moodAvatarEl = document.getElementById('mood-avatar');
    const moodTextEl = document.getElementById('mood-text');
    if (moodAvatarEl) moodAvatarEl.style.transition = 'opacity 0.3s ease';
    if (moodTextEl) moodTextEl.style.transition = 'opacity 0.3s ease';

    function createParticles() {
        const container = document.getElementById('particles-container');
        if (!container) return;

        for (let i = 0; i < 20; i++) {
            const particle = document.createElement('div');
            const isSakura = Math.random() > 0.5;
            particle.classList.add('particle', isSakura ? 'sakura' : 'snow');
            particle.textContent = isSakura ? '🌸' : '❄️';
            particle.style.left = `${Math.random() * 98 + 1}%`;
            const duration = Math.random() * 10 + 8;
            const delay = Math.random() * 10;
            particle.style.animationDuration = `${duration}s, 4s`;
            particle.style.animationDelay = `${delay}s, ${delay}s`;
            particle.style.fontSize = `${Math.random() * 0.7 + 0.8}em`;
            container.appendChild(particle);
        }
    }

    createParticles();
    fetchStatus();
    fetchMusic();
    updateMood();
    window.loadChannels();
    window.loadSystemAlarms();
    window.loadSchedules();
    window.fetchLeaderboard();
    window.fetchUserProfile();
    window.renderCommands();

    if (window.location.hash) {
        const hash = window.location.hash.substring(1);
        if (['dashboard', 'schedule', 'leaderboard', 'gacha', 'commands', 'profile', 'system'].includes(hash)) {
            window.switchTab(hash);
        }
    }

    setInterval(fetchStatus, 3000);
    setInterval(fetchMusic, 3000);
    setInterval(updateMood, 10000);
    setInterval(window.fetchLeaderboard, 60000);
});

// --- Logic Custom Modal ---
function resetModalButtons(btnOk, btnCancel) {
    const newBtnOk = btnOk.cloneNode(true);
    const newBtnCancel = btnCancel.cloneNode(true);
    btnOk.parentNode.replaceChild(newBtnOk, btnOk);
    btnCancel.parentNode.replaceChild(newBtnCancel, btnCancel);
    return { newBtnOk, newBtnCancel };
}

window.showModal = function(title, message, isConfirm = false, onConfirm = null) {
    const modal = document.getElementById('custom-modal');
    const titleEl = document.getElementById('modal-title');
    const msgEl = document.getElementById('modal-message');
    const btnOk = document.getElementById('modal-btn-ok');
    const btnCancel = document.getElementById('modal-btn-cancel');
    const iconEl = document.getElementById('modal-icon');

    titleEl.textContent = title;
    msgEl.textContent = message;

    if (isConfirm) {
        iconEl.innerHTML = '<i class="fa-solid fa-circle-question"></i>';
        iconEl.className = 'modal-icon warning';
        btnCancel.style.display = 'block';
    } else if (title.toLowerCase().includes('lỗi')) {
        iconEl.innerHTML = '<i class="fa-solid fa-circle-xmark"></i>';
        iconEl.className = 'modal-icon warning';
        btnCancel.style.display = 'none';
    } else {
        iconEl.innerHTML = '<i class="fa-solid fa-circle-check"></i>';
        iconEl.className = 'modal-icon';
        btnCancel.style.display = 'none';
    }

    modal.classList.add('active');
    const { newBtnOk, newBtnCancel } = resetModalButtons(btnOk, btnCancel);
    newBtnOk.onclick = () => {
        modal.classList.remove('active');
        if (onConfirm) onConfirm();
    };
    newBtnCancel.onclick = () => modal.classList.remove('active');
};

window.showHtmlModal = function(titleHtml, bodyHtml, iconClass = 'fa-solid fa-star') {
    const modal = document.getElementById('custom-modal');
    const titleEl = document.getElementById('modal-title');
    const msgEl = document.getElementById('modal-message');
    const btnOk = document.getElementById('modal-btn-ok');
    const btnCancel = document.getElementById('modal-btn-cancel');
    const iconEl = document.getElementById('modal-icon');

    iconEl.className = 'modal-icon';
    iconEl.innerHTML = `<i class="${iconClass}"></i>`;
    titleEl.innerHTML = titleHtml;
    msgEl.innerHTML = bodyHtml;
    btnCancel.style.display = 'none';

    modal.classList.add('active');
    const { newBtnOk } = resetModalButtons(btnOk, btnCancel);
    newBtnOk.onclick = () => modal.classList.remove('active');
};

// --- Logic Quản lý Lịch Trình (Schedules) ---
let channelsData = [];

window.loadChannels = function() {
    const guildSelect = document.getElementById('guild-select');
    const channelSelect = document.getElementById('channel-select');
    if (!guildSelect || !channelSelect) return;

    if (guildSelect.options.length <= 1 && channelsData.length === 0) {
        fetch('/api/channels').then(res => {
            if (res.status === 401) return null;
            return res.json();
        }).then(data => {
            if (!Array.isArray(data)) return;
            channelsData = data;
            const seenGuilds = new Map();
            channelsData.forEach(c => {
                if (!seenGuilds.has(c.guild_id)) {
                    const fallbackGuild = (c.name.split(' (')[1] || '').replace(/\)$/, '');
                    seenGuilds.set(c.guild_id, c.guild_name || fallbackGuild || c.guild_id);
                }
            });

            seenGuilds.forEach((guildName, gid) => {
                const opt = document.createElement('option');
                opt.value = gid;
                opt.textContent = guildName;
                guildSelect.appendChild(opt);
            });

            if (seenGuilds.size === 1) {
                guildSelect.value = seenGuilds.keys().next().value;
                window.loadChannels();
            }
        }).catch(err => console.error('Lỗi tải danh sách kênh:', err));
        return;
    }

    const selectedGuild = guildSelect.value;
    channelSelect.innerHTML = '<option value="">-- Chọn Kênh --</option>';
    if (selectedGuild) {
        channelsData.filter(c => c.guild_id === selectedGuild).forEach(c => {
            const opt = document.createElement('option');
            opt.value = c.id;
            opt.textContent = c.channel_name || c.name.split(' ')[0];
            channelSelect.appendChild(opt);
        });
    }
};

window.loadSystemAlarms = async function() {
    const timeEl = document.getElementById('bot-vn-time');
    const listEl = document.getElementById('system-alarms-list');
    if (!listEl) return;

    try {
        const res = await fetch('/api/schedules/system');
        if (res.status === 401) {
            if (timeEl) timeEl.textContent = '🔒 Đăng nhập để xem lịch trình';
            listEl.innerHTML = '<div class="empty-state"><p>Đăng nhập Discord để xem báo thức cố định và kênh nhận tin của máy chủ.</p></div>';
            return;
        }
        const data = await res.json();
        if (timeEl) {
            const loopState = data.loop_running ? 'Vòng lặp đang chạy' : 'Chưa kích hoạt';
            timeEl.textContent = `🕒 Giờ Bot: ${data.bot_time || '--:--'} • ${loopState}`;
        }

        const alarms = Array.isArray(data.alarms) ? data.alarms : [];
        listEl.innerHTML = alarms.map(a => {
            const icon = a.kind === '6am' ? '☀️' : '🌙';
            const targets = Array.isArray(a.targets) ? a.targets : [];
            const targetHtml = targets.length > 0
                ? targets.map(t => `<span class="alarm-target-tag ${t.ok ? 'ok' : 'warn'}">${t.ok ? '✅' : '⚠️'} ${escapeHtml(t.channel)} (${escapeHtml(t.guild)})</span>`).join(' ')
                : '<span class="alarm-target-tag warn">⚠️ Chưa kết nối máy chủ</span>';

            return `
                <div class="system-alarm-card">
                    <div class="system-alarm-info">
                        <strong>${icon} ${escapeHtml(a.time_str)} — ${escapeHtml(a.title)}</strong>
                        <div class="alarm-targets-row">${targetHtml}</div>
                    </div>
                    <button class="btn-test-alarm" type="button" onclick="testSchedule('${escapeHtml(a.kind)}', null, this)">
                        <i class="fa-solid fa-paper-plane"></i> Gửi thử
                    </button>
                </div>
            `;
        }).join('');
    } catch (e) {
        console.error('Lỗi tải báo thức cố định:', e);
    }
};

window.testSchedule = async function(kind, id = null, btn = null) {
    const oldHtml = btn ? btn.innerHTML : '';
    if (btn) {
        btn.disabled = true;
        btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Đang gửi...';
    }
    try {
        const res = await fetch('/api/schedules/test', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ kind, id }),
        });
        if (res.status === 401) {
            window.showLoginRequiredModal('gửi thử lịch trình lên Discord');
        } else {
            const data = await res.json();
            window.showModal(data.success ? 'Gửi Thử Thành Công 🔔' : 'Thông Báo', data.msg || 'Đã thực hiện.');
        }
    } catch (e) {
        window.showModal('Lỗi', 'Không thể kết nối máy chủ: ' + e);
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.innerHTML = oldHtml;
        }
    }
};

window.saveSchedule = async function() {
    const guild_id = document.getElementById('guild-select').value;
    const channel_id = document.getElementById('channel-select').value;
    const time_str = document.getElementById('time-input').value;
    const weather_location = document.getElementById('weather-input').value;
    const prompt = document.getElementById('prompt-input').value;

    if (!guild_id || !channel_id || !time_str || !prompt) {
        window.showModal('Thông Báo', 'Vui lòng điền đầy đủ các trường bắt buộc!');
        return;
    }

    const btn = document.getElementById('btn-save-schedule');
    btn.textContent = 'Đang lưu...';
    btn.disabled = true;

    try {
        const res = await fetch('/api/schedules', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ guild_id, channel_id, time_str, prompt, weather_location })
        });
        if (res.status === 401) {
            window.showLoginRequiredModal('tạo lịch trình mới');
        } else {
            const data = await res.json();
            if (data.success) {
                window.showModal('Thành Công', 'Đã lưu lịch trình thành công!');
                document.getElementById('time-input').value = '';
                document.getElementById('weather-input').value = '';
                document.getElementById('prompt-input').value = '';
                window.loadSchedules();
            } else {
                window.showModal('Lỗi', data.error || 'Không thể lưu lịch trình.');
            }
        }
    } catch (e) {
        window.showModal('Lỗi', 'Lỗi kết nối: ' + e);
    }
    btn.textContent = 'Lưu Lịch Trình';
    btn.disabled = false;
};

window.loadSchedules = async function() {
    const list = document.getElementById('schedule-list');
    if (!list) return;

    try {
        const res = await fetch('/api/schedules');
        if (res.status === 401) {
            list.innerHTML = '<div class="empty-state"><p>Đăng nhập Discord để xem &amp; quản lý lịch trình của máy chủ.</p></div>';
            return;
        }
        const data = await res.json();

        if (!Array.isArray(data) || data.length === 0) {
            list.innerHTML = '<div class="empty-state"><p>Chưa có lịch trình tùy chỉnh nào. Báo thức cố định 06:00 &amp; 22:00 ở phía trên vẫn luôn hoạt động mỗi ngày!</p></div>';
            return;
        }

        let html = '';
        data.forEach(item => {
            const promptPreview = item.prompt.length > 60 ? item.prompt.substring(0, 60) + '...' : item.prompt;
            const weatherTag = item.weather_location ? `🌤️ ${escapeHtml(item.weather_location)}` : 'Chỉ nhắc nhở';
            const chName = escapeHtml(item.channel_name || `#${item.channel_id}`);
            const statusClass = item.channel_ok ? 'ok' : 'warn';
            const statusTxt = item.channel_ok ? `${chName}` : `⚠️ ${chName} (kiểm tra quyền)`;
            html += `
                <div class="schedule-item">
                    <div class="info">
                        <h4>⏰ ${escapeHtml(item.time_str)} • ${weatherTag}</h4>
                        <p class="schedule-meta-channel">
                            <span class="alarm-target-tag ${statusClass}">${statusTxt}</span>
                            <span class="schedule-guild-tag">${escapeHtml(item.guild_name || '')}</span>
                        </p>
                        <p><strong>Nội dung:</strong> ${escapeHtml(promptPreview)}</p>
                    </div>
                    <div class="schedule-item-actions">
                        <button class="btn-test-alarm btn-test-mini" type="button" onclick="testSchedule('custom', ${Number(item.id)}, this)" title="Gửi thử ngay">
                            <i class="fa-solid fa-paper-plane"></i>
                        </button>
                        <button class="btn-delete" onclick="deleteSchedule(${Number(item.id)})" title="Xóa lịch"><i class="fa-solid fa-trash"></i></button>
                    </div>
                </div>
            `;
        });
        list.innerHTML = html;
    } catch (e) {
        console.error('Lỗi tải lịch trình:', e);
    }
};

window.deleteSchedule = function(id) {
    window.showModal('Xác Nhận', 'Bạn có chắc muốn xóa lịch trình này?', true, async () => {
        try {
            const res = await fetch('/api/schedules?id=' + id, { method: 'DELETE' });
            const data = await res.json();
            if (data.success) {
                window.loadSchedules();
            } else {
                window.showModal('Lỗi', data.error || 'Không thể xóa lịch trình.');
            }
        } catch (e) {
            window.showModal('Lỗi', 'Lỗi kết nối: ' + e);
        }
    });
};

// --- Logic Chuyển Tab (Navigation) ---
window.isDashboardOwner = false;

window.switchTab = function(tabId) {
    if (tabId === 'system' && !window.isDashboardOwner) {
        tabId = 'dashboard';
    }
    document.querySelectorAll('.nav-btn').forEach(btn => btn.classList.remove('active'));
    document.querySelectorAll('.tab-pane').forEach(tab => tab.classList.remove('active'));

    const btn = document.getElementById('btn-tab-' + tabId);
    const pane = document.getElementById('tab-' + tabId);
    if (btn) btn.classList.add('active');
    if (pane) pane.classList.add('active');

    if (tabId === 'schedule') {
        window.loadSystemAlarms();
        window.loadSchedules();
    } else if (tabId === 'gacha' && typeof loadGachaCollection === 'function') {
        loadGachaCollection();
    } else if (tabId === 'commands') {
        window.renderCommands();
    } else if (tabId === 'profile') {
        window.fetchUserProfile();
    }
};

// --- Logic Bảng Xếp Hạng (Leaderboard) ---
window.fetchLeaderboard = async function() {
    try {
        const response = await fetch('/api/leaderboard');
        const users = await response.json();
        const tbody = document.getElementById('lb-body');
        if (!tbody) return;

        if (users.length === 0) {
            tbody.innerHTML = '<tr><td colspan="4" style="text-align: center; padding: 2rem;">Chưa có ai trong danh sách!</td></tr>';
            return;
        }

        let html = '';
        users.forEach(user => {
            let rankClass = '';
            if (user.rank === 1) rankClass = 'rank-1';
            else if (user.rank === 2) rankClass = 'rank-2';
            else if (user.rank === 3) rankClass = 'rank-3';

            html += `
                <tr class="lb-row ${rankClass}">
                    <td class="lb-cell">#${user.rank}</td>
                    <td class="lb-cell">
                        <div class="user-info">
                            <img src="${escapeHtml(user.avatar)}" alt="Avatar" class="user-avatar" onerror="this.src='https://cdn.discordapp.com/embed/avatars/0.png'">
                            <div>
                                <div class="user-name">${escapeHtml(user.display_name)}</div>
                                <div class="user-tag">@${escapeHtml(user.username)}</div>
                            </div>
                        </div>
                    </td>
                    <td class="lb-cell">
                        <span class="level-badge">${Number(user.level) >= 10 ? '👑 Lv. 10 MAX' : `Lv. ${user.level}`}</span>
                    </td>
                    <td class="lb-cell">
                        ✨ ${Number(user.exp).toLocaleString()} EXP
                    </td>
                </tr>
            `;
        });
        tbody.innerHTML = html;
    } catch (error) {
        console.error('Lỗi:', error);
        const tbody = document.getElementById('lb-body');
        if (tbody) tbody.innerHTML = '<tr><td colspan="4" style="text-align: center; color: red;">Lỗi tải dữ liệu!</td></tr>';
    }
};

// --- Logic Đăng Nhập, Hồ Sơ & Cửa Hàng ---
window.latestProfileData = null;
let activeProfileSubTab = 'overview';
let activeShopCat = 'all';

window.showLoginRequiredModal = function(actionText = 'sử dụng tính năng này') {
    window.showHtmlModal(
        '🔐 Cần Đăng Nhập Discord',
        `<p style="margin-bottom: 12px;">Cậu cần đăng nhập tài khoản Discord để <strong>${escapeHtml(actionText)}</strong> và đồng bộ Nguyên Thạch với bot!</p>
         <a href="/login" class="btn-primary" style="display:inline-flex;align-items:center;gap:8px;width:auto;text-decoration:none;"><i class="fa-brands fa-discord"></i> Đăng nhập Discord ngay</a>`,
        'fa-brands fa-discord'
    );
};

window.switchProfileSubTab = function(subTab) {
    activeProfileSubTab = subTab === 'shop' ? 'shop' : 'overview';
    const overBtn = document.getElementById('subtab-btn-overview');
    const shopBtn = document.getElementById('subtab-btn-shop');
    const overPane = document.getElementById('profile-sub-overview');
    const shopPane = document.getElementById('profile-sub-shop');

    if (overBtn) overBtn.classList.toggle('active', activeProfileSubTab === 'overview');
    if (shopBtn) shopBtn.classList.toggle('active', activeProfileSubTab === 'shop');
    if (overPane) overPane.classList.toggle('active', activeProfileSubTab === 'overview');
    if (shopPane) shopPane.classList.toggle('active', activeProfileSubTab === 'shop');
};

window.setShopCategoryFilter = function(cat) {
    activeShopCat = ['themes', 'pets', 'buffs'].includes(cat) ? cat : 'all';
    document.querySelectorAll('#shop-category-filters .filter-btn').forEach(btn => {
        btn.classList.toggle('active', btn.getAttribute('data-shop-cat') === activeShopCat);
    });
    const map = {
        themes: document.getElementById('shop-sec-themes'),
        pets: document.getElementById('shop-sec-pets'),
        buffs: document.getElementById('shop-sec-buffs'),
    };
    Object.entries(map).forEach(([key, el]) => {
        if (el) el.style.display = (activeShopCat === 'all' || activeShopCat === key) ? 'block' : 'none';
    });
};

window.jumpToShopCategory = function(cat = 'all') {
    window.switchProfileSubTab('shop');
    window.setShopCategoryFilter(cat);
};

window.applyCharacterTheme = function(themeId) {
    const data = window.latestProfileData;
    const themes = (data && data.catalogs && data.catalogs.web_themes) || [];
    const chosen = themes.find(t => t.id === themeId) || themes.find(t => t.id === 'ayaka');
    if (!chosen) return;

    const root = document.documentElement;
    root.style.setProperty('--primary-color', chosen.primary);
    root.style.setProperty('--secondary-color', chosen.secondary);
    if (!document.body.classList.contains('dark-mode')) {
        root.style.setProperty('--accent-text', chosen.accent_text);
        root.style.setProperty('--bg-dark', chosen.bg_light);
    }
};

window.renderProfileTab = function(data) {
    if (!data) return;
    const isAuth = Boolean(data.authenticated);
    const banner = document.getElementById('profile-auth-banner');
    if (banner) banner.style.display = isAuth ? 'none' : 'flex';

    const catalogs = data.catalogs || {};
    const inv = data.inventory || {};
    const activeChar = data.character || 'ayaka';
    const activeRankTheme = data.rank_theme || 'ayaka';
    const activePetId = data.equipped_pet || '';

    const petsList = catalogs.pets || [];
    const themesList = catalogs.rank_themes || [];
    const buffsList = catalogs.buffs || [];

    const activePetObj = petsList.find(p => p.id === activePetId) || null;
    const activeThemeObj = themesList.find(t => t.id === activeRankTheme) || themesList[0] || {
        id: 'ayaka',
        name: 'Đêm Tuyết Inazuma',
        preview_gradient: 'linear-gradient(135deg, #12163a, #343c80, #8cc4e8)',
    };

    const levelEl = document.getElementById('prof-level');
    const expEl = document.getElementById('prof-exp');
    const streakEl = document.getElementById('prof-streak');
    const dailyBtn = document.getElementById('btn-profile-daily');
    const petEl = document.getElementById('prof-pet');
    const petBonusEl = document.getElementById('prof-pet-bonus');
    const primoEl = document.getElementById('prof-primos');
    const ownedEl = document.getElementById('prof-gacha-owned');
    const shopBalEl = document.getElementById('shop-balance-badge');
    const nameInput = document.getElementById('profile-display-name');

    if (levelEl) levelEl.textContent = Number(data.level || 1) >= (data.max_level || 10) ? '👑 Lv. 10 MAX' : `Lv. ${data.level || 1}`;
    if (expEl) expEl.textContent = `${Number(data.exp || 0).toLocaleString()} EXP`;
    if (streakEl) streakEl.textContent = `${Number(data.streak || 0)} ngày`;
    if (dailyBtn) {
        const totalDaily = 160 + (activePetObj ? Number(activePetObj.daily_bonus || 0) : 0);
        dailyBtn.innerHTML = `<i class="fa-solid fa-calendar-check"></i> Điểm danh (+${totalDaily} 💎)`;
    }

    if (petEl && petBonusEl) {
        if (activePetObj) {
            petEl.textContent = `${activePetObj.icon} ${activePetObj.name}`;
            const bonusParts = [`+${activePetObj.daily_bonus} 💎/ngày`];
            if (activePetObj.trivia_bonus > 0) bonusParts.push(`+${activePetObj.trivia_bonus} 💎/trivia`);
            petBonusEl.textContent = bonusParts.join(' • ');
        } else {
            const ownedPetsCount = petsList.filter(p => (inv[p.id] || 0) > 0).length;
            petEl.textContent = ownedPetsCount > 0 ? 'Đang cất trong túi' : 'Chưa nhận nuôi';
            petBonusEl.textContent = ownedPetsCount > 0 ? 'Bấm trang bị để kích hoạt thưởng' : 'Nhận nuôi ở Cửa Hàng để tăng thưởng';
        }
    }

    const primoVal = Number(data.primogems || 0).toLocaleString();
    if (primoEl) primoEl.textContent = primoVal;
    if (shopBalEl) shopBalEl.textContent = primoVal;
    if (ownedEl) ownedEl.textContent = `Gacha: ${Number(data.owned_count || 0)} nhân vật`;
    if (nameInput && isAuth && document.activeElement !== nameInput) {
        nameInput.value = data.custom_display_name || '';
    }

    const loadoutGrid = document.getElementById('active-loadout-grid');
    if (loadoutGrid) {
        const shieldQty = inv.buff_shield || 0;
        const cloverQty = inv.buff_clover || 0;
        const petHtml = activePetObj
            ? `
                <div class="loadout-pet-badge">${escapeHtml(activePetObj.icon)} <span>${escapeHtml(activePetObj.name)}</span></div>
                <p class="loadout-desc">Đang đồng hành trên Sidebar Web, thẻ <code>!rank</code> &amp; cộng <strong>+${activePetObj.daily_bonus} 💎</strong> mỗi lần <code>!daily</code>${activePetObj.trivia_bonus > 0 ? `, <strong>+${activePetObj.trivia_bonus} 💎</strong> khi thắng <code>!trivia</code>` : ''}.</p>
                <div class="loadout-actions">
                    <button class="btn-secondary loadout-btn" type="button" onclick="equipShopItemWeb('none')">📦 Cất vào túi</button>
                    <button class="btn-mini-accent" type="button" onclick="jumpToShopCategory('pets')">Đổi thú cưng</button>
                </div>`
            : `
                <div class="loadout-empty-pill">Chưa chọn thú cưng đồng hành</div>
                <p class="loadout-desc">Nhận nuôi thú cưng sẽ hiển thị ngay trên Sidebar, thẻ <code>!rank</code> và tăng Nguyên Thạch khi <code>!daily</code> / <code>!trivia</code>.</p>
                <div class="loadout-actions">
                    <button class="btn-mini-accent" type="button" onclick="jumpToShopCategory('pets')"><i class="fa-solid fa-paw"></i> Xem Thú Cưng</button>
                </div>`;

        loadoutGrid.innerHTML = `
            <div class="loadout-card">
                <div class="loadout-head"><span>🎨 Nền Thẻ !rank</span><span class="status-chip active">Đang bật</span></div>
                <div class="shop-theme-preview" style="background: ${escapeHtml(activeThemeObj.preview_gradient || '')};"></div>
                <strong class="loadout-title">${escapeHtml(activeThemeObj.name || '')}</strong>
                <p class="loadout-desc">Hiển thị làm nền ảnh khi cậu gõ <code>!rank</code> trên Discord.</p>
                <div class="loadout-actions">
                    <button class="btn-mini-accent" type="button" onclick="jumpToShopCategory('themes')"><i class="fa-solid fa-palette"></i> Đổi nền thẻ</button>
                </div>
            </div>
            <div class="loadout-card">
                <div class="loadout-head"><span>🐾 Thú Cưng Đồng Hành</span><span class="status-chip ${activePetObj ? 'active' : ''}">${activePetObj ? 'Đang đi cùng' : 'Trống'}</span></div>
                ${petHtml}
            </div>
            <div class="loadout-card">
                <div class="loadout-head"><span>✨ Buff Minigame</span><span class="status-chip">Tự kích hoạt</span></div>
                <div class="loadout-buffs-list">
                    <div class="loadout-buff-row"><span>🛡️ Bùa Hộ Mệnh</span><strong>x${shieldQty}</strong></div>
                    <div class="loadout-buff-row"><span>🍀 Cỏ 4 Lá May Mắn</span><strong>x${cloverQty}</strong></div>
                </div>
                <p class="loadout-desc">Tự tiêu hao 1 lượt khi cược <code>!coinflip</code>, <code>!rps</code> hoặc <code>!wheel</code>.</p>
                <div class="loadout-actions">
                    <button class="btn-mini-accent" type="button" onclick="jumpToShopCategory('buffs')"><i class="fa-solid fa-plus"></i> Mua thêm Buff</button>
                </div>
            </div>
        `;
    }

    const webGrid = document.getElementById('web-theme-grid');
    if (webGrid) {
        webGrid.innerHTML = (catalogs.web_themes || []).map(t => `
            <button type="button" class="web-theme-btn ${t.id === activeChar ? 'active' : ''}" onclick="selectWebTheme('${escapeHtml(t.id)}')">
                <span class="theme-swatch" style="background: linear-gradient(135deg, ${escapeHtml(t.primary)}, ${escapeHtml(t.secondary)});"></span>
                <span class="theme-meta">
                    <strong>${escapeHtml(t.name)}${t.id === activeChar ? ' ✓' : ''}</strong>
                    <span>${escapeHtml(t.title)}</span>
                </span>
            </button>
        `).join('');
    }

    // Độ Thiện Cảm & Quà Tặng Ayaka
    const tier = data.affection_tier || { level: 1, title: 'Người Quen Mới', icon: '🌱', points: 0, progress_pct: 0, next_threshold: 50 };
    const affLabel = document.getElementById('affection-tier-label');
    const affSub = document.getElementById('affection-points-sub');
    const affPct = document.getElementById('affection-pct-pill');
    const affFill = document.getElementById('affection-progress-fill');
    const giftsGrid = document.getElementById('affection-gifts-grid');
    if (affLabel) affLabel.textContent = `${tier.icon} ${tier.title} (Cấp ${tier.level})`;
    if (affSub) {
        const nextTxt = tier.next_threshold != null
            ? `cần thêm ${Math.max(0, tier.next_threshold - tier.points)} điểm để lên cấp tiếp theo`
            : 'đã đạt mốc thân thiết cao nhất!';
        affSub.textContent = `${tier.points} điểm ❤️ • ${nextTxt} • !daily tự cộng +5 ❤️`;
    }
    if (affPct) affPct.textContent = `${tier.progress_pct}%`;
    if (affFill) affFill.style.width = `${tier.progress_pct}%`;
    if (giftsGrid) {
        giftsGrid.innerHTML = (catalogs.gifts || []).map(g => `
            <div class="shop-item-card">
                <div class="shop-item-head">
                    <strong>${escapeHtml(g.icon)} ${escapeHtml(g.name)}</strong>
                    <span class="shop-price-tag">+${g.affection} ❤️</span>
                </div>
                <p class="shop-item-desc">${escapeHtml(g.desc)}</p>
                <button class="btn-primary shop-item-btn" type="button" onclick="sendAyakaGiftWeb('${escapeHtml(g.id)}')">🎁 Tặng (${g.price} 💎)</button>
            </div>
        `).join('');
    }

    // Trí Nhớ Dài Hạn
    const memList = document.getElementById('memories-list');
    if (memList) {
        const mems = data.memories || [];
        if (!isAuth) {
            memList.innerHTML = '<p class="music-empty-mini">Đăng nhập Discord để quản lý trí nhớ dài hạn của Ayaka về cậu.</p>';
        } else if (mems.length === 0) {
            memList.innerHTML = '<p class="music-empty-mini">Chưa có ghi nhớ nào. Cậu có thể thêm ở ô trên hoặc nói "Ayaka nhớ giúp tớ..."!</p>';
        } else {
            memList.innerHTML = mems.map(m => `
                <div class="memory-row">
                    <span><strong>#${m.id}</strong> — ${escapeHtml(m.fact)}</span>
                    <button type="button" class="btn-mini-danger" onclick="deleteWebMemory(${Number(m.id)})" title="Xóa">🗑️</button>
                </div>
            `).join('');
        }
    }

    const themesGrid = document.getElementById('shop-themes-grid');
    if (themesGrid) {
        themesGrid.innerHTML = themesList.map(item => {
            const owned = item.id === 'ayaka' || (inv[item.id] || 0) > 0;
            const equipped = item.id === activeRankTheme;
            const statusClass = equipped ? 'is-equipped' : (owned ? 'is-owned' : '');
            const tagText = equipped ? '✅ Đang dùng' : (owned ? '🎒 Đã sở hữu' : (item.price === 0 ? 'Miễn phí' : `${item.price} 💎`));
            const btnHtml = equipped
                ? `<button class="btn-secondary shop-item-btn" disabled>✅ Đang trang bị</button>`
                : owned
                    ? `<button class="btn-primary shop-item-btn" onclick="equipShopItemWeb('${escapeHtml(item.id)}')">🎨 Trang bị</button>`
                    : `<button class="btn-primary shop-item-btn" onclick="buyShopItemWeb('${escapeHtml(item.id)}')">💎 Mua (${item.price} 💎)</button>`;
            return `
                <div class="shop-item-card ${statusClass}">
                    <div class="shop-theme-preview" style="background: ${escapeHtml(item.preview_gradient)};"></div>
                    <div class="shop-item-head">
                        <strong>${escapeHtml(item.name)}</strong>
                        <span class="shop-price-tag">${tagText}</span>
                    </div>
                    <p class="shop-item-desc">${escapeHtml(item.desc)}</p>
                    ${btnHtml}
                </div>
            `;
        }).join('');
    }

    const petsGrid = document.getElementById('shop-pets-grid');
    if (petsGrid) {
        petsGrid.innerHTML = petsList.map(item => {
            const owned = (inv[item.id] || 0) > 0;
            const equipped = item.id === activePetId;
            const statusClass = equipped ? 'is-equipped' : (owned ? 'is-owned' : '');
            const tagText = equipped ? '✅ Đang đồng hành' : (owned ? '🎒 Đã nhận nuôi' : `${item.price} 💎`);
            const triviaChip = item.trivia_bonus > 0 ? `<span class="pet-perk-chip">+${item.trivia_bonus} 💎/trivia</span>` : '';
            const btnHtml = equipped
                ? `<button class="btn-secondary shop-item-btn" onclick="equipShopItemWeb('none')">📦 Cất thú cưng</button>`
                : owned
                    ? `<button class="btn-primary shop-item-btn" onclick="equipShopItemWeb('${escapeHtml(item.id)}')">🐾 Chọn đồng hành</button>`
                    : `<button class="btn-primary shop-item-btn" onclick="buyShopItemWeb('${escapeHtml(item.id)}')">💎 Nhận nuôi (${item.price} 💎)</button>`;
            return `
                <div class="shop-item-card ${statusClass}">
                    <div class="shop-item-head">
                        <strong>${escapeHtml(item.icon)} ${escapeHtml(item.name)}</strong>
                        <span class="shop-price-tag">${tagText}</span>
                    </div>
                    <div class="pet-perks-row">
                        <span class="pet-perk-chip">+${item.daily_bonus} 💎/ngày</span>
                        ${triviaChip}
                        <span class="pet-perk-chip">Huy hiệu !rank</span>
                    </div>
                    <p class="shop-item-desc">${escapeHtml(item.desc)}</p>
                    ${btnHtml}
                </div>
            `;
        }).join('');
    }

    const buffsGrid = document.getElementById('shop-buffs-grid');
    if (buffsGrid) {
        buffsGrid.innerHTML = buffsList.map(item => {
            const qty = inv[item.id] || 0;
            return `
                <div class="shop-item-card ${qty > 0 ? 'is-owned' : ''}">
                    <div class="shop-item-head">
                        <strong>${escapeHtml(item.icon)} ${escapeHtml(item.name)}</strong>
                        <span class="shop-price-tag">Đang có: x${qty}</span>
                    </div>
                    <p class="shop-item-desc">${escapeHtml(item.desc)}</p>
                    <button class="btn-primary shop-item-btn" onclick="buyShopItemWeb('${escapeHtml(item.id)}')">💎 Mua thêm (${item.price} 💎)</button>
                </div>
            `;
        }).join('');
    }
};

window.saveWebProfile = async function() {
    const input = document.getElementById('profile-display-name');
    const customName = input ? input.value : '';
    try {
        const res = await fetch('/api/profile/update', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ custom_display_name: customName }),
        });
        if (res.status === 401) {
            window.showLoginRequiredModal('lưu tên hiển thị');
            return;
        }
        const data = await res.json();
        window.showModal(data.success ? 'Thành Công 🌸' : 'Thông Báo', data.msg || 'Đã cập nhật.');
        if (data.success) window.fetchUserProfile();
    } catch (e) {
        window.showModal('Lỗi', 'Không thể kết nối máy chủ.');
    }
};

window.selectWebTheme = async function(themeId) {
    window.applyCharacterTheme(themeId);
    try {
        const res = await fetch('/api/profile/update', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ selected_character: themeId }),
        });
        if (res.status === 401) {
            window.showModal('Xem Thử Chủ Đề 🎨', 'Đã đổi màu xem trước! Hãy đăng nhập Discord để lưu chủ đề này cho các lần sau.');
            return;
        }
        const data = await res.json();
        if (!data.success) {
            window.showModal('Thông Báo', data.msg || 'Không thể lưu chủ đề.');
            return;
        }
        window.fetchUserProfile();
    } catch (e) {
        window.showModal('Lỗi', 'Không thể kết nối máy chủ.');
    }
};

window.buyShopItemWeb = async function(itemId) {
    try {
        const res = await fetch('/api/shop/buy', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ item_id: itemId }),
        });
        if (res.status === 401) {
            window.showLoginRequiredModal('mua vật phẩm bằng Nguyên Thạch');
            return;
        }
        const data = await res.json();
        window.showModal(data.success ? 'Mua Thành Công 🌸' : 'Thông Báo', data.msg || 'Hoàn tất giao dịch.');
        if (data.success) window.fetchUserProfile();
    } catch (e) {
        window.showModal('Lỗi', 'Không thể kết nối máy chủ.');
    }
};

window.equipShopItemWeb = async function(itemId) {
    try {
        const res = await fetch('/api/shop/equip', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ item_id: itemId }),
        });
        if (res.status === 401) {
            window.showLoginRequiredModal('trang bị vật phẩm');
            return;
        }
        const data = await res.json();
        window.showModal(data.success ? 'Đã Trang Bị ✨' : 'Thông Báo', data.msg || 'Hoàn tất.');
        if (data.success) window.fetchUserProfile();
    } catch (e) {
        window.showModal('Lỗi', 'Không thể kết nối máy chủ.');
    }
};

window.sendAyakaGiftWeb = async function(giftId) {
    try {
        const res = await fetch('/api/affection/gift', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ gift_id: giftId }),
        });
        if (res.status === 401) {
            window.showLoginRequiredModal('tặng quà cho Ayaka');
            return;
        }
        const data = await res.json();
        window.showModal(data.success ? 'Cảm Ơn Cậu 🌸' : 'Thông Báo', data.msg || 'Hoàn tất.');
        if (data.success) window.fetchUserProfile();
    } catch (e) {
        window.showModal('Lỗi', 'Không thể kết nối máy chủ.');
    }
};

window.addWebMemory = async function() {
    const inp = document.getElementById('memory-input');
    const fact = inp ? inp.value.trim() : '';
    if (!fact) {
        window.showModal('Thông Báo', 'Hãy nhập điều cậu muốn Ayaka ghi nhớ nhé!');
        return;
    }
    try {
        const res = await fetch('/api/memories', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ fact }),
        });
        if (res.status === 401) {
            window.showLoginRequiredModal('lưu trí nhớ dài hạn');
            return;
        }
        const data = await res.json();
        if (data.success) {
            if (inp) inp.value = '';
            window.fetchUserProfile();
        } else {
            window.showModal('Thông Báo', data.msg || 'Không thể lưu trí nhớ.');
        }
    } catch (e) {
        window.showModal('Lỗi', 'Không thể kết nối máy chủ.');
    }
};

window.deleteWebMemory = async function(id) {
    try {
        const res = await fetch(`/api/memories?id=${encodeURIComponent(id)}`, { method: 'DELETE' });
        if (res.status === 401) {
            window.showLoginRequiredModal('xóa trí nhớ');
            return;
        }
        const data = await res.json();
        if (data.success) window.fetchUserProfile();
    } catch (e) {
        window.showModal('Lỗi', 'Không thể kết nối máy chủ.');
    }
};

window.claimDailyFromProfile = async function() {
    try {
        const res = await fetch('/api/daily', { method: 'POST' });
        const data = await res.json();
        if (data.success) {
            const petTxt = data.pet_bonus > 0 ? `\n(+${data.pet_bonus} 💎 thưởng từ ${data.pet_name})` : '';
            window.showModal(
                'Điểm Danh Thành Công 🌸',
                `Cậu nhận được ${data.primos_gained} 💎 Nguyên Thạch.${petTxt}\nChuỗi hiện tại: ${data.streak} ngày 🔥`
            );
            window.fetchUserProfile();
        } else {
            window.showModal('Thông Báo', data.msg);
        }
    } catch (e) {
        window.showModal('Lỗi', 'Không thể kết nối máy chủ.');
    }
};

window.fetchUserProfile = async function() {
    try {
        const response = await fetch('/api/me');
        const data = await response.json();
        window.latestProfileData = data;

        const petBadge = document.getElementById('user-pet-badge');
        const isOwner = Boolean(data.authenticated && data.is_owner);
        window.isDashboardOwner = isOwner;
        const sysTabBtn = document.getElementById('btn-tab-system');
        const pingCard = document.getElementById('card-metric-ping');
        if (sysTabBtn) sysTabBtn.style.display = isOwner ? '' : 'none';
        if (pingCard) pingCard.style.display = isOwner ? '' : 'none';
        if (!isOwner && document.getElementById('tab-system')?.classList.contains('active')) {
            window.switchTab('dashboard');
        }

        if (data.authenticated) {
            const nameEl = document.getElementById('user-name');
            const avatarEl = document.getElementById('user-avatar');
            const subtitleEl = document.getElementById('user-subtitle');
            const primoBadge = document.getElementById('user-primo-badge');
            const primoCount = document.getElementById('sidebar-primo-count');
            const loginBadge = document.getElementById('login-badge');
            const logoutBtn = document.getElementById('btn-logout');
            const scheduleHint = document.getElementById('schedule-auth-hint');

            if (nameEl) nameEl.textContent = data.custom_display_name || data.global_name || data.username;
            if (avatarEl) avatarEl.src = data.avatar;
            const lvlBadgeText = Number(data.level) >= (data.max_level || 10) ? '👑 Lv. 10 MAX' : `Lv. ${data.level}`;
            const activeTitle = data.custom_title || (data.achievement && data.achievement.name) || '';
            const titleTxt = activeTitle ? ` • ${escapeHtml(activeTitle)}` : '';
            if (subtitleEl) subtitleEl.innerHTML = `<span class="level-badge">${lvlBadgeText}</span> - ${Number(data.exp).toLocaleString()} EXP${titleTxt}`;
            if (primoCount) primoCount.textContent = Number(data.primogems || 0).toLocaleString();
            if (primoBadge) primoBadge.style.display = 'inline-block';
            if (petBadge) {
                const petsList = (data.catalogs && data.catalogs.pets) || [];
                const petObj = petsList.find(p => p.id === (data.equipped_pet || ''));
                if (petObj) {
                    petBadge.textContent = `${petObj.icon} ${petObj.name} (+${petObj.daily_bonus} 💎/ngày)`;
                    petBadge.style.display = 'inline-block';
                } else {
                    petBadge.style.display = 'none';
                }
            }
            if (loginBadge) loginBadge.style.display = 'none';
            if (logoutBtn) logoutBtn.style.display = 'inline-flex';
            if (scheduleHint) scheduleHint.style.display = 'none';

            window.applyCharacterTheme(data.character || 'ayaka');
            if (!window._schedAuthedLoaded) {
                window._schedAuthedLoaded = true;
                window.loadChannels();
                window.loadSystemAlarms();
                window.loadSchedules();
            }
        } else if (petBadge) {
            petBadge.style.display = 'none';
        }
        window.renderProfileTab(data);
    } catch (e) {
        console.error('Lỗi lấy thông tin user:', e);
    }
};
