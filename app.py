# 분리스캔 — 메인 화면 + 분리스걸 챗봇 창 (Streamlit)
# 실행: streamlit run app.py
import base64
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
from ultralytics import YOLO

import streamlit as st

import ai
from live_cam import live_camera

HERE = Path(__file__).parent
st.set_page_config(page_title="분리스캔", page_icon="♻️", layout="centered", initial_sidebar_state="collapsed")

# ───────────── 기본 설정 ─────────────
try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo("Asia/Seoul")
except Exception:  # 윈도우에 tzdata 없을 때는 컴퓨터 시간
    TZ = None

TIPS = [  # 한 줄로 보이도록 짧게
    "종이 영수증은 감열지라 재활용 안 돼요. 종량제 봉투로!",
    "투명 페트병은 라벨 떼고 찌그러뜨려 전용 칸에 버려요.",
    "택배 박스는 송장·테이프 떼고 펴서 종이류로 버려요.",
    "음식이 밴 컵라면 스티로폼은 종량제 봉투에 버려요.",
    "깨진 유리는 신문지로 싸서 종량제 봉투에 버려요.",
    "아이스팩 젤은 하수구 말고 통째로 종량제 봉투에!",
    "종이컵은 헹궈서 종이컵 전용 수거함에 버려요.",
]
CHIPS = [("🗓️", "관악구 신림동 분리수거 배출 요일은 언제야?"), ("🧾", "영수증은 종이로 버려도 돼?"),
         ("📦", "택배 박스 송장은 어떻게 버려?")]  # 문장 추천 3개 (한 줄씩)
WEEK = "월화수목금토일"
LIVE_MS = int(float(os.getenv("LIVE_INTERVAL", "3")) * 1000)  # 라이브 분석 간격(초)


def now():
    return dt.datetime.now(TZ)


def ampm(t):
    return f'{"오전" if t.hour < 12 else "오후"} {(t.hour % 12) or 12}:{t.minute:02d}'


def em_width(text):
    """글자 폭 대충 계산(한글 1, 영문·숫자 0.55, 공백 0.3) → 한 줄에 맞는 글자 크기 계산용"""
    w = 0.0
    for ch in text:
        w += 0.3 if ch == " " else 0.55 if ord(ch) < 0x1100 else 1.0
    return w


def fit(text, max_rem, extra_px=0):
    """화면 폭에 맞춰 줄어드는 글자 크기(CSS). 부모에 container-type 필요"""
    return f"font-size:min({max_rem}rem, calc((100cqw - {extra_px}px) / {em_width(text) + 0.4:.2f}))"


@st.cache_data
def b64(path):
    return base64.b64encode((HERE / path).read_bytes()).decode()


MASCOT = f"data:image/gif;base64,{b64('assets/bunriseugeol.gif')}"

# ───────────── 스타일 (세이지 그린 파스텔 · 휴대폰 세로 화면 기준) ─────────────
st.markdown(f"""
<style>
:root {{ --g:#1F8A5B; --g2:#5DAA84; --mint:#E8F4EC; --line:#E3E9E4; --sub:#5B6660; }}
/* 시안 배치(가로)를 폰에서도 그대로 유지: 줄바꿈 없이 크기만 줄어듦 */
.block-container {{ max-width: 880px; padding: 1.6rem 1.2rem 3rem; word-break: keep-all; }}
header[data-testid="stHeader"] {{ display:none; }}
.logo {{ font-size: 1.2rem; line-height:1; font-weight: 800; color: var(--g); letter-spacing:-.5px; white-space:nowrap; }}
.hello {{ container-type:inline-size; }}
.tipbox {{ container-type:inline-size; }}
.hello h1 {{ white-space:nowrap; font-size: 2.3rem; font-weight: 800; margin: 0; padding:0; letter-spacing:-1px; line-height:1.25; }}
.hello h1 .sub {{ font-size:.5em; font-weight:500; color:var(--sub); letter-spacing:0; }}
.st-key-hellorow {{ position:relative; align-items:flex-end; flex-wrap:nowrap; gap:.6rem; margin-top:62px; }}
[data-testid="stLayoutWrapper"]:has(> .st-key-mascotcol) {{ flex:0 0 auto !important; width:auto !important; min-width:0 !important; }}
[data-testid="stLayoutWrapper"]:has(> .st-key-hellotxt) {{ flex:1 1 0 !important; min-width:0; }}
.st-key-hellotxt {{ gap:0 !important; width:100% !important; max-width:none !important; min-width:0; padding-bottom:.4rem; }}
.st-key-mascotcol {{ width:auto !important; gap:0 !important; }}
/* 로고·말풍선: 윗선을 같은 높이(맨 위)에 놓음. 말풍선은 분리스걸 머리 위에 붙음 */
.logo {{ position:absolute; top:-62px; left:0; }}
.bubble {{ position:absolute !important; top:-62px; right:0; width:max-content; z-index:3; }}
.st-key-hellotxt [data-testid="stElementContainer"]:has(.logo), .st-key-mascotcol [data-testid="stElementContainer"]:has(.bubble) {{ position:static; height:0; min-height:0; overflow:visible; }}
.st-key-scanrow {{ flex-wrap:nowrap; gap:1rem; align-items:stretch; }}
/* 사진 탭: 올리기 칸을 카메라만큼 세로로 길게 */
.st-key-camcol [data-testid="stFileUploaderDropzone"] {{ min-height: 360px; display:flex; flex-direction:column; justify-content:center; align-items:center; text-align:center; gap:.8rem; }}
[data-testid="stLayoutWrapper"]:has(> .st-key-camcol) {{ flex:55 1 0 !important; min-width:0; }}
[data-testid="stLayoutWrapper"]:has(> .st-key-rescol) {{ flex:45 1 0 !important; min-width:0; }}
.st-key-camcol, .st-key-rescol {{ width:100% !important; min-width:0; }}
.bubble {{ position: relative; background:#fff; border:1px solid var(--line); border-radius:16px;
  padding:.6rem .85rem; box-shadow:0 2px 8px rgba(30,60,40,.06); font-size:.9rem; line-height:1.45; white-space:nowrap; }}
.bubble:after {{ content:""; position:absolute; right:37px; bottom:-8px; width:14px; height:14px; background:#fff;
  border-right:1px solid var(--line); border-bottom:1px solid var(--line); transform:rotate(45deg); }}
.tip {{ background: var(--mint); border:1px solid #CFE5D7; border-radius:14px; padding:.75rem .95rem;
  font-size:.92rem; line-height:1.5; margin: .5rem 0 .9rem; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.tip b {{ font-weight:800; }}
/* 마스코트 버튼: 누르면 채팅창 */
.st-key-mascot {{ flex:0 0 auto; }}
.st-key-mascot button {{ width:88px; height:88px; border:none !important; background: url({MASCOT}) center/88px no-repeat !important;
  image-rendering: pixelated; box-shadow:none !important; color: transparent !important; }}
.st-key-mascot button:hover, .st-key-mascot button:active {{ transform: translateY(-3px); transition:.15s; }}
.st-key-mascot button p {{ font-size:0 !important; }}
/* 라이브/사진 토글 */
.st-key-mode [data-testid="stButtonGroup"] {{ background:#F0F3F1; border-radius:12px; padding:4px; }}
.st-key-mode button {{ flex:1 1 0; border:none !important; background:transparent; color:var(--sub); min-height:42px; padding:0 .3rem; }}
.st-key-mode button p {{ font-size:.92rem; }}
.st-key-mode button[aria-checked="true"] {{ background: var(--g) !important; border-radius:10px !important; }}
.st-key-mode button[aria-checked="true"] p {{ color:#fff !important; font-weight:700; }}
.card-h {{ font-size:1.08rem; font-weight:800; margin-bottom:.4rem; }}
.res {{ padding-left:1.2rem; margin-bottom:.5rem; }}
.res li {{ margin:.25rem 0; font-size:.95rem; }}
.verdict {{ background:var(--mint); border:1px solid #CFE5D7; border-radius:10px; padding:.5rem .65rem; font-size:.95rem; line-height:1.45; margin-bottom:.5rem; }}
.res b {{ font-weight:800; }}
.st-key-askbox {{ background:#F4F7F5; border-radius:12px; padding:.75rem .8rem; gap:.4rem; }}
.st-key-askrow {{ flex-wrap:nowrap; }}
.st-key-askrow > div {{ flex:1 1 0; }}
.ask {{ color:var(--sub); font-size:.92rem; padding-bottom:.5rem; }}
.small {{ color:#8A948E; font-size:.78rem; }}
.empty {{ color:var(--sub); font-size:.93rem; line-height:1.6; }}
.st-key-reportrow {{ align-items:center; gap:.3rem; flex-wrap:wrap; }}
.st-key-reportrow span {{ white-space:nowrap; }}
.st-key-reportrow button {{ border:none !important; background:transparent !important; padding:0 !important; min-height:0;
  color:var(--sub) !important; text-decoration: underline; }}
/* ── 챗봇 창 ── */
[role="dialog"] > h2 {{ display:none !important; }}
.stDialog {{ scroll-behavior:smooth; }}
.stDialog [data-testid="stLayoutWrapper"]:has(> .st-key-chatmessages) {{
  height:max(64px, min(360px, calc(var(--chat-vh, 100dvh) - 365px))) !important;
  min-height:0 !important;
  flex:0 1 auto !important;
}}
.stDialog .st-key-chatmessages {{ height:100% !important; min-height:0 !important; }}
.stDialog:has(.chat-started) .st-key-chips {{ display:none !important; }}
.stDialog:has(.chat-started) [data-testid="stLayoutWrapper"]:has(> .st-key-chatmessages) {{
  height:max(64px, min(440px, calc(var(--chat-vh, 100dvh) - 271px))) !important;
  min-height:0 !important;
  flex:0 1 auto !important;
}}
.st-key-chathead {{ align-items:center; flex-wrap:nowrap; gap:.4rem; padding-right:2rem; border-bottom:1px solid var(--line); padding-bottom:.5rem; }}
.chat-head {{ display:flex; align-items:center; gap:.6rem; }}
.chat-head img {{ width:46px; image-rendering:pixelated; }}
.chat-head .nm {{ font-weight:800; font-size:1.12rem; line-height:1.2; }}
.chat-head .on {{ color:var(--sub); font-size:.82rem; }}
.chat-head .on:before {{ content:"●"; color:var(--g); margin-right:.3rem; font-size:.7rem; }}
.st-key-chathead [data-testid="stElementContainer"]:has(.chat-head) {{ flex:1 1 auto; }}
.date {{ text-align:center; margin:.5rem 0 .9rem; }}
.date span {{ background:#F0F2F1; color:var(--sub); border-radius:20px; padding:.3rem .9rem; font-size:.82rem; }}
.row {{ display:flex; gap:.5rem; margin-bottom:.85rem; align-items:flex-start; }}
.row img {{ width:34px; image-rendering:pixelated; }}
.row.me {{ justify-content:flex-end; }}
.msg {{ max-width:80%; }}
.msg .b {{ word-break:keep-all; border-radius:16px; padding:.6rem .85rem; line-height:1.55; white-space:pre-wrap; font-size:.93rem; }}
.bot .b {{ background:var(--mint); }}
.me .b {{ background:var(--g2); color:#fff; }}
.msg .t {{ color:#8A948E; font-size:.72rem; margin-top:.2rem; }}
.me .t {{ text-align:right; }}
.st-key-chips {{ gap:.3rem; align-items:flex-start; }}
.st-key-chips button {{ border-radius:18px !important; background:#fff; padding:.15rem .75rem; min-height:30px; }}
.st-key-chips button p {{ font-size:.82rem; white-space:nowrap; }}
[data-testid="stChatInputTextArea"] {{ font-size:16px !important; }}
.demo {{ color:#8A948E; font-size:.78rem; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; margin-top:.3rem; }}
.st-key-back button, .st-key-more button {{ border:none !important; background:transparent !important; padding:0 .3rem; }}
.st-key-more [data-testid="stPopoverButton"] > div > div[aria-hidden="true"] {{ display:none !important; }}
.st-key-back button p {{ font-size:1.4rem !important; color:#1E2A24; }}
/* ── 폰(좁은 화면): 배치는 그대로, 글자·여백만 줄이기 ── */
@media (max-width: 640px) {{
  /* ── 폰 풀 화면: 위아래 여백 없이 한 화면(100dvh)에 딱 맞춤 ── */
  :root {{ --cam-h: calc(100dvh - 329px); }}
  .block-container {{ padding: .55rem .7rem .55rem; }}
  .stMain, [data-testid="stMain"] {{ overflow-x:hidden; }}
  .st-key-rescol {{ height: var(--cam-h); min-height:180px; overflow-y:auto; }}
  .logo {{ font-size:1rem; }}
  .hello h1 {{ letter-spacing:-.5px; }}
  .st-key-hellorow, .st-key-scanrow {{ gap:.45rem; }}
  .bubble {{ padding:.5rem .7rem; border-radius:12px; font-size:.78rem; line-height:1.45; }}
  .bubble:after {{ right:22px; }}
  .st-key-mascot button {{ width:58px; height:58px; background-size:58px !important; }}
  .tip {{ padding:.55rem .7rem; }}
  .st-key-mode button {{ min-height:36px; }}
  .st-key-mode button p {{ font-size:.74rem; }}
  .card-h {{ font-size:.9rem; }}
  .res {{ padding-left:.9rem; }}
  .res li {{ font-size:.76rem; }}
  .verdict {{ font-size:.76rem; padding:.4rem .5rem; }}
  .ask, .empty {{ font-size:.74rem; }}
  .st-key-askbox {{ padding:.5rem; }}
  .st-key-askrow {{ gap:.3rem; }}
  .st-key-reportrow {{ gap:0 .3rem; }}
  .st-key-camcol [data-testid="stFileUploaderDropzone"] {{ min-height: var(--cam-h); padding:.5rem; }}
  .st-key-chips button p {{ font-size:.74rem; }}
  .st-key-chips button {{ padding:.1rem .6rem; min-height:28px; }}
  .demo {{ font-size:.68rem; }}
  .msg .b {{ font-size:.82rem; }}
  .st-key-askrow button {{ min-height:32px; padding:0 .2rem; }}
  .st-key-askrow button p {{ font-size:.75rem; }}
  .small {{ font-size:.66rem; }}
  .st-key-reportrow span, .st-key-reportrow button p {{ font-size:.72rem !important; }}
  .st-key-rescol [data-testid="stVerticalBlockBorderWrapper"], .st-key-rescol [data-testid="stVerticalBlock"] {{ padding:.2rem; }}
}}
</style>
""", unsafe_allow_html=True)

ss = st.session_state
ss.setdefault("chat", [{"role": "bot", "time": ampm(now()),
                        "text": "안녕하세요! 저는 분리스걸이에요!\n무엇이든 물어보세요.\n헷갈리는 쓰레기 버리는 법을 친절히 알려드릴게요! 🌿"}])
ss.setdefault("chat_focus_token", 0)
ss.setdefault("result", None)
ss.setdefault("img_hash", None)
ss.setdefault("answer", None)
ss.setdefault("result_key", None)
ss.setdefault("live_ack", {"sid": None, "n": 0})


# ───────────── 챗봇 창 (마스코트 누르면 열림) ─────────────
def send(question, file=None):
    t = ampm(now())
    img = file.getvalue() if file else None
    ss.chat.append({"role": "user", "time": t, "text": (question or "") + (" 📎사진" if img else "")})
    with st.spinner("분리스걸이 생각 중..."):
        ans, _ = ai.chat_reply(ss.chat[:-1], question, img, file.type if file else "image/jpeg")
    ss.chat.append({"role": "bot", "time": ampm(now()), "text": ans})


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


@st.dialog("분리스걸", width="medium")
def chat_window():
    head = st.container(key="chathead", horizontal=True)
    with head:
        if st.button("◀", key="back"):
            st.rerun()
        st.markdown(f'<div class="chat-head"><img src="{MASCOT}">'
                    f'<div><div class="nm">분리스걸</div><div class="on">온라인</div></div></div>',
                    unsafe_allow_html=True)
        with st.container(key="more", width="content"), st.popover("⋮"):
            if st.button("대화 지우기"):
                ss.chat = ss.chat[:1]
                st.rerun(scope="fragment")

    # 칩·입력 처리 (먼저 받아두고 메시지 그리기 전에 반영)
    q = st.session_state.pop("_chip", None)
    show_chips = not any(m["role"] == "user" for m in ss.chat)
    box = st.container(height=360, border=False, autoscroll=True, key="chatmessages")
    if show_chips:
        chips = st.container(key="chips")
        for i, (ic, label) in enumerate(CHIPS):
            if chips.button(f"{ic} {label}", key=f"chip{i}"):
                q = label
    inp = st.chat_input("분리스걸에게 질문하기", accept_file=True,
                        file_type=["jpg", "jpeg", "png", "webp"])
    focus_after_send = False
    if inp:
        f = inp.files[0] if inp.files else None
        if inp.text or f:
            q = (inp.text, f)
            focus_after_send = True
    if q:
        with box:
            send(*(q if isinstance(q, tuple) else (q, None)))

    d = now()
    has_chat_started = any(m["role"] == "user" for m in ss.chat)
    date_class = "date chat-started" if has_chat_started else "date"
    html = [f'<div class="{date_class}"><span>{d.year}년 {d.month}월 {d.day}일 {WEEK[d.weekday()]}요일</span></div>']
    for m in ss.chat:
        if m["role"] == "bot":
            html.append(f'<div class="row bot"><img src="{MASCOT}"><div class="msg"><div class="b">{esc(m["text"])}</div>'
                        f'<div class="t">{m["time"]}</div></div></div>')
        else:
            html.append(f'<div class="row me"><div class="msg"><div class="b">{esc(m["text"])}</div>'
                        f'<div class="t">{m["time"]}</div></div></div>')
    box.markdown("".join(html), unsafe_allow_html=True)
    st.html("""
<script>
(() => {
  const stateKey = '__bunriscanChatViewport';
  if (!window[stateKey]) {
    let baseViewportHeight = window.innerHeight;
    const update = (allowKeyboardFallback = false) => {
      const input = document.activeElement;
      const focusInChatInput = input instanceof Element
        && input.matches('[data-testid="stChatInputTextArea"]');
      const isMobile = window.matchMedia('(max-width: 640px), (pointer: coarse)').matches;
      const visualHeight = window.visualViewport
        ? window.visualViewport.height
        : window.innerHeight;
      if (!focusInChatInput) baseViewportHeight = window.innerHeight;
      const visibleHeight = Math.min(window.innerHeight, visualHeight);
      const keyboardOpen = baseViewportHeight - visibleHeight > 80;
      let height = baseViewportHeight;
      if (focusInChatInput && isMobile && keyboardOpen) {
        height = visibleHeight;
      } else if (focusInChatInput && isMobile && allowKeyboardFallback) {
        height = baseViewportHeight - Math.min(280, baseViewportHeight * 0.4);
      }
      document.documentElement.style.setProperty('--chat-vh', `${height}px`);
    };
    const updateAfterInputFocus = () => {
      update();
      window.setTimeout(() => update(true), 350);
    };
    const cancelPendingConversationFocus = () => {
      window.__bunriscanChatFocusGeneration =
        (window.__bunriscanChatFocusGeneration || 0) + 1;
    };
    const cancelConversationFocusOnInputTap = event => {
      const target = event.target instanceof Element ? event.target : null;
      const input = target && target.closest('[data-testid="stChatInputTextArea"]');
      if (input && !input.disabled) cancelPendingConversationFocus();
    };
    window[stateKey] = update;
    document.addEventListener('focusin', event => {
      if (event.target instanceof Element
          && event.target.matches('[data-testid="stChatInputTextArea"]')) {
        cancelPendingConversationFocus();
        updateAfterInputFocus();
      } else {
        update();
      }
    });
    document.addEventListener('input', event => {
      if (event.target instanceof Element
          && event.target.matches('[data-testid="stChatInputTextArea"]')) {
        cancelPendingConversationFocus();
      }
    });
    document.addEventListener('focusout', () => requestAnimationFrame(update));
    if (window.PointerEvent) {
      document.addEventListener('pointerdown', cancelConversationFocusOnInputTap, true);
    } else {
      document.addEventListener('touchstart', cancelConversationFocusOnInputTap,
                                { capture: true, passive: true });
    }
    window.addEventListener('resize', update);
    if (window.visualViewport) window.visualViewport.addEventListener('resize', update);
  }
  window[stateKey]();
})();
</script>
""", unsafe_allow_javascript=True)
    if focus_after_send:
        focus_token = ss.get("chat_focus_token", 0) + 1
        ss["chat_focus_token"] = focus_token
        focus_script = """<script>
(() => {
const focusToken = __FOCUS_TOKEN__;
window.__bunriscanChatFocusGeneration = focusToken;
setTimeout(() => {
  if (window.__bunriscanChatFocusGeneration !== focusToken) return;
  const input = document.querySelector('[data-testid="stChatInputTextArea"]');
  const conversation = document.querySelector('.st-key-chatmessages');
  if (input) input.blur();
  if (conversation) {
    conversation.setAttribute('tabindex', '-1');
    conversation.setAttribute('role', 'region');
    conversation.setAttribute('aria-label', '대화 내용');
    conversation.focus({ preventScroll: true });
    conversation.scrollTo({ top: conversation.scrollHeight, behavior: 'smooth' });
  }
}, 200);
})();
</script>
""".replace("__FOCUS_TOKEN__", str(focus_token))
        st.html(focus_script, unsafe_allow_javascript=True)
    if not ai.ai_ready():
        st.markdown('<div class="demo">데모 모드 · .env에 키를 넣으면 AI가 답해요</div>', unsafe_allow_html=True)


# ───────────── 메인 화면 ─────────────
def set_result(g):
    rule = ai.resolve_rule(g)
    key = (g.get("item_id"), g.get("contamination"), g.get("item_name"))
    if key != ss.result_key:  # 다른 물건/상태로 바뀌었을 때만 되묻기 답 초기화
        ss.answer, ss.result_key = None, key
    ss.result = {"g": g, "rule": rule}


def result_card():
    with st.container(border=True):
        st.markdown('<div class="card-h">🔍 분석 내용</div>', unsafe_allow_html=True)
        r = ss.result
        if not r:
            st.markdown('<div class="empty">카메라에 물건을 비추거나 사진을 올리면<br>품목·상태·버리는 법을 알려드려요.</div>',
                        unsafe_allow_html=True)
        else:
            g, rule = r["g"], r["rule"]
            verdict = rule["verdict"]
            if ss.answer is not None:
                verdict = rule["if_yes"] if ss.answer else rule["if_no"]
            st.markdown(f'<ul class="res"><li><b>품목:</b> {esc(str(g["item_name"]))}</li>'
                        f'<li><b>상태:</b> {esc(str(g["state"]))} (오염도 {g.get("contamination_score", "-")})</li></ul>'
                        f'<div class="verdict"><b>판정:</b> {esc(str(verdict))}</div>', unsafe_allow_html=True)
            if rule.get("question"):
                with st.container(key="askbox"):
                    st.markdown(f'<div class="ask">{esc(rule["question"])}</div>', unsafe_allow_html=True)
                    with st.container(key="askrow", horizontal=True):
                        if st.button("예", key="ans_y", width="stretch"):
                            ss.answer = True
                            st.rerun(scope="fragment")
                        if st.button("아니요", key="ans_n", width="stretch"):
                            ss.answer = False
                            st.rerun(scope="fragment")
            if rule.get("source"):
                st.markdown(f'<div class="small">근거: {esc(rule["source"])}'
                            + (f' · {esc(rule["note"])}' if rule.get("note") else "") + '</div>', unsafe_allow_html=True)
            if g.get("yolo_fallback"):
                st.markdown(f'<div class="small">YOLO 로컬 모델 결과 · {esc(str(g.get("why", "")))}</div>',
                            unsafe_allow_html=True)
            elif g.get("yolo_class"):
                st.markdown(f'<div class="small">YOLO 감지: {esc(str(g["yolo_class"]))} '
                            f'({float(g.get("yolo_confidence", 0)):.0%})</div>', unsafe_allow_html=True)
            if g.get("yolo_error"):
                st.markdown(f'<div class="small">YOLO 분석을 사용하지 못했어요: {esc(str(g["yolo_error"]))}</div>',
                            unsafe_allow_html=True)
            if g.get("demo"):
                st.markdown(f'<div class="small">⚠️ 데모 응답이에요 ({esc(str(g.get("why")))})</div>', unsafe_allow_html=True)

        with st.container(key="reportrow", horizontal=True):
            st.markdown('<span style="color:#5B6660;font-size:.92rem">잘못된 분류인가요?</span>', unsafe_allow_html=True)
            with st.popover("제보하기"):
                txt = st.text_area("어떻게 버려야 맞는지 알려주세요", placeholder="예: 이건 종이가 아니라 코팅 종이예요")
                if st.button("보내기", type="primary"):
                    rec = {"time": now().isoformat(), "text": txt, "result": (ss.result or {}).get("g")}
                    with open(HERE / "reports.jsonl", "a", encoding="utf-8") as f:
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    st.success("제보 고마워요! 규칙 사전 보강에 쓸게요.")


@st.fragment
def scan_area():
    """라이브/사진 + 분석 카드. 이 부분만 다시 그려서 라이브가 끊기지 않아요."""
    mode = st.segmented_control("모드", ["라이브 (실시간 분석)", "사진 (사진 분석)"],
                                default="라이브 (실시간 분석)", required=True,
                                key="mode", label_visibility="collapsed", width="stretch")
    row = st.container(key="scanrow", horizontal=True)
    cam = row.container(key="camcol")
    res = row.container(key="rescol")
    with cam:
        rerun = cam_part(mode)
    with res:
        result_card()
    if rerun:
        st.rerun(scope="fragment")


def cam_part(mode):
    if mode.startswith("라이브"):
        g = (ss.result or {}).get("g")
        label = (f'<b>{esc(str(g["item_name"]))}</b> · {round(float(g.get("confidence", 0)) * 100)}%'
                 if g else "물건을 가운데에 비춰 주세요")
        frame = live_camera(ss.live_ack, label, LIVE_MS)
        if frame and {"sid": frame.get("sid"), "n": frame.get("n")} != ss.live_ack:
            g = ai.analyze_image(base64.b64decode(frame["img"]), "image/jpeg", fast=True)
            set_result(g)
            ss.live_ack = {"sid": frame.get("sid"), "n": frame.get("n")}
            return True
    else:
        shot = st.file_uploader("사진 올리기", label_visibility="collapsed", type=["jpg", "jpeg", "png", "webp"])
        if shot:
            st.image(shot, width="stretch")
            data = shot.getvalue()
            h = hashlib.md5(data).hexdigest()
            if h != ss.img_hash:  # 새 사진일 때만 분석
                with st.spinner("분석 중..."):
                    set_result(ai.analyze_image(data, shot.type or "image/jpeg"))
                ss.img_hash = h
    return False


# 맨 위 영역: 로고(왼쪽 위)와 말풍선(오른쪽 위)은 윗선이 같고, 인사(왼쪽 아래)와 분리스걸(오른쪽 아래)이 같은 줄.
# 분리스걸을 누르면 채팅창
with st.container(key="hellorow", horizontal=True):
    # 한 문장: '안녕하세요!'는 크고 진하게, '오늘은 무엇을 버릴까요?'는 작고 연하게 (사이 간격은 띄어쓰기 한 칸)
    g1, g2, ratio = "안녕하세요!", "오늘은 무엇을 버릴까요?", 0.5
    tot = em_width(g1) + 0.3 + ratio * em_width(g2) + 0.3
    with st.container(key="hellotxt"):
        st.markdown('<div class="logo">♻️ 분리스캔</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="hello"><h1 style="font-size:min(2.3rem, calc(100cqw / {tot:.2f}))">{g1} '
                    f'<span class="sub">{g2}</span></h1></div>', unsafe_allow_html=True)
    with st.container(key="mascotcol"):
        st.markdown('<div class="bubble">헷갈리는 쓰레기가 있나요?<br>저를 누르면 채팅창이 열려요! 💬</div>',
                    unsafe_allow_html=True)
        if st.button("분리스걸과 대화하기", key="mascot"):
            chat_window()

tip = TIPS[now().toordinal() % len(TIPS)]  # 하루에 하나씩 바뀜
tip_line = f"💡 한줄 상식: {tip}"
st.markdown(f'<div class="tipbox"><div class="tip" style="{fit(tip_line, 0.98, 30)}">💡 <b>한줄 상식:</b> {tip}</div></div>',
            unsafe_allow_html=True)

with st.container(border=True):
    scan_area()
