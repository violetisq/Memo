"""할일 관리 앱 (Streamlit 버전)

웹(HTML) 버전을 Streamlit으로 포팅한 것.
- 추가 / 수정 / 삭제 / 완료 체크
- 카테고리 분류 (업무 / 개인 / 공부 / 덕질)
- 현재 필터 범위 기준 진행률
- tasks.json 파일에 저장 → 새로고침/재시작 후에도 데이터 유지
"""

import json
import uuid
from datetime import datetime
from html import escape
from pathlib import Path

import streamlit as st

# ============================================================
# 설정
# ============================================================
TASKS_FILE = Path(__file__).parent / "tasks.json"

CATEGORY_LABELS = {"work": "업무", "personal": "개인", "study": "공부", "fandom": "덕질"}
VALID_CATEGORIES = list(CATEGORY_LABELS.keys())

# 카테고리별 (글자색, 배경색) — 웹 버전과 동일 팔레트
CATEGORY_COLORS = {
    "work": ("#2563eb", "#e9f0ff"),
    "personal": ("#0d9f6e", "#e3f7ef"),
    "study": ("#c2810b", "#fbf1dc"),
    "fandom": ("#db2777", "#fdeaf3"),
}

ACCENT = "#06b6c4"  # 청량한 포인트 컬러

# ============================================================
# 데이터 계층 (tasks.json 파일 기반 영속)
# ============================================================
def _new_id() -> str:
    return uuid.uuid4().hex


def _sanitize(item):
    """항목 1건을 안전한 형태로 정규화. 내용이 없으면 None(=버림)."""
    if not isinstance(item, dict):
        return None
    text = item.get("text")
    text = text.strip() if isinstance(text, str) else ""
    if not text:
        return None
    category = item.get("category")
    if category not in VALID_CATEGORIES:
        category = "personal"
    tid = item.get("id")
    tid = str(tid) if isinstance(tid, (str, int)) else _new_id()
    created = item.get("createdAt")
    created = created if isinstance(created, str) else datetime.now().isoformat()
    return {
        "id": tid,
        "text": text,
        "category": category,
        "completed": item.get("completed") is True,
        "createdAt": created,
    }


def load_tasks():
    """파일에서 불러오기. 없거나 손상됐으면 안전하게 정리해서 반환."""
    if not TASKS_FILE.exists():
        return []
    try:
        data = json.loads(TASKS_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []
    if not isinstance(data, list):
        return []
    seen, out = set(), []
    for item in data:
        task = _sanitize(item)
        if not task:
            continue
        while task["id"] in seen:  # id 중복 방지
            task["id"] = _new_id()
        seen.add(task["id"])
        out.append(task)
    return out


def save_tasks(tasks):
    try:
        TASKS_FILE.write_text(
            json.dumps(tasks, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except OSError as exc:
        st.warning(f"저장에 실패했어요: {exc}")


# ---- 변경 동작 (항상 최신 파일을 읽어 수정 후 다시 저장) ----
def add_task(text, category) -> bool:
    text = text.strip()
    if not text:
        return False
    tasks = load_tasks()
    tasks.append({
        "id": _new_id(),
        "text": text,
        "category": category,
        "completed": False,
        "createdAt": datetime.now().isoformat(),
    })
    save_tasks(tasks)
    return True


def set_completed(tid, value):
    tasks = load_tasks()
    for task in tasks:
        if task["id"] == tid:
            task["completed"] = bool(value)
            break
    save_tasks(tasks)


def delete_task(tid):
    save_tasks([t for t in load_tasks() if t["id"] != tid])


def update_task(tid, text, category) -> bool:
    text = text.strip()
    if not text:
        return False
    tasks = load_tasks()
    for task in tasks:
        if task["id"] == tid:
            task["text"] = text
            task["category"] = category
            break
    save_tasks(tasks)
    return True


# ============================================================
# UI 헬퍼
# ============================================================
def badge_html(category) -> str:
    fg, bg = CATEGORY_COLORS[category]
    label = CATEGORY_LABELS[category]
    return (
        f'<span style="background:{bg};color:{fg};padding:3px 10px;'
        f'border-radius:999px;font-size:12px;font-weight:700;">{label}</span>'
    )


@st.dialog("할 일 삭제")
def confirm_delete(task):
    st.write(f"**{task['text']}**\n\n이 할 일을 삭제할까요?")
    col_del, col_cancel = st.columns(2)
    if col_del.button("삭제", type="primary", use_container_width=True):
        delete_task(task["id"])
        st.rerun()
    if col_cancel.button("취소", use_container_width=True):
        st.rerun()


def render_task_row(task):
    tid = task["id"]

    # ----- 수정 모드 -----
    if st.session_state.get("editing_id") == tid:
        col_text, col_cat, col_btns = st.columns([0.5, 0.24, 0.26])
        col_text.text_input(
            "수정", key=f"edit_text_{tid}", label_visibility="collapsed"
        )
        col_cat.selectbox(
            "카테고리",
            options=VALID_CATEGORIES,
            format_func=lambda c: CATEGORY_LABELS[c],
            key=f"edit_cat_{tid}",
            label_visibility="collapsed",
        )
        col_save, col_cancel = col_btns.columns(2)
        if col_save.button("저장", key=f"save_{tid}", type="primary", use_container_width=True):
            ok = update_task(
                tid,
                st.session_state[f"edit_text_{tid}"],
                st.session_state[f"edit_cat_{tid}"],
            )
            if ok:
                st.session_state.editing_id = None
                st.rerun()
            else:
                st.toast("내용을 입력해 주세요.")
        if col_cancel.button("취소", key=f"cancel_{tid}", use_container_width=True):
            st.session_state.editing_id = None
            st.rerun()
        return

    # ----- 보기 모드 -----
    col_chk, col_text, col_badge, col_edit, col_del = st.columns(
        [0.08, 0.54, 0.16, 0.11, 0.11], vertical_alignment="center"
    )

    col_chk.checkbox(
        "완료",
        value=task["completed"],
        key=f"chk_{tid}",
        on_change=set_completed,
        args=(tid, f"chk_{tid}"),
        label_visibility="collapsed",
    )

    safe_text = escape(task["text"])
    if task["completed"]:
        col_text.markdown(
            f"<span style='text-decoration:line-through;color:#9aa4a9;'>{safe_text}</span>",
            unsafe_allow_html=True,
        )
    else:
        col_text.markdown(safe_text)

    col_badge.markdown(badge_html(task["category"]), unsafe_allow_html=True)

    if col_edit.button("수정", key=f"edit_{tid}", use_container_width=True):
        # 수정 위젯 값을 미리 채워 둠 (위젯 생성 전이라 설정 가능)
        st.session_state.editing_id = tid
        st.session_state[f"edit_text_{tid}"] = task["text"]
        st.session_state[f"edit_cat_{tid}"] = task["category"]
        st.rerun()

    if col_del.button("삭제", key=f"del_{tid}", use_container_width=True):
        confirm_delete(task)


# ============================================================
# 페이지
# ============================================================
st.set_page_config(page_title="할일 관리", page_icon="✅", layout="centered")

# 진행 바 색상만 가볍게 포인트 컬러로
st.markdown(
    f"""
    <style>
      div[data-testid="stProgress"] div[role="progressbar"] > div {{
          background-color: {ACCENT};
      }}
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("할일 관리")

if "editing_id" not in st.session_state:
    st.session_state.editing_id = None

tasks = load_tasks()

# ----- 필터 -----
filter_options = ["all"] + VALID_CATEGORIES
filter_labels = {"all": "전체", **CATEGORY_LABELS}
selected = st.segmented_control(
    "필터",
    options=filter_options,
    format_func=lambda o: filter_labels[o],
    default="all",
    key="filter",
    label_visibility="collapsed",
)
current_filter = selected or "all"

# ----- 진행률 (현재 필터 범위 기준) -----
visible = tasks if current_filter == "all" else [
    t for t in tasks if t["category"] == current_filter
]
total = len(visible)
done = sum(1 for t in visible if t["completed"])
pct = 0 if total == 0 else round(done / total * 100)
st.progress(pct / 100, text=f"진행률 {pct}% ({done}/{total})")

# ----- 추가 영역 -----
with st.form("add_form", clear_on_submit=True):
    col_in, col_cat, col_btn = st.columns([0.6, 0.22, 0.18], vertical_alignment="bottom")
    new_text = col_in.text_input(
        "할 일", placeholder="할 일을 입력하세요", label_visibility="collapsed"
    )
    new_cat = col_cat.selectbox(
        "카테고리",
        options=VALID_CATEGORIES,
        index=VALID_CATEGORIES.index("personal"),  # 기본값: 개인
        format_func=lambda c: CATEGORY_LABELS[c],
        label_visibility="collapsed",
    )
    submitted = col_btn.form_submit_button("추가", type="primary", use_container_width=True)
    if submitted:
        if add_task(new_text, new_cat):
            st.rerun()
        else:
            st.toast("내용을 입력해 주세요.")

st.divider()

# ----- 목록 -----
if not visible:
    st.caption("아직 등록된 할 일이 없어요.")
else:
    for task in visible:
        render_task_row(task)

st.caption(f"데이터는 `{TASKS_FILE.name}` 에 저장돼요. 새로고침해도 유지됩니다.")
