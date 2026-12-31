// Gacha Collection UI Logic - Multi-game, Priority Sorting (L -> SSR -> SR -> R), Element Filter & Web Roll

let gachaState = {
    selectedGame: 'genshin',
    selectedRarity: 'all',
    selectedOwnership: 'all',
    selectedElement: 'all',
    searchQuery: '',
    charData: { genshin: [], hsr: [], zzz: [] },
    ownedMap: {},
    userPrimogems: 0,
    pity4: 0,
    pity5: 0,
    totalPulls: 0
};

// Thứ tự ưu tiên độ hiếm: L -> SSR -> SR -> R
const RARITY_WEIGHT = {
    'L': 1,
    'SSR': 2,
    'SR': 3,
    'R': 4
};

function normalizeCharacterId(charId) {
    if (!charId) return charId;
    if (charId.startsWith('gs_aether_')) return 'gs_aether';
    if (charId.startsWith('gs_lumine_')) return 'gs_lumine';
    if (charId.startsWith('hsr_caelus_')) return 'hsr_caelus';
    if (charId.startsWith('hsr_stelle_')) return 'hsr_stelle';
    return charId;
}

function _escGacha(str) {
    if (typeof window.escapeHtml === 'function') return window.escapeHtml(str);
    return String(str || '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

function showUiMessage(title, msg) {
    if (typeof window.showModal === 'function') {
        window.showModal(title, msg);
    }
}

async function loadGachaCollection() {
    try {
        // 1. Tải danh sách nhân vật mẫu nếu chưa có
        if (!gachaState.charData.genshin || gachaState.charData.genshin.length === 0) {
            const charRes = await fetch('/data/characters.json?v=4');
            if (charRes.ok) {
                gachaState.charData = await charRes.json();
            }
        }

        // 2. Tải dữ liệu bộ sưu tập của user đăng nhập
        const response = await fetch('/api/gacha/collection');
        const data = await response.json();

        if (data.success) {
            gachaState.userPrimogems = data.primogems || 0;
            gachaState.pity4 = data.pity_4star || 0;
            gachaState.pity5 = data.pity_5star || 0;
            gachaState.totalPulls = data.total_pulls || 0;

            const gemEl = document.getElementById('gacha-primo-count');
            if (gemEl) gemEl.textContent = Number(gachaState.userPrimogems).toLocaleString();

            const sideGemEl = document.getElementById('sidebar-primo-count');
            if (sideGemEl) sideGemEl.textContent = Number(gachaState.userPrimogems).toLocaleString();

            const p4El = document.getElementById('pity-4star');
            const p5El = document.getElementById('pity-5star');
            const totalEl = document.getElementById('total-pulls');
            if (p4El) p4El.textContent = gachaState.pity4;
            if (p5El) p5El.textContent = gachaState.pity5;
            if (totalEl) totalEl.textContent = Number(gachaState.totalPulls).toLocaleString();

            const authBanner = document.getElementById('gacha-auth-banner');
            if (authBanner) {
                authBanner.style.display = data.authenticated ? 'none' : 'flex';
            }

            const collection = data.collection || [];
            gachaState.ownedMap = {};
            collection.forEach(item => {
                const normId = normalizeCharacterId(item.character_id);
                gachaState.ownedMap[normId] = Math.min(7, (gachaState.ownedMap[normId] || 0) + (item.copies || 0));
            });
        }

        populateElementFilter();
        updateTabCounters();
        renderCurrentGachaView();
    } catch (error) {
        console.error('Lỗi tải bộ sưu tập gacha:', error);
    }
}

function populateElementFilter() {
    const selectEl = document.getElementById('gacha-element-filter');
    if (!selectEl) return;

    const list = gachaState.charData[gachaState.selectedGame] || [];
    const elems = Array.from(
        new Set(list.map(c => c.element || c.path || c.role || '').filter(Boolean))
    ).sort((a, b) => a.localeCompare(b, 'vi'));

    selectEl.innerHTML = '<option value="all">Tất cả hệ</option>';
    elems.forEach(elem => {
        const opt = document.createElement('option');
        opt.value = elem;
        opt.textContent = elem;
        selectEl.appendChild(opt);
    });
    selectEl.value = elems.includes(gachaState.selectedElement) ? gachaState.selectedElement : 'all';
    if (selectEl.value === 'all') {
        gachaState.selectedElement = 'all';
    }
}

function updateTabCounters() {
    ['genshin', 'hsr', 'zzz'].forEach(gameKey => {
        const list = gachaState.charData[gameKey] || [];
        const total = list.length;
        const owned = list.filter(c => (gachaState.ownedMap[c.id] || 0) > 0).length;
        const countEl = document.getElementById(`count-${gameKey}`);
        if (countEl) {
            countEl.textContent = `(${owned}/${total})`;
        }
    });
}

function selectGachaGame(gameKey) {
    gachaState.selectedGame = gameKey;
    gachaState.selectedElement = 'all';

    document.querySelectorAll('.gacha-game-tab').forEach(tab => {
        tab.classList.toggle('active', tab.getAttribute('data-game') === gameKey);
    });

    const titleMap = {
        'genshin': 'Genshin Impact',
        'hsr': 'Honkai: Star Rail',
        'zzz': 'Zenless Zone Zero'
    };
    const titleEl = document.getElementById('gacha-current-game-title');
    if (titleEl) titleEl.textContent = titleMap[gameKey] || 'Bộ Sưu Tập';

    populateElementFilter();
    renderCurrentGachaView();
}

function setRarityFilter(rarity) {
    gachaState.selectedRarity = rarity;
    document.querySelectorAll('#rarity-filters .filter-btn').forEach(btn => {
        btn.classList.toggle('active', btn.getAttribute('data-rarity') === rarity);
    });
    renderCurrentGachaView();
}

function setOwnershipFilter(ownership) {
    gachaState.selectedOwnership = ownership;
    document.querySelectorAll('#ownership-filters .filter-btn').forEach(btn => {
        btn.classList.toggle('active', btn.getAttribute('data-owned') === ownership);
    });
    renderCurrentGachaView();
}

function setElementFilter(elem) {
    gachaState.selectedElement = elem || 'all';
    renderCurrentGachaView();
}

function onGachaSearch(query) {
    gachaState.searchQuery = (query || '').trim().toLowerCase();
    renderCurrentGachaView();
}

function renderCurrentGachaView() {
    const container = document.getElementById('gacha-collection-grid');
    if (!container) return;

    const rawList = gachaState.charData[gachaState.selectedGame] || [];

    // Sắp xếp ưu tiên theo bậc: L -> SSR -> SR -> R
    const gameList = [...rawList].sort((a, b) => {
        const rA = RARITY_WEIGHT[a.rarity] || 99;
        const rB = RARITY_WEIGHT[b.rarity] || 99;
        if (rA !== rB) return rA - rB;
        return a.name.localeCompare(b.name, 'vi');
    });

    const totalInGame = gameList.length;
    const ownedInGame = gameList.filter(c => (gachaState.ownedMap[c.id] || 0) > 0).length;
    const pct = totalInGame > 0 ? Math.round((ownedInGame / totalInGame) * 100) : 0;

    const progressEl = document.getElementById('gacha-progress-text');
    if (progressEl) {
        progressEl.textContent = `Tiến độ sưu tập: ${ownedInGame} / ${totalInGame} (${pct}%)`;
    }

    const filtered = gameList.filter(char => {
        if (gachaState.selectedRarity !== 'all' && char.rarity !== gachaState.selectedRarity) {
            return false;
        }
        const copies = gachaState.ownedMap[char.id] || 0;
        if (gachaState.selectedOwnership === 'owned' && copies <= 0) {
            return false;
        }
        if (gachaState.selectedOwnership === 'unowned' && copies > 0) {
            return false;
        }
        const charTag = char.element || char.path || char.role || '';
        if (gachaState.selectedElement !== 'all' && charTag !== gachaState.selectedElement) {
            return false;
        }
        if (gachaState.searchQuery) {
            const matchName = char.name.toLowerCase().includes(gachaState.searchQuery);
            const matchElem = charTag.toLowerCase().includes(gachaState.searchQuery);
            if (!matchName && !matchElem) return false;
        }
        return true;
    });

    container.innerHTML = '';

    if (filtered.length === 0) {
        container.innerHTML = `
            <div style="grid-column: 1 / -1; text-align: center; padding: 40px; color: var(--text-secondary);">
                <i class="fa-solid fa-ghost" style="font-size: 2.5rem; margin-bottom: 10px; opacity: 0.5;"></i>
                <p>Không tìm thấy nhân vật nào phù hợp với bộ lọc hiện tại.</p>
            </div>
        `;
        return;
    }

    filtered.forEach(char => {
        const copies = gachaState.ownedMap[char.id] || 0;
        const isOwned = copies > 0;
        const rarityKey = (char.rarity || 'R').toLowerCase();

        const card = document.createElement('div');
        card.className = `gacha-card rarity-${rarityKey} ${isOwned ? 'owned' : 'unowned'}`;

        const starsCount = (char.rarity === 'SSR' || char.rarity === 'L') ? 5 : (char.rarity === 'SR' ? 4 : 3);
        const starsStr = '★'.repeat(starsCount);
        const tagText = char.element || char.path || char.role || '';
        const fallbackImg = char.fallback_image || 'https://cdn.discordapp.com/embed/avatars/0.png';

        card.innerHTML = `
            <div class="card-image-wrapper">
                <img src="${_escGacha(char.image)}" alt="${_escGacha(char.name)}" width="150" height="180" loading="lazy" data-fallback="${_escGacha(fallbackImg)}" onerror="if(this.src!==this.dataset.fallback){this.src=this.dataset.fallback;}else{this.src='https://cdn.discordapp.com/embed/avatars/0.png';}">
                ${isOwned
                    ? `<div class="copies-badge">${copies >= 7 ? 'MAX C6' : `C${copies - 1}`}</div>`
                    : `<div class="lock-overlay"><i class="fa-solid fa-lock"></i> Chưa có</div>`
                }
                ${tagText ? `<div class="element-badge">${_escGacha(tagText)}</div>` : ''}
                <div class="rarity-badge rarity-tag-${_escGacha(rarityKey)}">${_escGacha(char.rarity)}</div>
            </div>
            <div class="card-info">
                <h4>${_escGacha(char.name)}</h4>
                <div class="stars">${starsStr}</div>
            </div>
        `;

        card.onclick = () => showCharacterDetails(char, copies);
        container.appendChild(card);
    });
}

function showCharacterDetails(char, copies) {
    const isOwned = copies > 0;
    const constellationText = isOwned ? (copies >= 7 ? 'C6 (Đã mở khóa tối đa)' : `C${copies - 1}`) : 'Chưa sở hữu';
    const rKey = (char.rarity || 'r').toLowerCase();

    const titleHtml = `${_escGacha(char.name)} <span class="rarity-badge rarity-tag-${_escGacha(rKey)}" style="position: static; vertical-align: middle;">${_escGacha(char.rarity)}</span>`;
    const bodyHtml = `
        <div style="display: flex; gap: 15px; align-items: center; margin-bottom: 12px; text-align: left;">
            <img src="${_escGacha(char.image)}" onerror="this.src='https://cdn.discordapp.com/embed/avatars/0.png'" style="width: 72px; height: 72px; border-radius: 10px; object-fit: cover; border: 2px solid var(--primary-color);">
            <div>
                <div><strong>Thuộc tính:</strong> ${_escGacha(char.element || char.path || char.role || 'Tiêu chuẩn')}</div>
                <div><strong>Trạng thái:</strong> <span style="color: ${isOwned ? 'var(--primary-color)' : 'var(--text-secondary)'}; font-weight: 700;">${_escGacha(constellationText)}</span></div>
                <div><strong>Số bản đã quay:</strong> ${Number(copies)} / 7</div>
            </div>
        </div>
        <p style="font-size: 0.9em; text-align: left; line-height: 1.5; margin: 0;">${_escGacha(char.bio || 'Một nhân vật ưu tú thuộc đa vũ trụ HoYoverse.')}</p>
    `;

    if (typeof window.showHtmlModal === 'function') {
        window.showHtmlModal(titleHtml, bodyHtml, 'fa-solid fa-star');
    }
}

// Hàm Cầu Nguyện x1 và x10 trực tiếp từ Web Dashboard
async function rollGachaWeb(count) {
    const btn = document.getElementById(count === 10 ? 'btn-roll-10' : 'btn-roll-1');
    if (btn) btn.disabled = true;

    try {
        const res = await fetch('/api/gacha/roll', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ count: count })
        });
        const data = await res.json();

        if (data.success) {
            showGachaResultModal(data, count);
            loadGachaCollection();
            if (typeof window.fetchUserProfile === 'function') window.fetchUserProfile();
        } else {
            showUiMessage('Không Thể Cầu Nguyện', data.msg || 'Không thể thực hiện cầu nguyện.');
        }
    } catch (e) {
        showUiMessage('Lỗi Kết Nối', 'Lỗi kết nối tới máy chủ khi cầu nguyện.');
    } finally {
        if (btn) btn.disabled = false;
    }
}

function showGachaResultModal(data, count) {
    const cardsHtml = (data.pulled_cards || []).map(c => {
        const rKey = (c.rarity || 'r').toLowerCase();
        const borderColor = rKey === 'l' ? '#ff0055' : (rKey === 'ssr' ? '#f5af19' : (rKey === 'sr' ? '#a855f7' : '#60a5fa'));
        return `
            <div style="display: flex; align-items: center; gap: 10px; padding: 6px 10px; margin-bottom: 6px; border-radius: 8px; background: rgba(0,0,0,0.18); border-left: 4px solid ${borderColor};">
                <img src="${_escGacha(c.image)}" style="width: 38px; height: 38px; border-radius: 6px; object-fit: cover;" onerror="this.src='https://cdn.discordapp.com/embed/avatars/0.png'">
                <div style="flex: 1; text-align: left;">
                    <div style="font-weight: bold; font-size: 0.9em;">${_escGacha(c.name)} <span class="rarity-badge rarity-tag-${_escGacha(rKey)}" style="position: static;">${_escGacha(c.rarity)}</span></div>
                    <div style="font-size: 0.78em; opacity: 0.85;">${_escGacha(c.element || '')} ${c.is_refund ? '• 🔁 Đã quy đổi vé' : `• Bản thứ ${Number(c.copies)}/7`}</div>
                </div>
            </div>
        `;
    }).join('');

    const refundText = data.refund_primos > 0
        ? `<div style="margin-top: 10px; padding: 8px; border-radius: 8px; background: rgba(255, 215, 0, 0.18); color: #d97706; font-weight: bold; font-size: 0.88em;">💎 Quy đổi hoàn trả: +${data.refund_primos.toLocaleString()} Nguyên Thạch!</div>`
        : '';

    const bodyHtml = `
        <div style="max-height: 320px; overflow-y: auto; padding-right: 5px; margin-bottom: 10px;">
            ${cardsHtml}
        </div>
        ${refundText}
        <div style="font-size: 0.84em; color: var(--primary-color); font-weight: 600; margin-top: 8px;">
            Bảo hiểm hiện tại: SR (${data.pity_4star}/10) • SSR (${data.pity_5star}/100)
        </div>
    `;

    if (typeof window.showHtmlModal === 'function') {
        window.showHtmlModal(`🌠 Kết Quả Cầu Nguyện x${count}`, bodyHtml, 'fa-solid fa-wand-magic-sparkles');
    }
}

document.addEventListener('DOMContentLoaded', () => {
    const btnDaily = document.getElementById('btn-claim-daily');
    if (btnDaily) {
        btnDaily.addEventListener('click', async () => {
            btnDaily.disabled = true;
            try {
                const res = await fetch('/api/daily', { method: 'POST' });
                const data = await res.json();
                if (data.success) {
                    const petNote = data.pet_bonus > 0 ? ` (+${data.pet_bonus} 💎 từ ${data.pet_name})` : '';
                    showUiMessage(
                        'Điểm Danh Thành Công 🌸',
                        `Cậu nhận được ${data.primos_gained} 💎 Nguyên Thạch${petNote}! Chuỗi hiện tại: ${data.streak} ngày 🔥.`
                    );
                    loadGachaCollection();
                    if (typeof window.fetchUserProfile === 'function') window.fetchUserProfile();
                } else {
                    showUiMessage('Thông Báo', data.msg);
                }
            } catch (e) {
                showUiMessage('Lỗi Kết Nối', 'Lỗi kết nối tới máy chủ.');
            }
            btnDaily.disabled = false;
        });
    }

    const btnMonthly = document.getElementById('btn-claim-monthly');
    if (btnMonthly) {
        btnMonthly.addEventListener('click', async () => {
            btnMonthly.disabled = true;
            try {
                const res = await fetch('/api/monthly', { method: 'POST' });
                const data = await res.json();
                if (data.success) {
                    showUiMessage('Quà Tháng Thành Công 🎁', `Cậu nhận được ${data.primos_gained} 💎 quà ưu đãi hằng tháng!`);
                    loadGachaCollection();
                    if (typeof window.fetchUserProfile === 'function') window.fetchUserProfile();
                } else {
                    showUiMessage('Thông Báo', data.msg);
                }
            } catch (e) {
                showUiMessage('Lỗi Kết Nối', 'Lỗi kết nối tới máy chủ.');
            }
            btnMonthly.disabled = false;
        });
    }
});
