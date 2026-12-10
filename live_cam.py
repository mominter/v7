# 라이브 카메라 컴포넌트 (st.components.v2)
# 브라우저에서 카메라를 켜고, 몇 초마다 한 프레임을 파이썬으로 보내요.
# 파이썬이 분석을 끝내고 ack(받은 번호)를 돌려주면 다음 프레임을 보내요 → 분석이 밀리지 않음.
# 주의: 휴대폰 브라우저는 https 주소(또는 localhost)에서만 카메라를 열 수 있어요.
import streamlit as st

CSS = """
.wrap { position:relative; width:100%; aspect-ratio:3/4; border-radius:18px; overflow:hidden; background:#1E2A24; }
video { width:100%; height:100%; object-fit:cover; display:block; }
.badge { position:absolute; top:14px; right:14px; background:#1F8A5B; color:#fff; font:700 13px sans-serif;
  padding:4px 10px; border-radius:8px; }
.badge.busy { background:#E0A83B; }
.c { position:absolute; width:34px; height:34px; border:3px solid rgba(255,255,255,.9); }
.tl { top:14px; left:14px; border-right:none; border-bottom:none; border-radius:10px 0 0 0; }
.tr { top:14px; right:14px; border-left:none; border-bottom:none; border-radius:0 10px 0 0; opacity:0; }
.bl { bottom:14px; left:14px; border-right:none; border-top:none; border-radius:0 0 0 10px; }
.br { bottom:14px; right:14px; border-left:none; border-top:none; border-radius:0 0 10px 0; }
.aim { position:absolute; left:50%; top:46%; width:70px; height:70px; transform:translate(-50%,-50%);
  border:2px solid rgba(255,255,255,.85); border-radius:50%; }
.aim:before, .aim:after { content:""; position:absolute; background:rgba(255,255,255,.85); }
.aim:before { left:50%; top:-14px; bottom:-14px; width:2px; transform:translateX(-50%); }
.aim:after { top:50%; left:-14px; right:-14px; height:2px; transform:translateY(-50%); }
.label { position:absolute; left:0; right:0; margin:0 auto; width:max-content; bottom:22px; max-width:88%; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;
  background:rgba(255,255,255,.92); color:#1E2A24; font:600 15px sans-serif; padding:8px 14px;
  border-radius:14px; text-align:center; word-break:keep-all; line-height:1.35; box-shadow:0 2px 8px rgba(0,0,0,.15); }
.label b { color:#1F8A5B; }
@media (max-width:640px) { .wrap { aspect-ratio:auto; height:var(--cam-h, 420px); min-height:180px; } .label { font-size:10.5px; padding:5px 9px; bottom:12px; border-radius:10px; white-space:normal; } .badge { font-size:10px; padding:3px 7px; top:8px; right:8px; }
  .c { width:20px; height:20px; border-width:2px; } .tl{top:8px;left:8px} .bl{bottom:8px;left:8px} .br{bottom:8px;right:8px}
  .aim { width:40px; height:40px; } .msg { font-size:12px !important; padding:12px !important; } }
.msg { position:absolute; inset:0; display:flex; flex-direction:column; align-items:center; justify-content:center; text-align:center;
  padding:24px; color:#fff; font:500 15px/1.6 sans-serif; word-break:keep-all; background:#1E2A24; }
.msg b { font-size:1.15em; margin-bottom:.4em; }
.msg small { opacity:.8; font-size:.85em; }
.wrap.err .aim, .wrap.err .label, .wrap.err .c { display:none; }
.wrap.err .badge { background:#8A948E; }
"""

JS = """
export default function(component) {
  const { data, setTriggerValue, parentElement } = component;
  const root = parentElement;
  let s = root.__live;
  if (!s) {
    s = root.__live = { sid: Math.random().toString(36).slice(2), n: 0, waiting: false, lastSent: 0 };
    const wrap = document.createElement('div');
    wrap.className = 'wrap';
    wrap.innerHTML = '<video playsinline muted autoplay></video><span class="badge">● LIVE</span>' +
      '<i class="c tl"></i><i class="c bl"></i><i class="c br"></i><div class="aim"></div>' +
      '<div class="label">물건을 가운데에 비춰 주세요</div><div class="msg">카메라를 켜는 중...</div>';
    root.appendChild(wrap);
    s.video = wrap.querySelector('video');
    s.label = wrap.querySelector('.label');
    s.badge = wrap.querySelector('.badge');
    s.msg = wrap.querySelector('.msg');
    s.canvas = document.createElement('canvas');
    s.tick = () => {
      const now = Date.now();
      if (s.waiting && now - s.lastSent < 30000) return;      // 분석 끝날 때까지 대기(30초 넘으면 다시 보냄)
      if (now - s.lastSent < s.interval) return;
      const v = s.video;
      if (!v || v.readyState < 2 || !v.videoWidth) return;
      const scale = Math.min(1, 512 / Math.max(v.videoWidth, v.videoHeight));
      s.canvas.width = Math.round(v.videoWidth * scale);
      s.canvas.height = Math.round(v.videoHeight * scale);
      s.canvas.getContext('2d').drawImage(v, 0, 0, s.canvas.width, s.canvas.height);
      const img = s.canvas.toDataURL('image/jpeg', 0.7).split(',')[1];
      s.n += 1; s.waiting = true; s.lastSent = now;
      s.badge.classList.add('busy'); s.badge.textContent = '● 분석 중';
      s.send('frame', { sid: s.sid, n: s.n, img: img });
    };
    const fail = (title, hint) => {
      wrap.classList.add('err'); s.badge.textContent = '● OFF';
      s.msg.innerHTML = '<b>📷 ' + title + '</b><span>' + hint + '</span><small>사진 탭으로도 분석할 수 있어요</small>';
    };
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      fail('카메라를 열 수 없어요', 'https 주소에서만 카메라가 켜져요');
    } else {
      navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' },
                                                     width: { ideal: 720 }, height: { ideal: 960 } }, audio: false })
        .then(stream => { s.stream = stream; s.video.srcObject = stream; s.msg.style.display = 'none';
                          s.timer = setInterval(s.tick, 250); })
        .catch(e => {
          if (e.name === 'NotFoundError' || e.name === 'OverconstrainedError') fail('카메라를 찾을 수 없어요', '카메라가 연결돼 있는지 확인해 주세요');
          else if (e.name === 'NotAllowedError') fail('카메라 권한이 꺼져 있어요', '주소창의 카메라 아이콘에서 허용해 주세요');
          else if (e.name === 'NotReadableError') fail('카메라를 쓰는 중이에요', '다른 앱의 카메라를 끄고 새로고침해 주세요');
          else fail('카메라를 열 수 없어요', '새로고침 후 다시 시도해 주세요');
        });
    }
  }
  clearTimeout(s.stopTimer);
  s.send = setTriggerValue;
  s.interval = (data && data.interval) || 3000;
  const ack = data && data.ack;
  if (ack && ack.sid === s.sid && ack.n >= s.n && s.waiting) {
    s.waiting = false;
    s.badge.classList.remove('busy'); s.badge.textContent = '● LIVE';
  }
  if (data && data.label) s.label.innerHTML = data.label;
  return () => {   // 화면에서 빠질 때 카메라 끄기 (다시 그려지는 경우를 위해 조금 기다림)
    s.stopTimer = setTimeout(() => {
      clearInterval(s.timer);
      if (s.stream) s.stream.getTracks().forEach(t => t.stop());
      root.__live = null;
    }, 800);
  };
}
"""

_live = st.components.v2.component("bunriscan_live_cam", css=CSS, js=JS)


def live_camera(ack, label_html, interval_ms=3000, key="live_cam"):
    """ack: {"sid", "n"} 마지막으로 분석한 프레임. label_html은 이스케이프된 HTML만.
    반환: 새 프레임이 왔으면 {'sid','n','img'(base64 jpeg)}, 아니면 None"""
    res = _live(key=key, data={"ack": ack, "label": label_html, "interval": interval_ms},
                on_frame_change=lambda: None)
    return getattr(res, "frame", None)
