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
    { cmd: '@Kamisato Ayaka <từ khóa>', aliases: 'Reply / DM', cat: 'server', catLabel: 'Dịch Vụ Server', desc: 'Trợ lý tra nhanh lệnh theo từ khóa (nhạc, gacha, shop, game, nhắc hẹn...).' },

    { cmd: '!join', aliases: '!j', cat: 'music', catLabel: 'Âm Nhạc', desc: 'Mời Ayaka tham gia kênh thoại bạn đang đứng.' },
    { cmd: '!play <tên bài/link>', aliases: '!p', cat: 'music', catLabel: 'Âm Nhạc', desc: 'Tìm kiếm và phát nhạc từ YouTube / link YouTube Music / SoundCloud kèm bảng điều khiển.' },
    { cmd: '!ytm <tên bài/link>', aliases: '!ytmusic, !ym', cat: 'music', catLabel: 'Âm Nhạc', desc: 'Tìm và phát bản audio chính thức trên YouTube Music (Opus Passthrough / 192 kbps).' },
    { cmd: '!pause / !resume', aliases: 'Nút ⏯️', cat: 'music', catLabel: 'Âm Nhạc', desc: 'Tạm dừng hoặc tiếp tục phát bản nhạc hiện tại.' },
    { cmd: '!skip', aliases: '!s', cat: 'music', catLabel: 'Âm Nhạc', desc: 'Bỏ qua bài đang phát để chuyển sang bài kế tiếp trong hàng đợi.' },
    { cmd: '!stop', aliases: '!leave, !disconnect', cat: 'music', catLabel: 'Âm Nhạc', desc: 'Dừng phát nhạc, xóa hàng đợi và rời khỏi kênh thoại.' },
    { cmd: '!lyrics', aliases: '!loibaihat', cat: 'music', catLabel: 'Âm Nhạc', desc: 'Tra cứu lời bài hát đang phát qua LRCLIB.' },

    { cmd: '!gacha [1|10]', aliases: '!quay, !roll', cat: 'gacha', catLabel: 'Gacha & Quà', desc: 'Cầu nguyện nhân vật đa vũ trụ (Genshin, HSR, ZZZ) với tỉ lệ L/SSR/SR/R.' },
    { cmd: '!daily', aliases: '!diemdanh', cat: 'gacha', catLabel: 'Gacha & Quà', desc: 'Điểm danh hằng ngày nhận Hảo Cảm và 160 Nguyên Thạch (+thưởng thú cưng, reset 03:00).' },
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
            if (pingEl) pingEl.textContent = data.latency + ' ms';
            if (uptimeEl) uptimeEl.textContent = uptimeStr;
            if (botNameEl) botNameEl.textContent = data.bot_name;

            const sysModel = document.getElementById('sys-model');
            const sysDb = document.getElementById('sys-db');
            const sysUptime = document.getElementById('sys-uptime');
            const sysCogs = document.getElementById('sys-cogs');
            const sysRes = document.getElementById('sys-resources');
            const sysVoice = document.getElementById('sys-voice');

            if (sysModel) sysModel.textContent = data.model_name || 'Gemini Flash';
            if (sysDb) sysDb.textContent = data.db_connected ? 'PostgreSQL Đã Kết Nối ✅' : 'Chế độ RAM (Chưa kết nối DB) ⚠️';
            if (sysUptime) sysUptime.textContent = uptimeStr;
            if (sysCogs) sysCogs.textContent = `${data.cogs_count ?? '--'} module`;
            if (sysRes) sysRes.textContent = `CPU ${data.cpu_percent ?? '--'}% • RAM ${data.ram_used_mb ?? '--'} MB (${data.ram_percent ?? '--'}%)`;
            if (sysVoice) sysVoice.textContent = data.opus_loaded ? 'Opus Sẵn Sàng 🎵' : 'Opus Chưa Nạp ⚠️';
        } catch (error) {
            console.error('Lỗi khi lấy trạng thái:', error);
        }
    }

    let currentMusicHTML = '';

    async function fetchMusic() {
        try {
            const response = await fetch('/api/music');
            const data = await response.json();

            const musicContainer = document.getElementById('music-container');
            if (!musicContainer) return;

            let newHTML = '';
            if (data.playing && data.tracks.length > 0) {
                data.tracks.forEach(track => {
                    const dur = formatDurationSec(track.duration);
                    const sourceLabels = {
                        ytmusic: 'YouTube Music',
                        youtube: 'YouTube',
                        soundcloud: 'SoundCloud',
                    };
                    const sourceName = sourceLabels[track.source] || track.source || '';
                    const sourceBadge = sourceName ? `<span class="track-badge">${escapeHtml(sourceName)}</span>` : '';
                    const audioModeBadge = track.audio_mode ? `<span class="track-badge">${escapeHtml(track.audio_mode)}</span>` : '';
                    const queueInfo = track.queue_count > 0 ? `<span><i class="fa-solid fa-list"></i> +${track.queue_count} bài chờ</span>` : '';
                    const durInfo = dur ? `<span><i class="fa-solid fa-clock"></i> ${dur}</span>` : '';
                    const thumbHTML = track.thumbnail
                        ? `<img src="${escapeHtml(track.thumbnail)}" alt="Cover" class="track-thumb" onerror="this.style.display='none'">`
                        : `<div class="track-icon"><i class="fa-solid fa-music"></i></div>`;

                    newHTML += `
                        <div class="track-item">
                            ${thumbHTML}
                            <div class="track-info">
                                <h4>${escapeHtml(track.title)}</h4>
                                <div class="track-meta">
                                    <span><i class="fa-solid fa-server"></i> ${escapeHtml(track.server)}</span>
                                    ${durInfo}
                                    ${queueInfo}
                                    ${sourceBadge}
                                    ${audioModeBadge}
                                </div>
                            </div>
                            <div style="margin-left: auto;">
                                <i class="fa-solid fa-compact-disc fa-spin" style="color: var(--primary-color); font-size: 1.3rem;"></i>
                            </div>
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
        fetch('/api/channels').then(res => res.json()).then(data => {
            channelsData = data;
            const seenGuilds = new Map();
            data.forEach(c => {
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
        const data = await res.json();

        if (data.length === 0) {
            list.innerHTML = '<div class="empty-state"><p>Chưa có lịch trình nào.</p></div>';
            return;
        }

        let html = '';
        data.forEach(item => {
            const promptPreview = item.prompt.length > 45 ? item.prompt.substring(0, 45) + '...' : item.prompt;
            const weatherTag = item.weather_location ? `Có báo thời tiết (${escapeHtml(item.weather_location)})` : 'Chỉ nhắc nhở';
            html += `
                <div class="schedule-item">
                    <div class="info">
                        <h4>${escapeHtml(item.time_str)} - ${weatherTag}</h4>
                        <p><strong>Nội dung:</strong> ${escapeHtml(promptPreview)}</p>
                    </div>
                    <button class="btn-delete" onclick="deleteSchedule(${Number(item.id)})" title="Xóa lịch"><i class="fa-solid fa-trash"></i></button>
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
window.switchTab = function(tabId) {
    document.querySelectorAll('.nav-btn').forEach(btn => btn.classList.remove('active'));
    document.querySelectorAll('.tab-pane').forEach(tab => tab.classList.remove('active'));

    const btn = document.getElementById('btn-tab-' + tabId);
    const pane = document.getElementById('tab-' + tabId);
    if (btn) btn.classList.add('active');
    if (pane) pane.classList.add('active');

    if (tabId === 'companion') {
        window.initPixelArt();
        if (!window.gameEngine && typeof GameEngine === 'function') {
            window.gameEngine = new GameEngine();
        } else if (window.gameEngine && typeof window.gameEngine.startLoop === 'function') {
            window.gameEngine.startLoop();
        }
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
                        <span class="level-badge">Lv. ${user.level}</span>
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

    const levelEl = document.getElementById('prof-level');
    const expEl = document.getElementById('prof-exp');
    const streakEl = document.getElementById('prof-streak');
    const affEl = document.getElementById('prof-affection');
    const primoEl = document.getElementById('prof-primos');
    const ownedEl = document.getElementById('prof-gacha-owned');
    const nameInput = document.getElementById('profile-display-name');

    if (levelEl) levelEl.textContent = `Lv. ${data.level || 1}`;
    if (expEl) expEl.textContent = `${Number(data.exp || 0).toLocaleString()} EXP`;
    if (streakEl) streakEl.textContent = `${Number(data.streak || 0)} ngày`;
    if (affEl) affEl.textContent = Number(data.affection || 0).toLocaleString();
    if (primoEl) primoEl.textContent = Number(data.primogems || 0).toLocaleString();
    if (ownedEl) ownedEl.textContent = `Gacha: ${Number(data.owned_count || 0)} nhân vật`;
    if (nameInput && isAuth && document.activeElement !== nameInput) {
        nameInput.value = data.custom_display_name || '';
    }

    const catalogs = data.catalogs || {};
    const inv = data.inventory || {};
    const activeChar = data.character || 'ayaka';
    const activeRankTheme = data.rank_theme || 'ayaka';
    const activePet = data.equipped_pet || '';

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

    const themesGrid = document.getElementById('shop-themes-grid');
    if (themesGrid) {
        themesGrid.innerHTML = (catalogs.rank_themes || []).map(item => {
            const owned = item.id === 'ayaka' || (inv[item.id] || 0) > 0;
            const equipped = item.id === activeRankTheme;
            const btnHtml = equipped
                ? `<button class="btn-secondary shop-item-btn" disabled>✅ Đang trang bị</button>`
                : owned
                    ? `<button class="btn-primary shop-item-btn" onclick="equipShopItemWeb('${escapeHtml(item.id)}')">🎨 Trang bị</button>`
                    : `<button class="btn-primary shop-item-btn" onclick="buyShopItemWeb('${escapeHtml(item.id)}')">💎 Mua (${item.price} 💎)</button>`;
            return `
                <div class="shop-item-card">
                    <div class="shop-theme-preview" style="background: ${escapeHtml(item.preview_gradient)};"></div>
                    <div class="shop-item-head">
                        <strong>${escapeHtml(item.name)}</strong>
                        <span class="shop-price-tag">${item.price === 0 ? 'Miễn phí' : `${item.price} 💎`}</span>
                    </div>
                    <p class="shop-item-desc">${escapeHtml(item.desc)}</p>
                    ${btnHtml}
                </div>
            `;
        }).join('');
    }

    const petsGrid = document.getElementById('shop-pets-grid');
    if (petsGrid) {
        petsGrid.innerHTML = (catalogs.pets || []).map(item => {
            const owned = (inv[item.id] || 0) > 0;
            const equipped = item.id === activePet;
            const btnHtml = equipped
                ? `<button class="btn-secondary shop-item-btn" onclick="equipShopItemWeb('none')">📦 Cất thú cưng</button>`
                : owned
                    ? `<button class="btn-primary shop-item-btn" onclick="equipShopItemWeb('${escapeHtml(item.id)}')">🐾 Chọn đồng hành</button>`
                    : `<button class="btn-primary shop-item-btn" onclick="buyShopItemWeb('${escapeHtml(item.id)}')">💎 Nhận nuôi (${item.price} 💎)</button>`;
            return `
                <div class="shop-item-card">
                    <div class="shop-item-head">
                        <strong>${escapeHtml(item.icon)} ${escapeHtml(item.name)}</strong>
                        <span class="shop-price-tag">${item.price} 💎</span>
                    </div>
                    <p class="shop-item-desc">${escapeHtml(item.desc)}</p>
                    ${btnHtml}
                </div>
            `;
        }).join('');
    }

    const buffsGrid = document.getElementById('shop-buffs-grid');
    if (buffsGrid) {
        buffsGrid.innerHTML = (catalogs.buffs || []).map(item => {
            const qty = inv[item.id] || 0;
            return `
                <div class="shop-item-card">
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
        const data = await res.json();
        if (!data.success) {
            window.showModal('Thông Báo', data.msg || 'Cần đăng nhập Discord để lưu chủ đề lâu dài.');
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
        const data = await res.json();
        window.showModal(data.success ? 'Đã Trang Bị ✨' : 'Thông Báo', data.msg || 'Hoàn tất.');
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
                `Cậu nhận được ${data.primos_gained} 💎 Nguyên Thạch và ${data.affection_gained} 💖 Hảo Cảm.${petTxt}\nChuỗi hiện tại: ${data.streak} ngày 🔥`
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

        if (data.authenticated) {
            const nameEl = document.getElementById('user-name');
            const avatarEl = document.getElementById('user-avatar');
            const subtitleEl = document.getElementById('user-subtitle');
            const affEl = document.getElementById('user-affection');
            const streakEl = document.getElementById('user-streak');
            const primoBadge = document.getElementById('user-primo-badge');
            const primoCount = document.getElementById('sidebar-primo-count');
            const loginBadge = document.getElementById('login-badge');
            const logoutBtn = document.getElementById('btn-logout');
            const scheduleHint = document.getElementById('schedule-auth-hint');

            if (nameEl) nameEl.textContent = data.custom_display_name || data.global_name || data.username;
            if (avatarEl) avatarEl.src = data.avatar;
            if (subtitleEl) subtitleEl.innerHTML = `<span class="level-badge">Lv. ${data.level}</span> - ${Number(data.exp).toLocaleString()} EXP`;
            if (affEl) affEl.textContent = data.affection;
            if (streakEl) streakEl.textContent = data.streak;
            if (primoCount) primoCount.textContent = Number(data.primogems || 0).toLocaleString();
            if (primoBadge) primoBadge.style.display = 'inline-block';
            if (loginBadge) loginBadge.style.display = 'none';
            if (logoutBtn) logoutBtn.style.display = 'inline-flex';
            if (scheduleHint) scheduleHint.style.display = 'none';

            window.applyCharacterTheme(data.character || 'ayaka');
        }
        window.renderProfileTab(data);
    } catch (e) {
        console.error('Lỗi lấy thông tin user:', e);
    }
};

window.claimDaily = async function() {
    const avatar = document.getElementById('ayaka-pixel-avatar');
    if (avatar) avatar.click();

    const btn = document.getElementById('btn-daily-claim');
    if (!btn) return;
    btn.disabled = true;
    btn.textContent = 'Đang nhận...';
    try {
        const response = await fetch('/api/daily', { method: 'POST' });
        const data = await response.json();
        if (data.success) {
            window.showModal(
                'Điểm Danh Thành Công 🌸',
                `Ayaka rất vui vì cậu đã quay lại! Cậu vừa nhận được ${data.affection_gained} 💖 Hảo Cảm và ${data.primos_gained} 💎 Nguyên Thạch.\n\nChuỗi hiện tại: ${data.streak} ngày 🔥`
            );
            const affEl = document.getElementById('user-affection');
            const streakEl = document.getElementById('user-streak');
            if (affEl) affEl.textContent = data.affection;
            if (streakEl) streakEl.textContent = data.streak;
            window.fetchUserProfile();
        } else {
            window.showModal('Thông Báo', data.msg);
        }
    } catch (e) {
        window.showModal('Lỗi', 'Không thể kết nối đến máy chủ.');
    }
    btn.disabled = false;
    btn.innerHTML = '<i class="fa-solid fa-gift"></i> Điểm Danh Ngay';
};

// --- Logic Tương tác Pixel Art (Khi tab Đồng Hành mở) ---
let pixelArtInitialized = false;

window.initPixelArt = function() {
    if (pixelArtInitialized) return;

    const avatar = document.getElementById('ayaka-pixel-avatar');
    const bubble = document.getElementById('ayaka-chat-bubble');
    if (!avatar || !bubble) return;

    avatar.addEventListener('click', () => {
        avatar.classList.add('walking');
        avatar.style.animation = 'none';
        setTimeout(() => { avatar.style.animation = ''; }, 10);

        const phrases = [
            'Chào mừng chủ nhân về nhà! 🌸',
            'Cậu mệt rồi phải không? Nghỉ ngơi nhé! 🍵',
            'Mỗi ngày được nhìn thấy cậu là niềm vui của tớ! ❄️',
            'Kiếm thuật phái Kamisato luôn sẵn sàng bảo vệ cậu! 🗡️',
            'Cậu có muốn ăn Sakura Mochi không? 🍡',
        ];
        bubble.textContent = phrases[Math.floor(Math.random() * phrases.length)];
        bubble.style.display = 'block';
        bubble.style.opacity = '1';

        setTimeout(() => {
            bubble.style.opacity = '0';
            setTimeout(() => { bubble.style.display = 'none'; }, 300);
            avatar.classList.remove('walking');
            avatar.style.animation = '';
        }, 3000);
    });

    pixelArtInitialized = true;
};
