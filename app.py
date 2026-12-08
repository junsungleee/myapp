"""해외채권 월간실적 보고 — Streamlit 화면.

계산은 core/ 에 두고, 이 파일에는 화면만 둔다.
"""

from __future__ import annotations

import html
import math
from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import config
import db
from core.ai_suggest import make_client, suggest_new_institutions
from core.classify import CATEGORIES, find_new_institutions
from core.compare import (
    KIND_MONTH,
    KIND_PICK_YEAR,
    NO_DATA_TEXT,
    available_kinds,
    comment_lines,
    comparable_years,
    compare,
    yearly_monthly_totals,
)
from core.compare import KINDS as COMPARE_KINDS
from core.compare import TOTAL as COMPARE_TOTAL
from core.duplicates import apply_exclusions, default_excluded, find_duplicate_groups
from core.export import export_filename, to_excel_bytes
from core.word_report import build_word_report, month_summary, report_filename, top_institutions
from core.loader import LoadError, is_xlsx, load_daily_file
from core.report import AMOUNT_COLS, ROW_INSTITUTION, ROW_TYPE, build_report, validate, visible_table

APP_TITLE = "해외채권 월간실적 보고"
TAB_UPLOAD = "① 업로드·검토"
TAB_REPORT = "② 월간보고"
TAB_COMPARE = "③ 실적 비교"
TABS = [TAB_UPLOAD, TAB_REPORT, TAB_COMPARE]

NAVY = "#1F3864"
CATEGORY_LIST = list(CATEGORIES)

st.set_page_config(page_title=APP_TITLE, layout="wide")

st.markdown(
    f"""
    <style>
    h1 {{ color: {NAVY}; font-weight: 700; font-size: 1.9rem !important; }}
    h3 {{ color: {NAVY}; font-size: 1.15rem !important; margin-top: 0.4rem; }}
    .stTabs [data-baseweb="tab"] p {{ font-size: 1rem; font-weight: 600; }}
    .empty-msg {{ text-align: center; color: #595959; padding: 5rem 0; font-size: 1.05rem; }}
    .badge {{ display: inline-block; padding: 0.3rem 0.9rem; border-radius: 4px;
              color: #FFFFFF; font-weight: 700; }}
    .badge-ok {{ background: #2E7D32; }}
    .badge-ng {{ background: #C62828; }}
    .comment-box {{ border-left: 4px solid {NAVY}; background: #F4F6FA; padding: 0.7rem 1rem; margin: 0.4rem 0 0.8rem; line-height: 1.7; }}
    .base-label {{ font-size: 1.1rem; font-weight: 700; color: {NAVY}; padding-top: 0.4rem; }}
    .hdr {{ font-weight: 700; color: #404040; border-bottom: 1px solid #BFBFBF; padding-bottom: 0.3rem; }}
    [data-testid="stMetricValue"] {{ font-size: 1.6rem; }}
    .saved {{ color: #2E7D32; font-weight: 700; }}
    .done {{ color: #2E7D32; font-weight: 700; }}
    hr.row-sep {{ margin: 0; border: none; border-top: 1px solid #E0E0E0; }}
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------- 상태 ----------

STATE_DEFAULTS = {
    "file_key": None,  # 지금 읽은 파일 (이름, 크기)
    "loaded": None,  # LoadResult
    "load_error": None,
    "dup_groups": [],
    "excluded": set(),  # 확정된 제외 줄번호
    "dup_confirmed": False,
    "suggestions": [],  # 새 기관 제안 (업로드 시 1번 계산)
    "new_saved": {},  # 기관명 -> 저장한 성격
    "review_done": False,
    "base_month": None,  # "YYYY-MM"
    "compare_kind": KIND_MONTH,  # ③ 처음에는 [전월 대비]
    "compare_year": None,  # ③ [연도 선택 비교]에서 고른 연도
    "trend_years": None,  # ③ 연도별 추이에서 색으로 볼 연도
    "trend_colors": {},  # ③ 연도 → 선 색 (선택을 바꿔도 남은 연도 색 유지)
    "word_report": None,  # ③ [보고서 생성] 결과: (만든 조건, .docx 바이트)
}


def reset_state() -> None:
    for key, value in STATE_DEFAULTS.items():
        st.session_state[key] = value.copy() if isinstance(value, (set, dict, list)) else value
    for key in list(st.session_state.keys()):
        if key.startswith(("dup_group_", "new_cat_")):
            del st.session_state[key]


def init_state() -> None:
    if "file_key" not in st.session_state:
        reset_state()


def month_options() -> list[str]:
    data = st.session_state.loaded.data
    return sorted(data["일자"].dt.strftime("%Y-%m").unique())


def file_key(uploaded) -> tuple:
    """같은 이름·크기라도 다시 올린 파일은 새 파일로 본다."""
    return (uploaded.name, uploaded.size, getattr(uploaded, "file_id", None))


def process_upload(uploaded) -> None:
    """새 파일: F1 읽기 → F2 중복 묶기 → F3·F4 새 기관 제안."""
    reset_state()
    st.session_state.file_key = file_key(uploaded)
    try:
        _process_upload(uploaded)
    except LoadError as exc:
        reset_state()
        st.session_state.file_key = file_key(uploaded)
        st.session_state.load_error = str(exc)
    except Exception:  # 예상하지 못한 오류 (DB 잠김 등) — 화면에는 안내 문구만
        reset_state()
        st.session_state.file_key = file_key(uploaded)
        st.session_state.load_error = "파일을 처리하는 중 오류가 발생했습니다. 파일을 다시 올려주세요"


def _process_upload(uploaded) -> None:
    loaded = load_daily_file(uploaded, uploaded.name)

    st.session_state.loaded = loaded
    groups = find_duplicate_groups(loaded.data)
    st.session_state.dup_groups = groups
    st.session_state.excluded = default_excluded(groups)
    st.session_state.dup_confirmed = not groups  # 중복이 없으면 확인할 것 없음
    st.session_state.base_month = month_options()[-1]

    known = db.get_all_institutions()
    new_names = find_new_institutions(loaded.data["기관명"], known)
    if new_names:
        with st.spinner("새 기관의 성격을 제안하는 중입니다..."):
            client = make_client(config.get_api_key())
            st.session_state.suggestions = suggest_new_institutions(new_names, known, client, config.get_model())


def base_year_month() -> tuple[int, int]:
    year, month = st.session_state.base_month.split("-")
    return int(year), int(month)


def reviewed_data() -> pd.DataFrame:
    """중복 제외 후 데이터."""
    return apply_exclusions(st.session_state.loaded.data, st.session_state.excluded)


def finish_review() -> None:
    st.session_state.review_done = True
    st.session_state.main_tab = TAB_REPORT


# ---------- 공통 ----------

def fmt_amount(value) -> str:
    """금액 표시: 천 단위 쉼표만 붙이고 반올림하지 않는다. 값이 없으면 빈칸."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return f"{value:,}"


def empty_message(text: str) -> None:
    st.markdown(f'<div class="empty-msg">{text}</div>', unsafe_allow_html=True)


def guard_tab() -> bool:
    """②③ 탭에 들어갈 수 있는 상태인지 확인하고, 아니면 안내 문구를 보인다."""
    if st.session_state.loaded is None:
        empty_message("먼저 ① 업로드·검토에서 일별 파일을 올려주세요")
        return False
    if not st.session_state.review_done:
        empty_message("① 탭에서 중복·새 기관 확인을 마쳐주세요")
        return False
    return True


# ---------- ① 업로드·검토 ----------

def render_upload_tab() -> None:
    uploaded = st.file_uploader("일별 실적 파일", key="upload_file")
    st.caption(".xlsx, 필수 열: 일자·기관명·수익·채권명")

    if uploaded is None:
        if st.session_state.file_key is not None:
            reset_state()
        return
    if not is_xlsx(uploaded.name):
        st.error("엑셀(.xlsx) 파일만 올릴 수 있습니다")
        return
    if st.session_state.file_key != file_key(uploaded):
        process_upload(uploaded)

    if st.session_state.load_error:
        st.error(st.session_state.load_error)
        return

    render_read_summary()
    st.divider()
    render_base_month()
    st.divider()
    render_duplicates()
    st.divider()
    render_new_institutions()
    st.divider()
    render_review_button()


def render_read_summary() -> None:
    loaded = st.session_state.loaded
    st.subheader("읽기 결과")
    start, end = loaded.period
    cols = st.columns([1, 2, 1, 1])
    cols[0].metric("총 줄 수", f"{loaded.total_rows:,}")
    cols[1].metric("기간", f"{start:%Y-%m-%d} ~ {end:%Y-%m-%d}")
    cols[2].metric("기관 수", f"{loaded.institution_count:,}")
    cols[3].metric("읽지 못한 줄 수", f"{len(loaded.bad_rows):,}")
    if loaded.bad_rows:
        numbers = ", ".join(str(n) for n in loaded.bad_rows)
        st.warning(f"읽지 못한 줄이 있습니다 (집계에서 제외): {numbers}번 줄")


def render_base_month() -> None:
    st.selectbox(
        "기준월",
        month_options(),
        key="base_month",
        format_func=lambda v: f"{v[:4]}년 {v[5:]}월",
    )


def render_duplicates() -> None:
    groups = st.session_state.dup_groups
    if not groups:
        st.subheader("중복 의심")
        st.write("중복 의심 줄이 없습니다")
        return

    confirmed = st.session_state.dup_confirmed
    title = f"중복 의심 {len(groups)}묶음"
    st.subheader(title + (" — 처리 완료" if confirmed else ""))

    excluded_now: set[int] = set()
    for i, group in enumerate(groups):
        if i > 0:
            st.markdown('<hr style="margin:0.3rem 0;border-top:1px solid #BFBFBF;">', unsafe_allow_html=True)
        view = pd.DataFrame(
            {
                "제외": [int(n) in st.session_state.excluded for n in group["줄번호"]],
                "일자": group["일자"].dt.strftime("%Y-%m-%d"),
                "기관명": group["기관명"],
                "채권명": group["채권명"],
                "수익": group["수익"].map(fmt_amount),
            }
        )
        edited = st.data_editor(
            view,
            key=f"dup_group_{i}",
            hide_index=True,
            width="stretch",
            disabled=True if confirmed else ["일자", "기관명", "채권명", "수익"],
            column_config={
                "제외": st.column_config.CheckboxColumn("제외", width="small"),
                "수익": st.column_config.TextColumn("수익", alignment="right"),
            },
        )
        for row_no, checked in zip(group["줄번호"], edited["제외"]):
            if checked:
                excluded_now.add(int(row_no))

    if confirmed:
        st.markdown(
            f'<span class="done">처리 완료</span> — 제외한 줄 {len(st.session_state.excluded)}개',
            unsafe_allow_html=True,
        )
    elif st.button("중복 처리 확인", type="primary"):
        st.session_state.excluded = excluded_now
        st.session_state.dup_confirmed = True
        st.rerun()


def render_new_institutions() -> None:
    suggestions = st.session_state.suggestions
    st.subheader("새 기관")
    if not suggestions:
        st.write("새 기관이 없습니다")
        return

    widths = [2.2, 1.2, 3.6, 1.6, 1]
    header = st.columns(widths)
    for col, label in zip(header, ["기관명", "제안 성격", "제안 근거", "성격 변경", "확인"]):
        col.markdown(f'<div class="hdr">{label}</div>', unsafe_allow_html=True)

    saved: dict = st.session_state.new_saved
    for i, s in enumerate(suggestions):
        if i > 0:  # 줄 구분선 (좁은 화면에서 칸이 세로로 쌓여도 기관별로 구분되게)
            st.markdown('<hr class="row-sep">', unsafe_allow_html=True)
        cols = st.columns(widths, vertical_alignment="center")
        cols[0].write(s.name)
        cols[1].write(s.category)
        if s.ai_failed:
            cols[2].markdown(f":red[{s.basis}]")
        else:
            cols[2].write(s.basis)
        choice = cols[3].selectbox(
            "성격 변경",
            CATEGORY_LIST,
            index=CATEGORY_LIST.index(s.category),
            key=f"new_cat_{i}",
            label_visibility="collapsed",
            disabled=s.name in saved,
        )
        if s.name in saved:
            cols[4].markdown('<span class="saved">저장됨</span>', unsafe_allow_html=True)
        elif cols[4].button("확인", key=f"new_ok_{i}"):
            save_institutions([(s.name, choice)])
            st.rerun()

    remaining = [(i, s) for i, s in enumerate(suggestions) if s.name not in saved]
    if remaining and st.button("모두 확인", type="primary"):
        save_institutions([(s.name, st.session_state[f"new_cat_{i}"]) for i, s in remaining])
        st.rerun()


def save_institutions(items: list[tuple[str, str]]) -> None:
    """사용자가 확인한 기관만 기관 목록(DB)에 저장한다."""
    try:
        db.save_institutions(items)
    except Exception as exc:  # DB 잠김 등
        st.error(f"기관 목록 저장에 실패했습니다: {exc}")
        return
    for name, category in items:
        st.session_state.new_saved[name] = category


def new_institutions_done() -> bool:
    return all(s.name in st.session_state.new_saved for s in st.session_state.suggestions)


def render_review_button() -> None:
    ready = st.session_state.dup_confirmed and new_institutions_done()
    left, right = st.columns([5, 1])
    if not ready:
        left.caption("중복 처리 확인과 새 기관 확인을 모두 마치면 [검토 완료]를 누를 수 있습니다.")
    right.button("검토 완료", type="primary", disabled=not ready, width="stretch", on_click=finish_review)


# ---------- ② 월간보고 ----------

def render_report_tab() -> None:
    if not guard_tab():
        return
    year, month = base_year_month()
    data = reviewed_data()
    try:
        known = db.get_all_institutions()
    except Exception:
        st.error("기관 목록(DB)을 읽을 수 없습니다. 앱을 다시 실행해주세요")
        return
    report = build_report(data, known, year, month)
    check = validate(data, report, year, month)

    left, right = st.columns([5, 1], vertical_alignment="center")
    left.markdown(f'<div class="base-label">기준: {year}년 {month:02d}월</div>', unsafe_allow_html=True)
    right.download_button(
        "엑셀 다운로드",
        data=to_excel_bytes(report, year, month, compare_sheet_items(data, known, year, month)),
        file_name=export_filename(year, month),
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
        width="stretch",
    )

    if check.passed:
        st.markdown('<span class="badge badge-ok">검증 통과</span>', unsafe_allow_html=True)
        st.caption(
            f"원본 합계 {fmt_amount(check.source_total)} = 보고표 합계 {fmt_amount(check.report_total)}, "
            f"원본 기관 수 {check.source_count} = 보고표 기관 줄 수 {check.report_count}"
        )
    else:
        st.markdown('<span class="badge badge-ng">확인 필요</span>', unsafe_allow_html=True)
        with st.expander("불일치 내용", expanded=True):
            st.write(f"원본 합계: {fmt_amount(check.source_total)} / 보고표 합계: {fmt_amount(check.report_total)}")
            st.write(f"차이 금액: {fmt_amount(check.difference)}")
            st.write(f"원본 기관 수: {check.source_count} / 보고표 기관 줄 수: {check.report_count}")
            if check.missing_names:
                st.write("보고표에 없는 기관: " + ", ".join(check.missing_names))

    st.subheader("보고표 미리보기")
    render_report_table(report)


def render_report_table(report: pd.DataFrame) -> None:
    is_summary = (report[ROW_TYPE] != ROW_INSTITUTION).tolist()
    table = visible_table(report).reset_index(drop=True).copy()
    # 빈칸이 "None"으로 보이지 않도록 금액은 표시용 글자로 바꾼다 (값은 그대로, 쉼표만 붙임).
    for col in AMOUNT_COLS:
        table[col] = table[col].map(fmt_amount)

    def row_style(row: pd.Series) -> list[str]:
        if is_summary[row.name]:
            return ["background-color: #E7E6E6; font-weight: 700"] * len(row)
        return [""] * len(row)

    styler = table.style.apply(row_style, axis=1)
    column_config = {"기관명": st.column_config.TextColumn("기관명", pinned=True, width="medium")}
    for col in AMOUNT_COLS:
        column_config[col] = st.column_config.TextColumn(col, alignment="right")
    st.dataframe(
        styler,
        hide_index=True,
        width="stretch",
        height=min(38 + 35 * len(table), 700),
        column_config=column_config,
    )


# ---------- ③ 실적 비교 ----------

def select_compare_kind(kind: str) -> None:
    st.session_state.compare_kind = kind


def pick_year_target(data, year: int, month: int) -> int | None:
    """③에서 고른 비교 연도. 아직 고르지 않았거나 목록에 없으면 가장 최근 연도."""
    years = comparable_years(data, year, month)
    chosen = st.session_state.get("compare_year")
    return chosen if chosen in years else (years[0] if years else None)


def compare_sheet_items(data, known, year: int, month: int) -> list[tuple]:
    """엑셀 "실적 비교" 시트용: (비교 종류, 결과, 코멘트) 목록."""
    target = pick_year_target(data, year, month)
    items = []
    for kind in COMPARE_KINDS:
        target_year = target if kind == KIND_PICK_YEAR else None
        result = compare(data, known, year, month, kind, target_year=target_year)
        lines = None if result is None else comment_lines(data, known, year, month, kind, target_year)
        items.append((kind, result, lines))
    return items


def render_compare_tab() -> None:
    if not guard_tab():
        return
    year, month = base_year_month()
    data = reviewed_data()
    try:
        known = db.get_all_institutions()
    except Exception:
        st.error("기관 목록(DB)을 읽을 수 없습니다. 앱을 다시 실행해주세요")
        return

    available = available_kinds(data, year, month)
    selected = st.session_state.compare_kind
    years = comparable_years(data, year, month)
    # 기준월을 바꿔 고른 연도가 목록에서 빠졌으면 가장 최근 연도로
    st.session_state.compare_year = pick_year_target(data, year, month)

    cols = st.columns([1, 1, 1, 1.2, 1, 0.8], vertical_alignment="center")
    for col, kind in zip(cols, COMPARE_KINDS):
        col.button(
            kind,
            key=f"compare_{kind}",
            type="primary" if kind == selected else "secondary",
            disabled=not available[kind],
            width="stretch",
            on_click=select_compare_kind,
            args=(kind,),
        )
    cols[len(COMPARE_KINDS)].selectbox(
        "비교 연도",
        years,
        key="compare_year",
        format_func=lambda y: f"{y}년",
        label_visibility="collapsed",
        disabled=not years,
        placeholder="비교 연도",
        on_change=select_compare_kind,  # 연도를 고르면 [연도 선택 비교]로 바뀐다
        args=(KIND_PICK_YEAR,),
    )
    for kind in COMPARE_KINDS:
        if not available[kind]:
            st.caption(f"[{kind}] {NO_DATA_TEXT}")

    result = compare(data, known, year, month, selected, target_year=st.session_state.compare_year)
    if result is None:  # 선택된 비교(처음 전월 대비)의 이전 기간 데이터가 없을 때
        empty_message(NO_DATA_TEXT)
    else:
        st.markdown(f'<div class="base-label">{result.period_text}</div>', unsafe_allow_html=True)
        lines = comment_lines(data, known, year, month, selected, target_year=st.session_state.compare_year)
        st.markdown(
            '<div class="comment-box"><b>자동 분석 코멘트</b><br>' + "<br>".join(html.escape(t) for t in lines) + "</div>",
            unsafe_allow_html=True,
        )
        render_compare_chart(result)
        render_compare_table(result)

    st.divider()
    render_trend(data, year, month)

    st.divider()
    render_word_report(data, known, year, month)


# 연도별 추이 선 색: 모든 쌍을 색각 이상 기준으로 검증해 통과한 5색 (빨강·파랑·청록·노랑·초록).
# 6색 이상은 서로 구분이 안 되는 쌍이 생겨 최대 5개 연도만 색으로 보이고, 나머지는 회색 선.
TREND_COLORS = ["#ec4647", "#257de0", "#00b894", "#f2a600", "#008a17"]
TREND_OTHER = "#c2c2c2"


def trend_color_map(chosen: list[int]) -> dict[int, str]:
    """연도 → 색. 이미 색이 정해진 연도는 선택을 바꿔도 같은 색을 유지한다."""
    cmap: dict = st.session_state.trend_colors
    for y in list(cmap):
        if y not in chosen:
            del cmap[y]
    for y in sorted(chosen):
        if y not in cmap:
            cmap[y] = next(c for c in TREND_COLORS if c not in cmap.values())
    return cmap


def trend_figure(totals: dict[int, list], cmap: dict[int, str], height: int = 440) -> go.Figure:
    """연도별 월 실적 추이 꺾은선 그래프 (③ 화면과 워드 보고서에서 같이 쓴다)."""
    months = [f"{m}월" for m in range(1, 13)]
    fig = go.Figure()
    others = [y for y in totals if y not in cmap]
    for i, y in enumerate(others):  # 회색 선을 먼저 그려 색 선 아래에 깔리게
        fig.add_scatter(
            x=months,
            y=[None if v is None else float(v) for v in totals[y]],
            name="그 외 연도" if i == 0 else f"{y}년",
            legendgroup="other",
            showlegend=i == 0,
            mode="lines",
            line=dict(color=TREND_OTHER, width=1),
            customdata=[fmt_amount(v) for v in totals[y]],
            hovertemplate=f"{y}년: %{{customdata}}<extra></extra>",
        )
    for y in sorted(cmap):
        fig.add_scatter(
            x=months,
            y=[None if v is None else float(v) for v in totals[y]],
            name=f"{y}년",
            mode="lines+markers",
            line=dict(color=cmap[y], width=2),
            marker=dict(size=8, color=cmap[y], line=dict(color="#FFFFFF", width=2)),
            customdata=[fmt_amount(v) for v in totals[y]],
            hovertemplate=f"{y}년: %{{customdata}}<extra></extra>",
        )
    fig.update_layout(
        height=height,
        margin=dict(l=10, r=10, t=10, b=10),
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, traceorder="normal"),
        font=dict(color="#404040"),
    )
    fig.update_xaxes(showgrid=False, linecolor="#c2c2c2")
    # 꺾은선은 추이를 보는 그래프라 0부터 시작하지 않고 데이터 범위에 맞춘다.
    fig.update_yaxes(tickformat=",", gridcolor="#e7e7e7", zerolinecolor="#c2c2c2")
    return fig


def render_trend(data: pd.DataFrame, year: int, month: int) -> None:
    st.subheader("연도별 월 실적 추이")
    totals = yearly_monthly_totals(data, year, month)
    if not totals:
        return
    years = list(totals)
    chosen_now = st.session_state.trend_years
    if chosen_now is None or any(y not in years for y in chosen_now):
        st.session_state.trend_years = years[-len(TREND_COLORS):]  # 기본: 최근 5개 연도
    chosen = st.multiselect(
        f"색으로 볼 연도 (최대 {len(TREND_COLORS)}개, 나머지 연도는 회색 선)",
        years,
        key="trend_years",
        max_selections=len(TREND_COLORS),
        format_func=lambda y: f"{y}년",
    )
    cmap = trend_color_map(chosen)

    months = [f"{m}월" for m in range(1, 13)]
    fig = trend_figure(totals, cmap)
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

    with st.expander("표로 보기"):
        table = pd.DataFrame(
            {"연도": [f"{y}년" for y in years], **{mo: [fmt_amount(totals[y][i]) for y in years] for i, mo in enumerate(months)}}
        )
        column_config = {"연도": st.column_config.TextColumn("연도", pinned=True, width="small")}
        for mo in months:
            column_config[mo] = st.column_config.TextColumn(mo, alignment="right")
        st.dataframe(table, hide_index=True, width="stretch", column_config=column_config)


def report_signature(year: int, month: int) -> tuple:
    """보고서를 만든 조건. 하나라도 바뀌면 이전 보고서는 감춘다."""
    trend = st.session_state.trend_years or []
    return (
        st.session_state.file_key,
        tuple(sorted(st.session_state.excluded)),
        year,
        month,
        st.session_state.compare_year,
        tuple(sorted(trend)),
    )


def trend_chart_png(data: pd.DataFrame, year: int, month: int) -> bytes | None:
    """③ 꺾은선 그래프를 그림으로 (워드 보고서용). 그림 변환이 안 되면 None."""
    totals = yearly_monthly_totals(data, year, month)
    if not totals:
        return None
    cmap = {y: c for y, c in st.session_state.trend_colors.items() if y in totals}
    fig = trend_figure(totals, cmap, height=290)
    fig.update_layout(font=dict(family="Malgun Gothic, sans-serif", size=13, color="#404040"))
    try:
        return fig.to_image(format="png", width=1000, height=290, scale=2)
    except Exception:
        return None


def render_word_report(data: pd.DataFrame, known: dict, year: int, month: int) -> None:
    st.subheader("월간 보고서 (워드)")
    st.caption("기준월 실적 요약, 실적 비교 코멘트, 연도별 추이 그래프, 누계 상위 5개 기관을 A4 1페이지로 만듭니다.")
    signature = report_signature(year, month)
    if st.button("보고서 생성", type="primary"):
        with st.spinner("보고서를 만드는 중입니다..."):
            chart = trend_chart_png(data, year, month)
            content = build_word_report(
                year,
                month,
                month_summary(data, known, year, month),
                compare_sheet_items(data, known, year, month),
                top_institutions(build_report(data, known, year, month)),
                chart,
                date.today(),
            )
        st.session_state.word_report = (signature, content, chart is not None)
    saved = st.session_state.word_report
    if saved is None or saved[0] != signature:
        return
    if not saved[2]:
        st.warning("그래프를 그림으로 바꾸지 못해 보고서에서 연도별 추이 그래프를 뺐습니다.")
    st.download_button(
        "워드 다운로드",
        data=saved[1],
        file_name=report_filename(year, month),
        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


def render_compare_chart(result) -> None:
    summary = result.summary
    groups = list(summary["구분"])
    fig = go.Figure()
    for column, label, color in (
        ("비교 대상", result.previous.label, "#A6A6A6"),
        ("이번", result.current.label, NAVY),
    ):
        values = [float(v) for v in summary[column]]
        fig.add_bar(
            x=groups,
            y=values,
            name=label,
            marker_color=color,
            customdata=[fmt_amount(v) for v in summary[column]],
            hovertemplate="%{x}<br>" + label + ": %{customdata}<extra></extra>",
        )
    fig.update_layout(
        barmode="group",
        height=420,
        margin=dict(l=10, r=10, t=10, b=10),
        plot_bgcolor="#FFFFFF",
        paper_bgcolor="#FFFFFF",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        font=dict(color="#404040"),
    )
    fig.update_yaxes(tickformat=",", gridcolor="#E0E0E0", zerolinecolor="#BFBFBF")
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


def fmt_change(value) -> str:
    """증감액: 증가는 + 를 붙인다 (값은 그대로)."""
    text = fmt_amount(value)
    return f"+{text}" if value is not None and value > 0 else text


def fmt_rate(value) -> str:
    """증감률(%): 소수 첫째 자리까지 표시. 비교 대상이 0이면 계산할 수 없어 "-"."""
    if value is None:
        return "-"
    return f"{value:+,.1f}"


def render_compare_table(result) -> None:
    summary = result.summary
    signs = [(v > 0) - (v < 0) for v in summary["증감액"]]
    table = pd.DataFrame(
        {
            "구분": summary["구분"],
            "비교 대상": summary["비교 대상"].map(fmt_amount),
            "이번": summary["이번"].map(fmt_amount),
            "증감액": summary["증감액"].map(fmt_change),
            "증감률(%)": summary["증감률(%)"].map(fmt_rate),
        }
    )
    is_total = (summary["구분"] == COMPARE_TOTAL).tolist()

    def row_style(row: pd.Series) -> list[str]:
        color = {1: "color: #1F4E9C", -1: "color: #C62828"}.get(signs[row.name], "")
        base = "background-color: #E7E6E6; font-weight: 700" if is_total[row.name] else ""
        return [
            "; ".join(s for s in (base, color if col in ("증감액", "증감률(%)") else "") if s)
            for col in row.index
        ]

    column_config = {"구분": st.column_config.TextColumn("구분", width="small")}
    for col in ("비교 대상", "이번", "증감액", "증감률(%)"):
        column_config[col] = st.column_config.TextColumn(col, alignment="right")
    st.dataframe(
        table.style.apply(row_style, axis=1),
        hide_index=True,
        width="stretch",
        column_config=column_config,
    )


# ---------- 화면 구성 ----------

init_state()
st.title(APP_TITLE)

tab_upload, tab_report, tab_compare = st.tabs(TABS, key="main_tab", on_change="rerun")
with tab_upload:
    render_upload_tab()
with tab_report:
    render_report_tab()
with tab_compare:
    render_compare_tab()
