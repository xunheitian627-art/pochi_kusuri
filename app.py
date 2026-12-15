# -*- coding: utf-8 -*-
"""
犬のお世話 × 服薬見守りWebアプリ「ポチと おくすり」プロトタイプ
------------------------------------------------------------------
【コンセプト】
・「薬を飲む＝愛犬（柴犬のポチ）にごはんをあげる」体験にすることで、
  高齢者が義務感ではなく愛着と楽しみで毎日の服薬を続けられるようにします。
・離れて暮らす家族には「監視」ではなく「ポチが喜んでごはんを食べた」という
  温かいお知らせと、気軽に返せるスタンプ機能を提供します。

【実行方法】
1. Streamlit をインストールしていない場合はインストールします:
   pip install streamlit
2. ターミナルで以下のコマンドを実行して起動します:
   streamlit run app.py
"""

import io
import math
import struct
import wave
from datetime import datetime
import streamlit as st


# ==============================================================================
# 1. ページ全体の設定（スマホ・タブレット縦画面を意識したレイアウト）
# ==============================================================================
st.set_page_config(
    page_title="ポチと おくすり",
    page_icon="🐕",
    layout="centered",
    initial_sidebar_state="collapsed",
)


# ==============================================================================
# 2. アプリ内で共通して使う定数（時間帯・スタンプの種類など）
# ==============================================================================
# 時間帯ごとの表示テキストや次の時間帯の案内をまとめた辞書です
TIME_SLOTS = {
    "朝": {
        "label": "朝",
        "icon": "🌅",
        "next_message": "次は昼です",
        "meal_name": "朝ごはん",
        "button_text": "朝のおくすりを飲んだ（ごはんをあげる）",
        "done_text": "朝のおくすり完了！（次は昼です）",
    },
    "昼": {
        "label": "昼",
        "icon": "☀️",
        "next_message": "次は晩です",
        "meal_name": "昼ごはん",
        "button_text": "昼のおくすりを飲んだ（ごはんをあげる）",
        "done_text": "昼のおくすり完了！（次は晩です）",
    },
    "晩": {
        "label": "晩",
        "icon": "🌙",
        "next_message": "きょうはおしまいです",
        "meal_name": "晩ごはん",
        "button_text": "晩のおくすりを飲んだ（ごはんをあげる）",
        "done_text": "晩のおくすり完了！（きょうはおしまいです）",
    },
}

# 家族から高齢者へ送れる温かいスタンプの定義です
FAMILY_STAMPS = [
    {
        "id": "eraine",
        "emoji": "👏",
        "title": "えらいね！",
        "message": "きょうも しっかり できて えらいね！ポチも うれしそう！",
        "bg_color": "#FFF3C4",
        "border_color": "#F59E0B",
    },
    {
        "id": "arigatou",
        "emoji": "💐",
        "title": "ありがとう",
        "message": "いつも げんきで いてくれて ありがとう！",
        "bg_color": "#FFE4E6",
        "border_color": "#FB7185",
    },
    {
        "id": "denwa",
        "emoji": "📞",
        "title": "週末電話するね",
        "message": "こんしゅうの おやすみに おでんわ するね！たのしみにしててね。",
        "bg_color": "#E0F2FE",
        "border_color": "#38BDF8",
    },
    {
        "id": "pochi_love",
        "emoji": "🐾",
        "title": "ポチも大喜びだね",
        "message": "ポチが おなかいっぱいで ニコニコだね！また あしたも あおうね。",
        "bg_color": "#DCFCE7",
        "border_color": "#4ADE80",
    },
]


# ==============================================================================
# 3. 音声生成（外部ファイルを使わず Python だけで WAV 音声を作る仕組み）
# ==============================================================================
def _build_wav_bytes(samples: list[float], sample_rate: int = 22050) -> bytes:
    """
    -1.0 〜 1.0 の音の波形データ（数値のリスト）を、
    ブラウザで再生できる WAV 形式のバイトデータに変換します。
    """
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)  # モノラル音声
        wav_file.setsampwidth(2)  # 16ビット（標準的な音質）
        wav_file.setframerate(sample_rate)

        # 数値リストを 16ビット整数（-32767 〜 32767）へ変換して書き込みます
        frames = bytearray()
        for sample in samples:
            clamped = max(-1.0, min(1.0, sample))
            frames.extend(struct.pack("<h", int(clamped * 32767)))
        wav_file.writeframes(bytes(frames))

    return buffer.getvalue()


def _add_bark_segment(
    samples: list[float],
    sample_rate: int,
    duration: float = 0.14,
    volume: float = 0.38,
) -> None:
    """
    犬の「ワン！」という元気な鳴き声風の波形を生成して追加します。
    音の高さ（周波数）を素早く上げて下げることで、子犬のような鳴き声を作ります。
    """
    total_frames = int(sample_rate * duration)
    phase = 0.0
    for i in range(total_frames):
        progress = i / total_frames
        # 鳴き始めに音が上がり、後半で少し下がるピッチカーブ
        freq = 360.0 + 340.0 * math.sin(math.pi * progress) - 90.0 * progress
        phase += 2.0 * math.pi * freq / sample_rate

        # 倍音を少し混ぜて、電子音すぎない温かみのある声にします
        wave_val = (
            0.65 * math.sin(phase)
            + 0.25 * math.sin(2.0 * phase)
            + 0.10 * math.sin(3.0 * phase)
        )

        # 音の立ち上がりと消え際を滑らかにするエンベロープ（雑音防止）
        attack = min(1.0, progress / 0.12)
        decay = max(0.0, 1.0 - max(0.0, progress - 0.35) / 0.65)
        envelope = attack * (decay ** 1.4)

        samples.append(wave_val * envelope * volume)


def _add_chime_note(
    samples: list[float],
    sample_rate: int,
    freq: float,
    duration: float,
    volume: float = 0.28,
) -> None:
    """
    優しいチャイム（鉄琴やベルのような音）の波形を生成して追加します。
    """
    total_frames = int(sample_rate * duration)
    for i in range(total_frames):
        t = i / sample_rate
        progress = i / total_frames
        # サイン波を中心に、やさしい倍音を加えます
        wave_val = 0.85 * math.sin(2.0 * math.pi * freq * t) + 0.15 * math.sin(
            4.0 * math.pi * freq * t
        )
        # すっと立ち上がって余韻を残しながら消える音の輪郭
        attack = min(1.0, progress / 0.04)
        decay = math.exp(-4.5 * progress)
        samples.append(wave_val * attack * decay * volume)


def _add_silence(samples: list[float], sample_rate: int, duration: float) -> None:
    """音と音の間に無音（休符）を挟みます。"""
    samples.extend([0.0] * int(sample_rate * duration))


@st.cache_data
def generate_pochi_happy_wav() -> bytes:
    """
    高齢者が服薬ボタンを押したときの効果音を作ります。
    「ワン！ワン！」というポチの鳴き声に続いて、優しい「ソ→ド♪」のチャイムが鳴ります。
    @st.cache_data を付けることで、毎回計算し直さず高速に動作します。
    """
    sample_rate = 22050
    samples: list[float] = []

    # ポチの「ワン！ワン！」
    _add_bark_segment(samples, sample_rate, duration=0.13, volume=0.36)
    _add_silence(samples, sample_rate, duration=0.07)
    _add_bark_segment(samples, sample_rate, duration=0.15, volume=0.40)
    _add_silence(samples, sample_rate, duration=0.08)

    # 優しいお祝いチャイム（ソ → 高いド）
    _add_chime_note(samples, sample_rate, freq=783.99, duration=0.18, volume=0.26)
    _add_chime_note(samples, sample_rate, freq=1046.50, duration=0.42, volume=0.30)

    return _build_wav_bytes(samples, sample_rate)


@st.cache_data
def generate_family_stamp_wav() -> bytes:
    """
    家族がスタンプを送ったときの優しい通知音（「ド→ミ♪」）を作ります。
    """
    sample_rate = 22050
    samples: list[float] = []
    _add_chime_note(samples, sample_rate, freq=523.25, duration=0.16, volume=0.25)
    _add_chime_note(samples, sample_rate, freq=659.25, duration=0.35, volume=0.28)
    return _build_wav_bytes(samples, sample_rate)


def play_sound(wav_bytes: bytes) -> None:
    """
    Streamlit の st.audio を使って音声を再生します。
    新しいバージョンの Streamlit では autoplay=True で自動再生し、
    未対応のバージョンでもエラーにならないようフォールバックを用意しています。
    """
    try:
        st.audio(wav_bytes, format="audio/wav", autoplay=True)
    except TypeError:
        st.audio(wav_bytes, format="audio/wav")


# ==============================================================================
# 4. 状態管理（st.session_state の初期化と更新ロジック）
# ==============================================================================
def init_session_state() -> None:
    """
    アプリ起動時に必要なデータを st.session_state に準備します。
    ボタンを押して画面が再描画されても、服薬記録やタイムラインが消えないようにします。
    """
    # デモ用タブの現在の選択状態（"elderly" = 高齢者用画面, "family" = 家族用見守り画面）
    if "active_view" not in st.session_state:
        st.session_state.active_view = "elderly"

    # 発表・テスト用の時間帯切替（"朝" / "昼" / "晩"）
    if "test_time_slot" not in st.session_state:
        st.session_state.test_time_slot = "朝"

    # 高齢者のお名前（タイムラインの文面に使います）
    if "elderly_name" not in st.session_state:
        st.session_state.elderly_name = "おばあちゃん"

    # 今日の朝・昼・晩の服薬記録（完了したかどうか・押した時刻）
    if "medication_records" not in st.session_state:
        st.session_state.medication_records = {
            "朝": {"taken": False, "time": None},
            "昼": {"taken": False, "time": None},
            "晩": {"taken": False, "time": None},
        }

    # 誤タップ防止用：ボタンを押した「直後だけ」もとにもどすボタンを出すための記録
    if "just_taken_slot" not in st.session_state:
        st.session_state.just_taken_slot = None

    # 家族側に見せる「ほっこりタイムライン」の履歴リスト
    if "timeline" not in st.session_state:
        st.session_state.timeline = []

    # 家族から高齢者へ送られた最新のスタンプ情報
    if "latest_stamp" not in st.session_state:
        st.session_state.latest_stamp = None

    # 効果音を1回だけ自動再生するためのトリガー（"pochi" / "stamp" / None）
    if "pending_sound" not in st.session_state:
        st.session_state.pending_sound = None


def format_elderly_name(name: str) -> str:
    """お名前の末尾に「さん」が重複しないように整えます。"""
    cleaned = name.strip() or "おばあちゃん"
    return cleaned if cleaned.endswith("さん") else f"{cleaned}さん"


def record_medication(slot: str) -> None:
    """
    高齢者が服薬ボタンを押したときの処理です。
    1. 指定された時間帯を「完了」にして現在時刻を記録します。
    2. タイムラインに温かいメッセージを1件追加します。
    3. 押した直後フラグを立て、ポチの嬉しい効果音を予約します。
    """
    now = datetime.now()
    time_str = f"{now.hour}:{now.minute:02d}"

    st.session_state.medication_records[slot] = {
        "taken": True,
        "time": time_str,
    }
    st.session_state.just_taken_slot = slot
    st.session_state.pending_sound = "pochi"

    meal_name = TIME_SLOTS[slot]["meal_name"]
    display_name = format_elderly_name(st.session_state.elderly_name)
    st.session_state.timeline.insert(
        0,
        {
            "type": "meal",
            "slot": slot,
            "time": time_str,
            "icon": "🐕",
            "text": f"{display_name}がポチに{meal_name}をあげました！",
            "subtext": "ポチがしっぽをふって大喜びで完食しました♪",
        },
    )


def undo_medication(slot: str) -> None:
    """
    誤タップ対策：「まちがえた（もとにもどす）」を押したときの処理です。
    服薬記録を未完了に戻し、先ほど追加したタイムラインの1件も取り消します。
    """
    st.session_state.medication_records[slot] = {
        "taken": False,
        "time": None,
    }
    st.session_state.just_taken_slot = None
    st.session_state.pending_sound = None

    # タイムラインから該当する最新の食事記録を1件だけ取り除きます
    for idx, item in enumerate(st.session_state.timeline):
        if item.get("type") == "meal" and item.get("slot") == slot:
            st.session_state.timeline.pop(idx)
            break


def send_family_stamp(stamp: dict) -> None:
    """
    家族がスタンプを押したときの処理です。
    高齢者画面に届く最新スタンプを更新し、タイムラインにも記録します。
    """
    now = datetime.now()
    time_str = f"{now.hour}:{now.minute:02d}"

    st.session_state.latest_stamp = {
        "emoji": stamp["emoji"],
        "title": stamp["title"],
        "message": stamp["message"],
        "bg_color": stamp["bg_color"],
        "border_color": stamp["border_color"],
        "time": time_str,
    }
    st.session_state.pending_sound = "stamp"

    st.session_state.timeline.insert(
        0,
        {
            "type": "stamp",
            "time": time_str,
            "icon": stamp["emoji"],
            "text": f"ご家族から「{stamp['title']}」スタンプを送りました",
            "subtext": f"{format_elderly_name(st.session_state.elderly_name)}の画面にメッセージが届いています",
        },
    )


def reset_demo_data() -> None:
    """発表のやり直し用に、今日の服薬記録とタイムラインを最初の状態に戻します。"""
    st.session_state.medication_records = {
        "朝": {"taken": False, "time": None},
        "昼": {"taken": False, "time": None},
        "晩": {"taken": False, "time": None},
    }
    st.session_state.just_taken_slot = None
    st.session_state.timeline = []
    st.session_state.latest_stamp = None
    st.session_state.pending_sound = None


# ==============================================================================
# 5. 愛犬（柴犬のポチ）のイラスト（SVG）生成
# ==============================================================================
def create_pochi_svg(is_happy: bool) -> str:
    """
    柴犬（ポチ）の SVG イラストを組み立てます。
    ・服薬前 (is_happy=False): お腹をすかせて少ししょんぼり・おねだりする姿
    ・服薬後 (is_happy=True) : ごはんを食べてにっこり！しっぽを振る姿
    ※ Streamlit の Markdown 誤判定を防ぐため、HTML の先頭スペースを入れずに記述します。
    """
    if is_happy:
        # 嬉しいとき：にっこり目・開いた笑顔の口・ピンクのほっぺ・ハート＆キラキラ
        eyes_svg = (
            '<path d="M116 108 Q126 96 136 108" fill="none" stroke="#2C1E16" stroke-width="5" stroke-linecap="round"/>'
            '<path d="M184 108 Q194 96 204 108" fill="none" stroke="#2C1E16" stroke-width="5" stroke-linecap="round"/>'
        )
        brows_svg = (
            '<ellipse cx="126" cy="90" rx="9" ry="5" fill="#FFF7EB" transform="rotate(-10 126 90)"/>'
            '<ellipse cx="194" cy="90" rx="9" ry="5" fill="#FFF7EB" transform="rotate(10 194 90)"/>'
        )
        cheeks_svg = (
            '<ellipse cx="106" cy="126" rx="12" ry="7" fill="#FF9AA2" opacity="0.7"/>'
            '<ellipse cx="214" cy="126" rx="12" ry="7" fill="#FF9AA2" opacity="0.7"/>'
        )
        mouth_svg = (
            '<path d="M148 134 Q160 144 172 134" fill="none" stroke="#2C1E16" stroke-width="4" stroke-linecap="round"/>'
            '<path d="M151 137 Q160 158 169 137 Z" fill="#FF7B89" stroke="#2C1E16" stroke-width="2.5"/>'
        )
        tail_svg = (
            '<g class="pochi-tail-wag">'
            '<path d="M214 198 Q254 185 256 150 Q258 128 238 132 Q222 136 226 154 Q230 165 216 178" '
            'fill="#D9822B" stroke="#8C4A15" stroke-width="3.5" stroke-linecap="round"/>'
            '<path d="M244 137 Q252 143 246 154" fill="none" stroke="#FFF7EB" stroke-width="6" stroke-linecap="round"/>'
            '</g>'
        )
        bowl_svg = (
            '<ellipse cx="258" cy="236" rx="34" ry="11" fill="#FDE68A" stroke="#D97706" stroke-width="3"/>'
            '<path d="M224 236 L230 250 Q258 258 286 250 L292 236 Z" fill="#60A5FA" stroke="#2563EB" stroke-width="3"/>'
            '<text x="258" y="220" font-size="20" text-anchor="middle">✨</text>'
        )
        decor_svg = (
            '<text x="48" y="64" font-size="28" class="pochi-float">❤️</text>'
            '<text x="252" y="58" font-size="26" class="pochi-float-delay">✨</text>'
            '<text x="266" y="108" font-size="24" class="pochi-float">🎵</text>'
        )
        wrapper_class = "pochi-svg-wrap pochi-happy-anim"
    else:
        # おねだり中：うるうるの大きな目・しょんぼり垂れ眉・小さな口・空のお皿
        eyes_svg = (
            '<circle cx="126" cy="110" r="11" fill="#2C1E16"/>'
            '<circle cx="194" cy="110" r="11" fill="#2C1E16"/>'
            '<circle cx="122" cy="106" r="4" fill="#FFFFFF"/>'
            '<circle cx="190" cy="106" r="4" fill="#FFFFFF"/>'
            '<circle cx="129" cy="114" r="2" fill="#FFFFFF"/>'
            '<circle cx="197" cy="114" r="2" fill="#FFFFFF"/>'
        )
        brows_svg = (
            '<ellipse cx="123" cy="91" rx="9" ry="5" fill="#FFF7EB" transform="rotate(-20 123 91)"/>'
            '<ellipse cx="197" cy="91" rx="9" ry="5" fill="#FFF7EB" transform="rotate(20 197 91)"/>'
        )
        cheeks_svg = (
            '<ellipse cx="106" cy="126" rx="10" ry="6" fill="#FF9AA2" opacity="0.45"/>'
            '<ellipse cx="214" cy="126" rx="10" ry="6" fill="#FF9AA2" opacity="0.45"/>'
        )
        mouth_svg = (
            '<path d="M150 137 Q160 131 170 137" fill="none" stroke="#2C1E16" stroke-width="3.5" stroke-linecap="round"/>'
            '<path d="M154 143 Q160 140 166 143" fill="none" stroke="#8C4A15" stroke-width="2.5" stroke-linecap="round"/>'
        )
        tail_svg = (
            '<path d="M214 205 Q242 206 244 185 Q245 170 230 174 Q222 176 223 188" '
            'fill="#D9822B" stroke="#8C4A15" stroke-width="3.5" stroke-linecap="round"/>'
        )
        bowl_svg = (
            '<ellipse cx="258" cy="236" rx="34" ry="11" fill="#E5E7EB" stroke="#6B7280" stroke-width="3"/>'
            '<path d="M224 236 L230 250 Q258 258 286 250 L292 236 Z" fill="#93C5FD" stroke="#2563EB" stroke-width="3"/>'
        )
        decor_svg = (
            '<text x="52" y="84" font-size="24">💧</text>'
            '<text x="258" y="216" font-size="16" font-weight="bold" fill="#57534E" text-anchor="middle">からっぽ…</text>'
        )
        wrapper_class = "pochi-svg-wrap pochi-beg-anim"

    return (
        f'<div class="{wrapper_class}">'
        '<svg viewBox="0 0 320 265" xmlns="http://www.w3.org/2000/svg" '
        'style="width:100%;max-width:270px;height:auto;display:block;margin:0 auto;">'
        # 地面のやさしい影
        '<ellipse cx="160" cy="246" rx="92" ry="13" fill="#E7D8B9" opacity="0.8"/>'
        # しっぽ
        f'{tail_svg}'
        # 柴犬の体（お座り姿）
        '<path d="M105 162 Q92 222 114 238 L206 238 Q228 222 215 162 Z" '
        'fill="#D9822B" stroke="#8C4A15" stroke-width="3.5"/>'
        # 白いお腹（柴犬の白い毛並み）
        '<path d="M132 164 Q124 218 140 238 L180 238 Q196 218 188 164 Z" fill="#FFF7EB"/>'
        # 前足（左右）
        '<path d="M126 184 L122 236 Q122 246 136 246 Q148 246 146 235 L144 184" '
        'fill="#FFF7EB" stroke="#8C4A15" stroke-width="3" stroke-linecap="round"/>'
        '<path d="M194 184 L198 236 Q198 246 184 246 Q172 246 174 235 L176 184" '
        'fill="#FFF7EB" stroke="#8C4A15" stroke-width="3" stroke-linecap="round"/>'
        # 赤い首輪と金の鈴
        '<path d="M114 156 Q160 174 206 156 L208 168 Q160 186 112 168 Z" '
        'fill="#EF4444" stroke="#991B1B" stroke-width="2.5"/>'
        '<circle cx="160" cy="176" r="10" fill="#FBBF24" stroke="#92400E" stroke-width="2.5"/>'
        '<circle cx="160" cy="178" r="2.5" fill="#92400E"/>'
        # 柴犬のピンと立った三角の耳（左右）
        '<path d="M98 84 L82 34 Q80 26 90 30 L132 58 Z" '
        'fill="#D9822B" stroke="#8C4A15" stroke-width="3.5" stroke-linejoin="round"/>'
        '<path d="M102 74 L92 43 L121 61 Z" fill="#FDE2C8"/>'
        '<path d="M222 84 L238 34 Q240 26 230 30 L188 58 Z" '
        'fill="#D9822B" stroke="#8C4A15" stroke-width="3.5" stroke-linejoin="round"/>'
        '<path d="M218 74 L228 43 L199 61 Z" fill="#FDE2C8"/>'
        # 柴犬の丸みのある頭・ふっくらした頬
        '<path d="M90 112 Q88 56 160 56 Q232 56 230 112 Q232 158 160 162 Q88 158 90 112 Z" '
        'fill="#D9822B" stroke="#8C4A15" stroke-width="3.5"/>'
        # 柴犬特有の白いお顔（裏白）
        '<path d="M94 118 Q112 104 134 114 Q160 124 186 114 Q208 104 226 118 '
        'Q228 158 160 161 Q92 158 94 118 Z" fill="#FFF7EB"/>'
        # 麻呂眉・目・ほっぺ・鼻・口
        f'{brows_svg}'
        f'{eyes_svg}'
        f'{cheeks_svg}'
        '<ellipse cx="160" cy="123" rx="11" ry="8" fill="#2C1E16"/>'
        '<ellipse cx="157" cy="120" rx="3.5" ry="2" fill="#FFFFFF" opacity="0.6"/>'
        '<line x1="160" y1="130" x2="160" y2="136" stroke="#2C1E16" stroke-width="3"/>'
        f'{mouth_svg}'
        # ごはんのお皿と周りの装飾
        f'{bowl_svg}'
        f'{decor_svg}'
        '</svg></div>'
    )


# ==============================================================================
# 6. CSS デザイン（高齢者向け高コントラスト・大きな文字・優しい色合い）
# ==============================================================================
def apply_custom_css(is_elderly_view: bool) -> None:
    """
    画面全体の見た目（スマホ縦画面幅・パステルカラー・大きなボタン・アニメーション）を
    CSS で調整します。
    """
    # 高齢者用画面はパステルイエロー＆淡いクリーム、家族画面は淡い水色でやさしく区別します
    bg_color = "#FFFDF0" if is_elderly_view else "#F0F8FF"

    css = f"""
<style>
/* アプリ全体の背景色とスマホ縦画面を意識した幅設定 */
.stApp {{
    background-color: {bg_color};
    color: #241C18;
}}
.block-container {{
    max-width: 500px !important;
    padding-top: 1.2rem !important;
    padding-bottom: 3rem !important;
    padding-left: 1rem !important;
    padding-right: 1rem !important;
}}

/* プロトタイプで見やすいよう、標準のメニューやフッターを隠します */
#MainMenu {{visibility: hidden;}}
footer {{visibility: hidden;}}
header {{visibility: hidden;}}

/* 全体の文字を読みやすく高コントラストにします（高齢者画面は本文20px以上） */
.elderly-body-text {{
    font-size: 22px !important;
    line-height: 1.6 !important;
    color: #241C18 !important;
    font-weight: 700 !important;
}}

/* デモ用の切り替えバーのヘッダー */
.demo-bar-header {{
    background-color: #FFFFFF;
    border: 2px solid #CBD5E1;
    border-radius: 14px;
    padding: 8px 14px;
    margin-bottom: 10px;
    font-size: 15px;
    font-weight: 800;
    color: #334155;
    text-align: center;
    box-shadow: 0 2px 6px rgba(0, 0, 0, 0.04);
}}

/* 高齢者画面上部の挨拶・時間帯ヘッダー */
.elderly-header {{
    background: linear-gradient(135deg, #FEF3C7 0%, #E0F2FE 100%);
    border: 3px solid #F59E0B;
    border-radius: 22px;
    padding: 14px 18px;
    text-align: center;
    margin-bottom: 16px;
    box-shadow: 0 4px 10px rgba(245, 158, 11, 0.14);
}}
.elderly-header-title {{
    font-size: 26px;
    font-weight: 900;
    color: #1F1713;
    margin: 0;
}}
.elderly-header-sub {{
    font-size: 20px;
    font-weight: 700;
    color: #443730;
    margin-top: 4px;
}}

/* ポチの吹き出し */
.pochi-bubble {{
    position: relative;
    background-color: #FFFFFF;
    border: 3.5px solid #D97706;
    border-radius: 24px;
    padding: 16px 20px;
    margin: 0 auto 10px auto;
    text-align: center;
    font-size: 24px;
    font-weight: 900;
    line-height: 1.45;
    color: #1F1713;
    box-shadow: 0 5px 12px rgba(217, 119, 6, 0.15);
}}
.pochi-bubble-happy {{
    background-color: #FFFBEB;
    border-color: #16A34A;
    color: #14532D;
}}
.pochi-bubble::after {{
    content: "";
    position: absolute;
    bottom: -16px;
    left: 50%;
    transform: translateX(-50%);
    border-width: 16px 14px 0 14px;
    border-style: solid;
    border-color: #D97706 transparent transparent transparent;
}}
.pochi-bubble-happy::after {{
    border-color: #16A34A transparent transparent transparent;
}}

/* ポチのイラスト表示枠 */
.pochi-stage {{
    background: radial-gradient(circle, #FFFFFF 45%, #FEF9C3 100%);
    border: 3px solid #FDE68A;
    border-radius: 28px;
    padding: 14px 10px 8px 10px;
    margin-bottom: 16px;
    text-align: center;
}}
.pochi-stage-happy {{
    background: radial-gradient(circle, #FFFFFF 45%, #DCFCE7 100%);
    border-color: #86EFAC;
}}

/* ポチのアニメーション */
@keyframes pochiBeg {{
    0%, 100% {{ transform: translateY(0px) rotate(0deg); }}
    50% {{ transform: translateY(-4px) rotate(-1.5deg); }}
}}
@keyframes pochiHappy {{
    0%, 100% {{ transform: translateY(0px) scale(1); }}
    35% {{ transform: translateY(-12px) scale(1.03); }}
    70% {{ transform: translateY(-4px) scale(1.01); }}
}}
@keyframes tailWag {{
    0%, 100% {{ transform: rotate(0deg); }}
    50% {{ transform: rotate(10deg); }}
}}
@keyframes floatMark {{
    0%, 100% {{ transform: translateY(0px); opacity: 0.9; }}
    50% {{ transform: translateY(-8px); opacity: 1; }}
}}
.pochi-beg-anim {{
    animation: pochiBeg 2.2s ease-in-out infinite;
}}
.pochi-happy-anim {{
    animation: pochiHappy 0.85s ease-in-out infinite;
}}
.pochi-tail-wag {{
    transform-origin: 215px 195px;
    animation: tailWag 0.35s ease-in-out infinite;
}}
.pochi-float {{
    animation: floatMark 1.5s ease-in-out infinite;
}}
.pochi-float-delay {{
    animation: floatMark 1.5s ease-in-out 0.5s infinite;
}}

/* 家族から届いたスタンプカード（高齢者画面用） */
.received-stamp-card {{
    border-radius: 22px;
    padding: 16px 18px;
    margin-top: 14px;
    margin-bottom: 14px;
    text-align: center;
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.08);
}}
.received-stamp-header {{
    font-size: 20px;
    font-weight: 800;
    color: #374151;
    margin-bottom: 6px;
}}
.received-stamp-main {{
    font-size: 28px;
    font-weight: 900;
    color: #111827;
    margin: 4px 0;
}}
.received-stamp-msg {{
    font-size: 21px;
    font-weight: 700;
    color: #1F2937;
    line-height: 1.5;
}}

/* 高齢者用の特大ボタン（primary ボタンを特大サイズに装飾します） */
div.stButton > button[kind="primary"] {{
    background: linear-gradient(180deg, #F97316 0%, #EA580C 100%) !important;
    color: #FFFFFF !important;
    border: 4px solid #9A3412 !important;
    border-radius: 26px !important;
    min-height: 92px !important;
    padding: 16px 18px !important;
    font-size: 26px !important;
    font-weight: 900 !important;
    box-shadow: 0 7px 0 #9A3412, 0 10px 18px rgba(0, 0, 0, 0.18) !important;
    transition: transform 0.1s ease !important;
}}
div.stButton > button[kind="primary"] * {{
    font-size: 26px !important;
    font-weight: 900 !important;
    line-height: 1.35 !important;
    color: #FFFFFF !important;
}}
div.stButton > button[kind="primary"]:hover {{
    background: linear-gradient(180deg, #FB923C 0%, #EA580C 100%) !important;
    transform: translateY(-1px) !important;
}}
div.stButton > button[kind="primary"]:active {{
    transform: translateY(4px) !important;
    box-shadow: 0 3px 0 #9A3412 !important;
}}
/* 完了後の無効化ボタン（二重飲み防止時の見やすい表示） */
div.stButton > button[kind="primary"]:disabled {{
    background: #DCFCE7 !important;
    border: 4px solid #16A34A !important;
    box-shadow: none !important;
    opacity: 1 !important;
    cursor: default !important;
}}
div.stButton > button[kind="primary"]:disabled,
div.stButton > button[kind="primary"]:disabled * {{
    color: #14532D !important;
    font-size: 25px !important;
}}

/* 通常のボタン（secondary）の文字サイズ設定 */
div.stButton > button[kind="secondary"] {{
    border-radius: 16px !important;
    border: 2px solid #94A3B8 !important;
    background-color: #FFFFFF !important;
    min-height: 52px !important;
    font-size: 18px !important;
    font-weight: 800 !important;
    color: #1E293B !important;
}}
div.stButton > button[kind="secondary"] * {{
    font-size: 18px !important;
    font-weight: 800 !important;
    color: #1E293B !important;
}}

/* 家族画面のステータスカードとタイムライン */
.family-section-title {{
    font-size: 22px;
    font-weight: 900;
    color: #0F172A;
    margin: 14px 0 10px 0;
    padding-left: 10px;
    border-left: 6px solid #0284C7;
}}
.status-card {{
    background-color: #FFFFFF;
    border: 2.5px solid #CBD5E1;
    border-radius: 18px;
    padding: 12px 16px;
    margin-bottom: 10px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 19px;
    font-weight: 700;
    color: #1E293B;
}}
.status-card-done {{
    background-color: #F0FDF4;
    border-color: #22C55E;
    color: #14532D;
}}
.timeline-item {{
    background-color: #FFFFFF;
    border-left: 6px solid #F59E0B;
    border-radius: 14px;
    padding: 12px 14px;
    margin-bottom: 10px;
    box-shadow: 0 2px 6px rgba(15, 23, 42, 0.06);
}}
.timeline-item-stamp {{
    border-left-color: #38BDF8;
    background-color: #F8FAFC;
}}
.timeline-time {{
    font-size: 15px;
    font-weight: 800;
    color: #64748B;
}}
.timeline-text {{
    font-size: 19px;
    font-weight: 800;
    color: #0F172A;
    margin-top: 2px;
}}
.timeline-sub {{
    font-size: 16px;
    color: #475569;
    margin-top: 2px;
}}
</style>
"""
    st.markdown(css, unsafe_allow_html=True)


# ==============================================================================
# 7. 上部のデモ用コントロール（画面切替タブ ＆ 時間帯テスト切替）
# ==============================================================================
def render_demo_controls() -> None:
    """
    画面の最上部に、発表・動作テスト用の切り替えUIを表示します。
    1. 「高齢者用画面」と「家族用見守り画面」の切り替えタブ
    2. 「朝・昼・晩」の時間帯テスト切替
    """
    st.markdown(
        '<div class="demo-bar-header">📱 デモ・発表用コントロール（画面と時間帯を切り替えられます）</div>',
        unsafe_allow_html=True,
    )

    # 画面切り替えタブ（2つのボタンで切り替え状態を分かりやすく表示）
    col_tab1, col_tab2 = st.columns(2)
    with col_tab1:
        elderly_label = (
            "✅ 高齢者用画面"
            if st.session_state.active_view == "elderly"
            else "🐶 高齢者用画面"
        )
        if st.button(elderly_label, use_container_width=True, key="tab_elderly"):
            st.session_state.active_view = "elderly"
            st.session_state.just_taken_slot = None
            st.rerun()

    with col_tab2:
        family_label = (
            "✅ 家族用見守り画面"
            if st.session_state.active_view == "family"
            else "🏠 家族用見守り画面"
        )
        if st.button(family_label, use_container_width=True, key="tab_family"):
            st.session_state.active_view = "family"
            st.session_state.just_taken_slot = None
            st.rerun()

    # 時間帯テスト切替（朝・昼・晩）
    selected_slot = st.radio(
        "🕒 時間帯テスト切替",
        options=["朝", "昼", "晩"],
        index=["朝", "昼", "晩"].index(st.session_state.test_time_slot),
        horizontal=True,
        format_func=lambda s: f"{TIME_SLOTS[s]['icon']} {s}",
        key="time_slot_radio",
    )
    if selected_slot != st.session_state.test_time_slot:
        st.session_state.test_time_slot = selected_slot
        # 時間帯を切り替えたときは「押した直後」状態をリセットします
        st.session_state.just_taken_slot = None
        st.rerun()

    st.markdown(
        '<hr style="margin:6px 0 14px 0;border:none;border-top:2px dashed #CBD5E1;">',
        unsafe_allow_html=True,
    )


# ==============================================================================
# 8. 高齢者用画面（80代向け超シンプルUI・英語表記なし）
# ==============================================================================
def render_elderly_view() -> None:
    """
    80代以上の高齢者向けのメイン画面を描画します。
    文字は大きく、色合いは温かく、操作ボタンは1つだけにして迷わない設計です。
    """
    slot = st.session_state.test_time_slot
    slot_info = TIME_SLOTS[slot]
    record = st.session_state.medication_records[slot]
    is_taken = record["taken"]

    # 1) あたたかいヘッダー（今の時間帯を表示）
    st.markdown(
        f"""
<div class="elderly-header">
<div class="elderly-header-title">🐾 ポチと おくすり</div>
<div class="elderly-header-sub">いまは {slot_info['icon']} <b>{slot}</b> の じかんです</div>
</div>
""",
        unsafe_allow_html=True,
    )

    # 2) ポチの吹き出し（服薬前と服薬後でメッセージが変わります）
    if is_taken:
        st.markdown(
            '<div class="pochi-bubble pochi-bubble-happy">'
            'ワン！ありがとう！<br>おいしかったよ！'
            "</div>",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f'<div class="pochi-bubble">'
            f"お腹すいたなぁ…<br>（{slot}のおくすりの時間だよ）"
            "</div>",
            unsafe_allow_html=True,
        )

    # 3) 中央の愛犬ポチ（柴犬）イラスト
    stage_class = "pochi-stage pochi-stage-happy" if is_taken else "pochi-stage"
    pochi_svg = create_pochi_svg(is_happy=is_taken)
    st.markdown(f'<div class="{stage_class}">{pochi_svg}</div>', unsafe_allow_html=True)

    # 4) 1画面1アクションの特大ボタン
    if not is_taken:
        # まだ飲んでいないとき：押したくなる特大ボタンを1つだけ表示
        if st.button(
            slot_info["button_text"],
            type="primary",
            use_container_width=True,
            key=f"take_med_{slot}",
        ):
            record_medication(slot)
            st.rerun()
    else:
        # 一度押したあと：完了表示のボタン（押せない状態）に変わり二重飲みを防ぎます
        st.button(
            slot_info["done_text"],
            type="primary",
            disabled=True,
            use_container_width=True,
            key=f"done_med_{slot}",
        )

        # 押した直後だけ、誤タップ対策の「もとにもどす」ボタンを小さく表示します
        if st.session_state.just_taken_slot == slot:
            st.write("")
            col_left, col_undo, col_right = st.columns([1, 2, 1])
            with col_undo:
                if st.button(
                    "↩️ まちがえた（もとにもどす）",
                    type="secondary",
                    use_container_width=True,
                    key=f"undo_{slot}",
                ):
                    undo_medication(slot)
                    st.rerun()

    # 5) ボタンを押した直後の効果音再生（優しいチャイム＋ポチの鳴き声）
    if st.session_state.pending_sound == "pochi":
        st.markdown(
            '<p class="elderly-body-text" style="text-align:center;margin-top:12px;">'
            "🔊 ポチの うれしい おとが なります"
            "</p>",
            unsafe_allow_html=True,
        )
        play_sound(generate_pochi_happy_wav())
        st.session_state.pending_sound = None
    elif is_taken:
        # 完了後に聞き直したいときのための優しい案内と再生バー
        st.markdown(
            '<p class="elderly-body-text" style="text-align:center;margin-top:12px;">'
            "🔊 ポチのこえを きく"
            "</p>",
            unsafe_allow_html=True,
        )
        st.audio(generate_pochi_happy_wav(), format="audio/wav")

    # 6) 家族から届いたスタンプがあるときは、大きくあたたかく表示します
    stamp = st.session_state.latest_stamp
    if stamp is not None:
        st.markdown(
            f"""
<div class="received-stamp-card" style="background-color:{stamp['bg_color']};border:3.5px solid {stamp['border_color']};">
<div class="received-stamp-header">💌 ごかぞくから おへんじが とどきました（{stamp['time']}）</div>
<div class="received-stamp-main">{stamp['emoji']} {stamp['title']}</div>
<div class="received-stamp-msg">{stamp['message']}</div>
</div>
""",
            unsafe_allow_html=True,
        )


# ==============================================================================
# 9. 家族用見守り画面（離れている家族のスマホ画面）
# ==============================================================================
def render_family_view() -> None:
    """
    離れて暮らす家族向けの画面を描画します。
    ・今日の朝/昼/晩の服薬状況と押下時刻
    ・ほっこりタイムライン
    ・ワンタップで送れるスタンプ返信
    """
    display_name = format_elderly_name(st.session_state.elderly_name)

    st.markdown(
        f"""
<div style="background-color:#FFFFFF;border:2.5px solid #38BDF8;border-radius:20px;padding:14px 18px;margin-bottom:14px;">
<div style="font-size:23px;font-weight:900;color:#0C4A6E;">🏠 {display_name}の見守り日記</div>
<div style="font-size:17px;color:#475569;margin-top:4px;">
ポチへのごはんを通じて、今日の元気をお知らせします
</div>
</div>
""",
        unsafe_allow_html=True,
    )

    # 1) 今日の服薬ステータス（朝・昼・晩の一覧）
    st.markdown('<div class="family-section-title">📅 今日のごはん（服薬）状況</div>', unsafe_allow_html=True)

    for slot in ["朝", "昼", "晩"]:
        info = TIME_SLOTS[slot]
        rec = st.session_state.medication_records[slot]
        if rec["taken"]:
            st.markdown(
                f"""
<div class="status-card status-card-done">
<span>{info['icon']} <b>{rec['time']} {info['meal_name']}（お薬）完了！</b></span>
<span>✅</span>
</div>
""",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f"""
<div class="status-card">
<span>{info['icon']} {info['meal_name']}（お薬）</span>
<span style="color:#64748B;">まだ（これから）</span>
</div>
""",
                unsafe_allow_html=True,
            )

    # 2) スタンプ返信機能（ワンタップで高齢者側の画面へ届きます）
    st.markdown(
        '<div class="family-section-title">💌 温かいスタンプを送る</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        f'<p style="font-size:16px;color:#334155;margin-bottom:8px;">'
        f"ワンタップで「{display_name}」の画面にスタンプが届きます。</p>",
        unsafe_allow_html=True,
    )

    # 2列×2行の大きな押しやすいスタンプボタン
    for row_start in range(0, len(FAMILY_STAMPS), 2):
        cols = st.columns(2)
        for col_idx in range(2):
            stamp_idx = row_start + col_idx
            if stamp_idx < len(FAMILY_STAMPS):
                stamp = FAMILY_STAMPS[stamp_idx]
                with cols[col_idx]:
                    if st.button(
                        f"{stamp['emoji']} {stamp['title']}",
                        use_container_width=True,
                        key=f"send_stamp_{stamp['id']}",
                    ):
                        send_family_stamp(stamp)
                        st.rerun()

    # スタンプ送信直後の効果音＆送信完了メッセージ
    if st.session_state.pending_sound == "stamp":
        st.success(f"「{st.session_state.latest_stamp['title']}」スタンプを送りました！")
        play_sound(generate_family_stamp_wav())
        st.session_state.pending_sound = None
    elif st.session_state.latest_stamp is not None:
        latest = st.session_state.latest_stamp
        st.info(
            f"現在 {display_name}の画面に表示中のスタンプ： {latest['emoji']} {latest['title']}（{latest['time']}）"
        )

    # 3) ほっこりタイムライン
    st.markdown(
        '<div class="family-section-title">🐾 ほっこりタイムライン</div>',
        unsafe_allow_html=True,
    )

    if not st.session_state.timeline:
        st.markdown(
            """
<div class="timeline-item" style="border-left-color:#CBD5E1;">
<div class="timeline-text">まだ今日のきろくはありません</div>
<div class="timeline-sub">高齢者用画面で「おくすりを飲んだ」ボタンを押すと、ここにポチの様子が届きます。</div>
</div>
""",
            unsafe_allow_html=True,
        )
    else:
        for item in st.session_state.timeline:
            extra_class = " timeline-item-stamp" if item["type"] == "stamp" else ""
            st.markdown(
                f"""
<div class="timeline-item{extra_class}">
<div class="timeline-time">{item['icon']} {item['time']}</div>
<div class="timeline-text">{item['text']}</div>
<div class="timeline-sub">{item['subtext']}</div>
</div>
""",
                unsafe_allow_html=True,
            )

    # 4) 発表・デモ用の設定（お名前の変更とリセット）
    with st.expander("⚙️ デモ用の設定（お名前の変更・リセット）"):
        new_name = st.text_input(
            "見守るご家族のお名前",
            value=st.session_state.elderly_name,
            max_chars=15,
        )
        if new_name.strip() and new_name.strip() != st.session_state.elderly_name:
            st.session_state.elderly_name = new_name.strip()
            st.rerun()

        if st.button("🔄 今日の記録を最初にもどす（デモ用リセット）", use_container_width=True):
            reset_demo_data()
            st.rerun()


# ==============================================================================
# 10. メイン処理（ここからアプリが動き始めます）
# ==============================================================================
def main() -> None:
    """アプリ全体の流れを制御するメイン関数です。"""
    # 状態データを初期化
    init_session_state()

    # 現在のタブに応じたデザイン（CSS）を適用
    is_elderly = st.session_state.active_view == "elderly"
    apply_custom_css(is_elderly_view=is_elderly)

    # 上部のデモ用切り替えUIを表示
    render_demo_controls()

    # 選択されているタブの画面を描画
    if is_elderly:
        render_elderly_view()
    else:
        render_family_view()


if __name__ == "__main__":
    main()
