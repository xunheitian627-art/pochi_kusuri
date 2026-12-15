"use strict";
/**
 * 犬のお世話 × 服薬見守りWebアプリ「ポチと おくすり」（フロントエンド TypeScript 版）
 * --------------------------------------------------------------------------
 * ブラウザだけで完結して動作する画面（HTML/CSS/TypeScript）のロジックです。
 * Web Audio API を使って「ワン！ワン！」の鳴き声と優しいチャイム音をその場で合成します。
 */
const STORAGE_KEY = "pochi_kusuri_demo_state_v1";
const TIME_SLOTS = {
    朝: {
        label: "朝",
        icon: "🌅",
        mealName: "朝ごはん",
        buttonText: "朝のおくすりを飲んだ（ごはんをあげる）",
        doneText: "朝のおくすり完了！（次は昼です）",
    },
    昼: {
        label: "昼",
        icon: "☀️",
        mealName: "昼ごはん",
        buttonText: "昼のおくすりを飲んだ（ごはんをあげる）",
        doneText: "昼のおくすり完了！（次は晩です）",
    },
    晩: {
        label: "晩",
        icon: "🌙",
        mealName: "晩ごはん",
        buttonText: "晩のおくすりを飲んだ（ごはんをあげる）",
        doneText: "晩のおくすり完了！（きょうはおしまいです）",
    },
};
const FAMILY_STAMPS = [
    {
        id: "eraine",
        emoji: "👏",
        title: "えらいね！",
        message: "きょうも しっかり できて えらいね！ポチも うれしそう！",
        bgColor: "#FFF3C4",
        borderColor: "#F59E0B",
    },
    {
        id: "arigatou",
        emoji: "💐",
        title: "ありがとう",
        message: "いつも げんきで いてくれて ありがとう！",
        bgColor: "#FFE4E6",
        borderColor: "#FB7185",
    },
    {
        id: "denwa",
        emoji: "📞",
        title: "週末電話するね",
        message: "こんしゅうの おやすみに おでんわ するね！たのしみにしててね。",
        bgColor: "#E0F2FE",
        borderColor: "#38BDF8",
    },
    {
        id: "pochi_love",
        emoji: "🐾",
        title: "ポチも大喜びだね",
        message: "ポチが おなかいっぱいで ニコニコだね！また あしたも あおうね。",
        bgColor: "#DCFCE7",
        borderColor: "#4ADE80",
    },
];
// ============================================================================
// 状態管理ヘルパー
// ============================================================================
function createInitialState() {
    return {
        activeView: "elderly",
        testTimeSlot: "朝",
        elderlyName: "おばあちゃん",
        records: {
            朝: { taken: false, time: null },
            昼: { taken: false, time: null },
            晩: { taken: false, time: null },
        },
        justTakenSlot: null,
        timeline: [],
        latestStamp: null,
        lastSentStampNotice: null,
    };
}
function loadState() {
    try {
        const raw = window.localStorage.getItem(STORAGE_KEY);
        if (!raw)
            return createInitialState();
        const parsed = JSON.parse(raw);
        const initial = createInitialState();
        return {
            ...initial,
            ...parsed,
            records: {
                ...initial.records,
                ...(parsed.records ?? {}),
            },
            timeline: Array.isArray(parsed.timeline) ? parsed.timeline : [],
        };
    }
    catch {
        return createInitialState();
    }
}
function saveState(state) {
    try {
        window.localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
    }
    catch {
        // ストレージ制限環境ではメモリ状態のみで動作を継続します
    }
}
let appState = loadState();
function getFormattedTimeNow() {
    const now = new Date();
    const hours = now.getHours();
    const minutes = String(now.getMinutes()).padStart(2, "0");
    return `${hours}:${minutes}`;
}
function formatElderlyName(name) {
    const cleaned = name.trim() || "おばあちゃん";
    return cleaned.endsWith("さん") ? cleaned : `${cleaned}さん`;
}
function escapeHtml(text) {
    return text
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}
// ============================================================================
// 効果音（Web Audio API で「ワン！ワン！」と優しいチャイム音を合成）
// ============================================================================
let sharedAudioContext = null;
function getAudioContext() {
    try {
        const AudioCtx = window.AudioContext ||
            window
                .webkitAudioContext;
        if (!AudioCtx)
            return null;
        if (!sharedAudioContext) {
            sharedAudioContext = new AudioCtx();
        }
        if (sharedAudioContext.state === "suspended") {
            void sharedAudioContext.resume();
        }
        return sharedAudioContext;
    }
    catch {
        return null;
    }
}
function scheduleBark(ctx, startTime, duration) {
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "triangle";
    osc.frequency.setValueAtTime(360, startTime);
    osc.frequency.exponentialRampToValueAtTime(640, startTime + duration * 0.4);
    osc.frequency.exponentialRampToValueAtTime(290, startTime + duration);
    gain.gain.setValueAtTime(0.001, startTime);
    gain.gain.linearRampToValueAtTime(0.24, startTime + 0.02);
    gain.gain.exponentialRampToValueAtTime(0.001, startTime + duration);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(startTime);
    osc.stop(startTime + duration + 0.01);
}
function scheduleChimeNote(ctx, freq, startTime, duration) {
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "sine";
    osc.frequency.setValueAtTime(freq, startTime);
    gain.gain.setValueAtTime(0.001, startTime);
    gain.gain.linearRampToValueAtTime(0.2, startTime + 0.015);
    gain.gain.exponentialRampToValueAtTime(0.001, startTime + duration);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(startTime);
    osc.stop(startTime + duration + 0.02);
}
function playPochiHappySound() {
    const ctx = getAudioContext();
    if (!ctx)
        return;
    const t = ctx.currentTime + 0.02;
    // ポチの「ワン！ワン！」
    scheduleBark(ctx, t, 0.13);
    scheduleBark(ctx, t + 0.2, 0.15);
    // 優しい「ソ → 高いド」チャイム
    scheduleChimeNote(ctx, 783.99, t + 0.43, 0.22);
    scheduleChimeNote(ctx, 1046.5, t + 0.62, 0.45);
}
function playFamilyStampSound() {
    const ctx = getAudioContext();
    if (!ctx)
        return;
    const t = ctx.currentTime + 0.02;
    scheduleChimeNote(ctx, 523.25, t, 0.2);
    scheduleChimeNote(ctx, 659.25, t + 0.16, 0.35);
}
// ============================================================================
// 愛犬ポチ（柴犬）の SVG イラスト生成
// ============================================================================
function createPochiSvg(isHappy) {
    const eyesSvg = isHappy
        ? `<path d="M116 108 Q126 96 136 108" fill="none" stroke="#2C1E16" stroke-width="5" stroke-linecap="round"/>
       <path d="M184 108 Q194 96 204 108" fill="none" stroke="#2C1E16" stroke-width="5" stroke-linecap="round"/>`
        : `<circle cx="126" cy="110" r="11" fill="#2C1E16"/>
       <circle cx="194" cy="110" r="11" fill="#2C1E16"/>
       <circle cx="122" cy="106" r="4" fill="#FFFFFF"/>
       <circle cx="190" cy="106" r="4" fill="#FFFFFF"/>
       <circle cx="129" cy="114" r="2" fill="#FFFFFF"/>
       <circle cx="197" cy="114" r="2" fill="#FFFFFF"/>`;
    const browsSvg = isHappy
        ? `<ellipse cx="126" cy="90" rx="9" ry="5" fill="#FFF7EB" transform="rotate(-10 126 90)"/>
       <ellipse cx="194" cy="90" rx="9" ry="5" fill="#FFF7EB" transform="rotate(10 194 90)"/>`
        : `<ellipse cx="123" cy="91" rx="9" ry="5" fill="#FFF7EB" transform="rotate(-20 123 91)"/>
       <ellipse cx="197" cy="91" rx="9" ry="5" fill="#FFF7EB" transform="rotate(20 197 91)"/>`;
    const cheeksSvg = isHappy
        ? `<ellipse cx="106" cy="126" rx="12" ry="7" fill="#FF9AA2" opacity="0.7"/>
       <ellipse cx="214" cy="126" rx="12" ry="7" fill="#FF9AA2" opacity="0.7"/>`
        : `<ellipse cx="106" cy="126" rx="10" ry="6" fill="#FF9AA2" opacity="0.45"/>
       <ellipse cx="214" cy="126" rx="10" ry="6" fill="#FF9AA2" opacity="0.45"/>`;
    const mouthSvg = isHappy
        ? `<path d="M148 134 Q160 144 172 134" fill="none" stroke="#2C1E16" stroke-width="4" stroke-linecap="round"/>
       <path d="M151 137 Q160 158 169 137 Z" fill="#FF7B89" stroke="#2C1E16" stroke-width="2.5"/>`
        : `<path d="M150 137 Q160 131 170 137" fill="none" stroke="#2C1E16" stroke-width="3.5" stroke-linecap="round"/>
       <path d="M154 143 Q160 140 166 143" fill="none" stroke="#8C4A15" stroke-width="2.5" stroke-linecap="round"/>`;
    const tailSvg = isHappy
        ? `<g class="pochi-tail-wag">
         <path d="M214 198 Q254 185 256 150 Q258 128 238 132 Q222 136 226 154 Q230 165 216 178" fill="#D9822B" stroke="#8C4A15" stroke-width="3.5" stroke-linecap="round"/>
         <path d="M244 137 Q252 143 246 154" fill="none" stroke="#FFF7EB" stroke-width="6" stroke-linecap="round"/>
       </g>`
        : `<path d="M214 205 Q242 206 244 185 Q245 170 230 174 Q222 176 223 188" fill="#D9822B" stroke="#8C4A15" stroke-width="3.5" stroke-linecap="round"/>`;
    const bowlSvg = isHappy
        ? `<ellipse cx="258" cy="236" rx="34" ry="11" fill="#FDE68A" stroke="#D97706" stroke-width="3"/>
       <path d="M224 236 L230 250 Q258 258 286 250 L292 236 Z" fill="#60A5FA" stroke="#2563EB" stroke-width="3"/>
       <text x="258" y="220" font-size="20" text-anchor="middle">✨</text>`
        : `<ellipse cx="258" cy="236" rx="34" ry="11" fill="#E5E7EB" stroke="#6B7280" stroke-width="3"/>
       <path d="M224 236 L230 250 Q258 258 286 250 L292 236 Z" fill="#93C5FD" stroke="#2563EB" stroke-width="3"/>`;
    const decorSvg = isHappy
        ? `<text x="48" y="64" font-size="28" class="pochi-float">❤️</text>
       <text x="252" y="58" font-size="26" class="pochi-float-delay">✨</text>
       <text x="266" y="108" font-size="24" class="pochi-float">🎵</text>`
        : `<text x="52" y="84" font-size="24">💧</text>
       <text x="258" y="216" font-size="16" font-weight="bold" fill="#57534E" text-anchor="middle">からっぽ…</text>`;
    const animClass = isHappy ? "pochi-happy-anim" : "pochi-beg-anim";
    return `
    <div class="${animClass}">
      <svg viewBox="0 0 320 265" xmlns="http://www.w3.org/2000/svg"
        style="width:100%;max-width:270px;height:auto;display:block;margin:0 auto;">
        <ellipse cx="160" cy="246" rx="92" ry="13" fill="#E7D8B9" opacity="0.8"/>
        ${tailSvg}
        <path d="M105 162 Q92 222 114 238 L206 238 Q228 222 215 162 Z" fill="#D9822B" stroke="#8C4A15" stroke-width="3.5"/>
        <path d="M132 164 Q124 218 140 238 L180 238 Q196 218 188 164 Z" fill="#FFF7EB"/>
        <path d="M126 184 L122 236 Q122 246 136 246 Q148 246 146 235 L144 184" fill="#FFF7EB" stroke="#8C4A15" stroke-width="3" stroke-linecap="round"/>
        <path d="M194 184 L198 236 Q198 246 184 246 Q172 246 174 235 L176 184" fill="#FFF7EB" stroke="#8C4A15" stroke-width="3" stroke-linecap="round"/>
        <path d="M114 156 Q160 174 206 156 L208 168 Q160 186 112 168 Z" fill="#EF4444" stroke="#991B1B" stroke-width="2.5"/>
        <circle cx="160" cy="176" r="10" fill="#FBBF24" stroke="#92400E" stroke-width="2.5"/>
        <circle cx="160" cy="178" r="2.5" fill="#92400E"/>
        <path d="M98 84 L82 34 Q80 26 90 30 L132 58 Z" fill="#D9822B" stroke="#8C4A15" stroke-width="3.5" stroke-linejoin="round"/>
        <path d="M102 74 L92 43 L121 61 Z" fill="#FDE2C8"/>
        <path d="M222 84 L238 34 Q240 26 230 30 L188 58 Z" fill="#D9822B" stroke="#8C4A15" stroke-width="3.5" stroke-linejoin="round"/>
        <path d="M218 74 L228 43 L199 61 Z" fill="#FDE2C8"/>
        <path d="M90 112 Q88 56 160 56 Q232 56 230 112 Q232 158 160 162 Q88 158 90 112 Z" fill="#D9822B" stroke="#8C4A15" stroke-width="3.5"/>
        <path d="M94 118 Q112 104 134 114 Q160 124 186 114 Q208 104 226 118 Q228 158 160 161 Q92 158 94 118 Z" fill="#FFF7EB"/>
        ${browsSvg}
        ${eyesSvg}
        ${cheeksSvg}
        <ellipse cx="160" cy="123" rx="11" ry="8" fill="#2C1E16"/>
        <ellipse cx="157" cy="120" rx="3.5" ry="2" fill="#FFFFFF" opacity="0.6"/>
        <line x1="160" y1="130" x2="160" y2="136" stroke="#2C1E16" stroke-width="3"/>
        ${mouthSvg}
        ${bowlSvg}
        ${decorSvg}
      </svg>
    </div>
  `;
}
// ============================================================================
// アクション処理
// ============================================================================
function handleTakeMedication(slot) {
    const timeStr = getFormattedTimeNow();
    appState.records[slot] = { taken: true, time: timeStr };
    appState.justTakenSlot = slot;
    const displayName = formatElderlyName(appState.elderlyName);
    const mealName = TIME_SLOTS[slot].mealName;
    appState.timeline.unshift({
        type: "meal",
        slot,
        time: timeStr,
        icon: "🐕",
        text: `${displayName}がポチに${mealName}をあげました！`,
        subtext: "ポチがしっぽをふって大喜びで完食しました♪",
    });
    saveState(appState);
    playPochiHappySound();
    render();
}
function handleUndoMedication(slot) {
    appState.records[slot] = { taken: false, time: null };
    appState.justTakenSlot = null;
    const targetIdx = appState.timeline.findIndex((item) => item.type === "meal" && item.slot === slot);
    if (targetIdx !== -1) {
        appState.timeline.splice(targetIdx, 1);
    }
    saveState(appState);
    render();
}
function handleSendStamp(stamp) {
    const timeStr = getFormattedTimeNow();
    appState.latestStamp = { ...stamp, time: timeStr };
    appState.lastSentStampNotice = `「${stamp.title}」スタンプを送りました！（${timeStr}）`;
    const displayName = formatElderlyName(appState.elderlyName);
    appState.timeline.unshift({
        type: "stamp",
        time: timeStr,
        icon: stamp.emoji,
        text: `ご家族から「${stamp.title}」スタンプを送りました`,
        subtext: `${displayName}の画面にメッセージが届いています`,
    });
    saveState(appState);
    playFamilyStampSound();
    render();
}
function handleResetDemo() {
    const preservedName = appState.elderlyName;
    const preservedView = appState.activeView;
    appState = createInitialState();
    appState.elderlyName = preservedName;
    appState.activeView = preservedView;
    saveState(appState);
    render();
}
// ============================================================================
// 描画ロジック
// ============================================================================
function updateTopControls() {
    const body = document.body;
    body.className =
        appState.activeView === "elderly" ? "theme-elderly" : "theme-family";
    const elderlyTabBtn = document.getElementById("btn-tab-elderly");
    const familyTabBtn = document.getElementById("btn-tab-family");
    if (elderlyTabBtn) {
        const isElderly = appState.activeView === "elderly";
        elderlyTabBtn.classList.toggle("active", isElderly);
        elderlyTabBtn.textContent = isElderly ? "✅ 高齢者用画面" : "🐶 高齢者用画面";
        elderlyTabBtn.setAttribute("aria-selected", String(isElderly));
    }
    if (familyTabBtn) {
        const isFamily = appState.activeView === "family";
        familyTabBtn.classList.toggle("active", isFamily);
        familyTabBtn.textContent = isFamily
            ? "✅ 家族用見守り画面"
            : "🏠 家族用見守り画面";
        familyTabBtn.setAttribute("aria-selected", String(isFamily));
    }
    const slotButtons = document.querySelectorAll(".slot-btn");
    slotButtons.forEach((btn) => {
        const slot = btn.dataset.slot;
        btn.classList.toggle("active", slot === appState.testTimeSlot);
    });
}
function renderElderlyView(root) {
    const slot = appState.testTimeSlot;
    const slotInfo = TIME_SLOTS[slot];
    const isTaken = appState.records[slot].taken;
    const showUndo = isTaken && appState.justTakenSlot === slot;
    const stamp = appState.latestStamp;
    const bubbleHtml = isTaken
        ? `<div class="pochi-bubble pochi-bubble-happy">ワン！ありがとう！<br>おいしかったよ！</div>`
        : `<div class="pochi-bubble">お腹すいたなぁ…<br>（${slot}のおくすりの時間だよ）</div>`;
    const actionButtonHtml = isTaken
        ? `<button type="button" id="btn-take-med" class="action-primary-btn" disabled>${slotInfo.doneText}</button>`
        : `<button type="button" id="btn-take-med" class="action-primary-btn">${slotInfo.buttonText}</button>`;
    const undoHtml = showUndo
        ? `<div class="undo-wrap">
         <button type="button" id="btn-undo-med" class="undo-btn">↩️ まちがえた（もとにもどす）</button>
       </div>`
        : "";
    const replayHtml = isTaken
        ? `<div class="sound-replay-wrap">
         <button type="button" id="btn-replay-sound" class="sound-replay-btn">🔊 ポチのこえを もういちど きく</button>
       </div>`
        : "";
    const stampHtml = stamp
        ? `<section class="received-stamp-card" style="background-color:${stamp.bgColor};border:3.5px solid ${stamp.borderColor};">
         <div class="received-stamp-header">💌 ごかぞくから おへんじが とどきました（${escapeHtml(stamp.time ?? "")}）</div>
         <div class="received-stamp-main">${stamp.emoji} ${escapeHtml(stamp.title)}</div>
         <div class="received-stamp-msg">${escapeHtml(stamp.message)}</div>
       </section>`
        : "";
    root.innerHTML = `
    <header class="elderly-header">
      <div class="elderly-header-title">🐾 ポチと おくすり</div>
      <div class="elderly-header-sub">いまは ${slotInfo.icon} <b>${slot}</b> の じかんです</div>
    </header>
    ${bubbleHtml}
    <div class="pochi-stage ${isTaken ? "pochi-stage-happy" : ""}">
      ${createPochiSvg(isTaken)}
    </div>
    ${actionButtonHtml}
    ${undoHtml}
    ${replayHtml}
    ${stampHtml}
  `;
    const takeBtn = document.getElementById("btn-take-med");
    if (takeBtn && !isTaken) {
        takeBtn.addEventListener("click", () => handleTakeMedication(slot));
    }
    const undoBtn = document.getElementById("btn-undo-med");
    if (undoBtn) {
        undoBtn.addEventListener("click", () => handleUndoMedication(slot));
    }
    const replayBtn = document.getElementById("btn-replay-sound");
    if (replayBtn) {
        replayBtn.addEventListener("click", () => playPochiHappySound());
    }
}
function renderFamilyView(root) {
    const displayName = formatElderlyName(appState.elderlyName);
    const safeDisplayName = escapeHtml(displayName);
    const safeRawName = escapeHtml(appState.elderlyName);
    const slotsOrder = ["朝", "昼", "晩"];
    const statusListHtml = slotsOrder
        .map((slot) => {
        const info = TIME_SLOTS[slot];
        const rec = appState.records[slot];
        if (rec.taken) {
            return `<div class="status-card status-card-done">
          <span>${info.icon} <b>${escapeHtml(rec.time ?? "")} ${info.mealName}（お薬）完了！</b></span>
          <span>✅</span>
        </div>`;
        }
        return `<div class="status-card">
        <span>${info.icon} ${info.mealName}（お薬）</span>
        <span style="color:#64748b;">まだ（これから）</span>
      </div>`;
    })
        .join("");
    const stampsHtml = FAMILY_STAMPS.map((stamp) => `
      <button type="button" class="stamp-send-btn" data-stamp-id="${stamp.id}">
        ${stamp.emoji} ${escapeHtml(stamp.title)}
      </button>
    `).join("");
    const noticeText = appState.lastSentStampNotice ??
        (appState.latestStamp
            ? `現在 ${displayName}の画面に表示中のスタンプ： ${appState.latestStamp.emoji} ${appState.latestStamp.title}（${appState.latestStamp.time ?? ""}）`
            : null);
    const noticeHtml = noticeText
        ? `<div class="family-notice">${escapeHtml(noticeText)}</div>`
        : "";
    const timelineHtml = appState.timeline.length === 0
        ? `<div class="timeline-item" style="border-left-color:#cbd5e1;">
           <div class="timeline-text">まだ今日のきろくはありません</div>
           <div class="timeline-sub">高齢者用画面で「おくすりを飲んだ」ボタンを押すと、ここにポチの様子が届きます。</div>
         </div>`
        : appState.timeline
            .map((item) => {
            const extra = item.type === "stamp" ? " timeline-item-stamp" : "";
            return `<div class="timeline-item${extra}">
              <div class="timeline-time">${item.icon} ${escapeHtml(item.time)}</div>
              <div class="timeline-text">${escapeHtml(item.text)}</div>
              <div class="timeline-sub">${escapeHtml(item.subtext)}</div>
            </div>`;
        })
            .join("");
    root.innerHTML = `
    <section class="family-hero">
      <div class="family-hero-title">🏠 ${safeDisplayName}の見守り日記</div>
      <div class="family-hero-sub">ポチへのごはんを通じて、今日の元気をお知らせします</div>
    </section>

    <div class="family-section-title">📅 今日のごはん（服薬）状況</div>
    ${statusListHtml}

    <div class="family-section-title">💌 温かいスタンプを送る</div>
    <p class="stamp-hint">ワンタップで「${safeDisplayName}」の画面にスタンプが届きます。</p>
    <div class="stamp-grid">${stampsHtml}</div>
    ${noticeHtml}

    <div class="family-section-title">🐾 ほっこりタイムライン</div>
    ${timelineHtml}

    <details class="demo-settings">
      <summary>⚙️ デモ用の設定（お名前の変更・リセット）</summary>
      <div class="demo-settings-body">
        <label for="input-elderly-name" style="font-size:15px;font-weight:700;">見守るご家族のお名前</label>
        <input id="input-elderly-name" class="name-input" type="text" maxlength="15" value="${safeRawName}" />
        <button type="button" id="btn-reset-demo" class="reset-btn">🔄 今日の記録を最初にもどす（デモ用リセット）</button>
      </div>
    </details>
  `;
    const stampBtns = root.querySelectorAll(".stamp-send-btn");
    stampBtns.forEach((btn) => {
        btn.addEventListener("click", () => {
            const stampId = btn.dataset.stampId;
            const found = FAMILY_STAMPS.find((s) => s.id === stampId);
            if (found)
                handleSendStamp(found);
        });
    });
    const nameInput = document.getElementById("input-elderly-name");
    if (nameInput) {
        nameInput.addEventListener("change", () => {
            const nextName = nameInput.value.trim();
            if (nextName) {
                appState.elderlyName = nextName;
                saveState(appState);
                render();
            }
        });
    }
    const resetBtn = document.getElementById("btn-reset-demo");
    if (resetBtn) {
        resetBtn.addEventListener("click", handleResetDemo);
    }
}
function render() {
    updateTopControls();
    const root = document.getElementById("app-root");
    if (!root)
        return;
    if (appState.activeView === "elderly") {
        renderElderlyView(root);
    }
    else {
        renderFamilyView(root);
    }
}
// ============================================================================
// 初期化（DOM 読み込み完了後にイベント登録と初回描画を行います）
// ============================================================================
function initApp() {
    const elderlyTabBtn = document.getElementById("btn-tab-elderly");
    const familyTabBtn = document.getElementById("btn-tab-family");
    if (elderlyTabBtn) {
        elderlyTabBtn.addEventListener("click", () => {
            appState.activeView = "elderly";
            appState.justTakenSlot = null;
            appState.lastSentStampNotice = null;
            saveState(appState);
            render();
        });
    }
    if (familyTabBtn) {
        familyTabBtn.addEventListener("click", () => {
            appState.activeView = "family";
            appState.justTakenSlot = null;
            saveState(appState);
            render();
        });
    }
    const slotButtons = document.querySelectorAll(".slot-btn");
    slotButtons.forEach((btn) => {
        btn.addEventListener("click", () => {
            const slot = btn.dataset.slot;
            if (slot && TIME_SLOTS[slot]) {
                appState.testTimeSlot = slot;
                appState.justTakenSlot = null;
                saveState(appState);
                render();
            }
        });
    });
    render();
}
document.addEventListener("DOMContentLoaded", initApp);
