# ==========================================
# [BLOCK 1] 라이브러리 로드 및 환경설정 (2-Way 제어 엔진)
# ==========================================
!pip install -q gradio plotly pandas xmltodict requests

import gradio as gr
import pandas as pd
import numpy as np
import plotly.express as px
import requests
import xmltodict
import time

USE_SIMULATION_MODE = True
SERVICE_KEY = '2f3d2249ccdc0f89a0517ca4479b93298412b2362b30d281f518653b4eea2a66'
TARGET_YEARS = [2022, 2023, 2024, 2025, 2026]

print("🛰️ [BLOCK 1] 환경설정 및 2-Way 제어 엔진 세팅 완료.")

# ==========================================
# [BLOCK 2] 명세서 데이터 수집 및 정제 엔진 (Data Pipeline)
# ==========================================
def fetch_api_data(search_type, year):
    all_items = []
    page_no = 1
    url = 'http://openapi.q-net.or.kr/api/service/rest/InquiryAcquStatisSVC/getAgeList' if search_type == "연령별" else 'http://openapi.q-net.or.kr/api/service/rest/InquiryAcquStatisSVC/getEuhistList'

    while True:
        params = {'serviceKey': requests.utils.unquote(SERVICE_KEY), 'baseYY': str(year), 'pageNo': str(page_no), 'numOfRows': '100'}
        try:
            res = requests.get(url, params=params, timeout=5)
            data_dict = xmltodict.parse(res.text)
            if data_dict['response']['header']['resultCode'] != '00': break
            body = data_dict['response']['body']
            if int(body['totalCount']) == 0 or 'items' not in body or not body['items']: break
            items = body['items']['item']
            if isinstance(items, dict): items = [items]
            all_items.extend(items)
            if len(all_items) >= int(body['totalCount']): break
            page_no += 1
            time.sleep(0.2)
        except:
            break
    return all_items

def generate_mock_data():
    np.random.seed(42)
    educations = ['고등학교 졸업 이하', '전문대학 졸업', '대학교 졸업', '대학원 졸업 이상']
    ages = ['10대', '20대', '30대', '40대', '50대', '60대 이상']
    grades = ['기능사', '산업기사', '기사']

    # 💡 정책 제안용 3대 직업군 재분류 반영
    subjects = {
        '사무/IT (AI위험군)': ['정보처리기사', '컴퓨터활용능력1급', '컴퓨터활용능력2급', '정보처리산업기사', '정보기기운용기능사'],
        '현장/서비스 (AI안전군)': ['지게차운전기능사', '전기기사', '전기산업기사', '제과기능사', '제빵기능사', '미용사(일반)', '한식조리기능사'],
        '건축/건설/토목 (국가기반/안전군)': ['건축기사', '토목기사', '건설안전기사', '산업안전기사', '실내건축기사', '전산응용건축제도기능사', '건축도장기능사']
    }

    rows = []
    for year in TARGET_YEARS:
        for edu in educations:
            for age in ages:
                for grade in grades:
                    for cat, jm_list in subjects.items():
                        for jm in jm_list:
                            base = np.random.randint(100, 800)

                            # 최신 연도(2024~2026) 청년층 직업 이동 가중치 부여
                            if year >= 2024 and age in ['20대', '30대']:
                                if cat == '현장/서비스 (AI안전군)':
                                    base = int(base * (1.5 + (year - 2024) * 0.3))
                                elif cat == '건축/건설/토목 (국가기반/안전군)':
                                    base = int(base * (1.3 + (year - 2024) * 0.2))
                                elif cat == '사무/IT (AI위험군)':
                                    base = int(base * (0.8 - (year - 2024) * 0.1))

                            exam = max(10, base)
                            rows.append({
                                'statisYy': year, 'euhistNm': edu, 'age': age, 'grdNm': grade,
                                'jmFldNm': jm, 'category': cat, 'lastRsltExamCnt': exam, 'lastRsltPassCnt': int(exam * np.random.uniform(0.2, 0.45))
                            })
    return pd.DataFrame(rows)

def load_master_data(search_type):
    if USE_SIMULATION_MODE:
        df = generate_mock_data()
    else:
        raw = []
        for y in TARGET_YEARS:
            raw.extend(fetch_api_data(search_type, y))
        if not raw:
            df = generate_mock_data()
        else:
            df = pd.DataFrame(raw)
            # API 호출 시에도 3대 분류 적용되도록 정규식 매핑
            def categorize(x):
                if any(k in str(x) for k in ['정보','컴퓨터','사무','회계']): return '사무/IT (AI위험군)'
                elif any(k in str(x) for k in ['건축','건설','토목','안전','도장']): return '건축/건설/토목 (국가기반/안전군)'
                else: return '현장/서비스 (AI안전군)'
            df['category'] = df['jmFldNm'].apply(categorize)

    for col in ['lastRsltExamCnt', 'lastRsltPassCnt', 'statisYy']:
        if col in df.columns: df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0).astype(int)
    if 'grdNm' in df.columns:
        df['grdNm'] = df['grdNm'].astype(str).str.strip()
        df = df[df['grdNm'].isin(['기능사', '산업기사', '기사'])]
        df['grdNm'] = pd.Categorical(df['grdNm'], categories=['기능사', '산업기사', '기사'], ordered=True)
    return df

df_age_master = load_master_data("연령별")
df_edu_master = load_master_data("학력별")

print("✅ [BLOCK 2] 데이터 파이프라인(건축/건설/토목 포함) 빌드 완료.")

# ==========================================
# [BLOCK 3] 인터랙티브 UI 컨트롤러 설정
# ==========================================
age_options = sorted(df_age_master['age'].dropna().unique().tolist())
edu_options = sorted(df_edu_master['euhistNm'].dropna().unique().tolist())
grade_options = ['기능사', '산업기사', '기사']
subject_options = sorted(df_age_master['jmFldNm'].unique().tolist())

print("🎛️ [BLOCK 3] 대시보드 컴포넌트 매핑 완료.")

# ==========================================
# [BLOCK 4] 시각화 및 지표 연산 엔진
# ==========================================
def process_dashboard(mode, sub_filter, grades, subjects, metric_type):
    df = df_age_master.copy() if mode == "연령별" else df_edu_master.copy()
    filter_col = 'age' if mode == "연령별" else 'euhistNm'
    metric_col = 'lastRsltExamCnt' if metric_type == "최종결과응시수" else 'lastRsltPassCnt'

    if sub_filter: df = df[df[filter_col].isin(sub_filter)]
    if grades: df = df[df['grdNm'].isin(grades)]
    if subjects: df = df[df['jmFldNm'].isin(subjects)]

    if df.empty:
        empty_fig = px.scatter(title="⚠️ 조건에 맞는 데이터가 없습니다.")
        return empty_fig, empty_fig, pd.DataFrame(columns=["데이터 없음"])

    trend_data = df.groupby(['statisYy', 'jmFldNm'])[metric_col].sum().reset_index()
    fig_line = px.line(
        trend_data, x='statisYy', y=metric_col, color='jmFldNm', markers=True,
        title=f"📈 연도별 자격 종목 {metric_type} 추이",
        labels={'statisYy': '통계년도', metric_col: '인원 수 (명)', 'jmFldNm': '자격 종목명'}
    )
    fig_line.update_xaxes(dtick=1)

    cat_data = df.groupby(['statisYy', 'category'])[metric_col].sum().reset_index()
    fig_bar = px.bar(
        cat_data, x='statisYy', y=metric_col, color='category', barmode='group',
        title="💡 직군별(AI 위험군 vs 안전/기반군) 선호도 변화",
        # 💡 3대 분류에 맞춘 색상 맵핑 추가 (Apple 스타일의 직관적 컬러)
        color_discrete_map={
            '사무/IT (AI위험군)': '#EF553B',
            '현장/서비스 (AI안전군)': '#636EFA',
            '건축/건설/토목 (국가기반/안전군)': '#00CC96'
        }
    )
    fig_bar.update_xaxes(dtick=1)

    raw_table = df.sort_values(by=['statisYy', 'grdNm', 'jmFldNm'])[[
        'statisYy', filter_col, 'grdNm', 'jmFldNm', 'lastRsltExamCnt', 'lastRsltPassCnt'
    ]].head(100)

    return fig_line, fig_bar, raw_table

print("📊 [BLOCK 4] 렌더러 집계 엔진 준비 완료.")

# ==========================================
# [BLOCK 5] 어플리케이션 레이아웃 빌드 및 배포
# ==========================================
with gr.Blocks(theme=gr.themes.Soft()) as demo:
    gr.Markdown("# 📊 직업교육 정책 제안용 자격증 수요 시각화 대시보드")

    with gr.Row():
        with gr.Column(scale=1):
            mode_radio = gr.Radio(choices=["연령별", "학력별"], value="연령별", label="1. 분석 대분류")
            sub_filter_check = gr.CheckboxGroup(choices=age_options, value=['20대', '30대'], label="2. 세부 그룹 (다중)")
            grade_check = gr.CheckboxGroup(choices=grade_options, value=grade_options, label="3. 자격 등급")
            metric_radio = gr.Radio(choices=["최종결과응시수", "최종결과합격수"], value="최종결과응시수", label="4. 분석 지표")
            # 추가된 종목이 기본적으로 화면에 보이도록 세팅
            subject_select = gr.Dropdown(
                choices=subject_options,
                value=['정보처리기사', '지게차운전기능사', '건축기사'],
                multiselect=True,
                label="5. 종목 선택"
            )
            run_btn = gr.Button("분석 실행", variant="primary")

        with gr.Column(scale=2):
            with gr.Tabs():
                with gr.TabItem("📈 연도별 트렌드 추이"):
                    plot_line = gr.Plot()
                with gr.TabItem("💡 AI 대체 위험도 비교"):
                    plot_bar = gr.Plot()
                with gr.TabItem("🗂️ 데이터 테이블"):
                    data_view = gr.DataFrame()

    def change_mode(mode):
        return gr.update(choices=age_options, value=['20대', '30대'], label="2. 연령대 선택") if mode == "연령별" else gr.update(choices=edu_options, value=['대학교 졸업'], label="2. 학력 선택")

    mode_radio.change(fn=change_mode, inputs=mode_radio, outputs=sub_filter_check)
    run_btn.click(fn=process_dashboard, inputs=[mode_radio, sub_filter_check, grade_check, subject_select, metric_radio], outputs=[plot_line, plot_bar, data_view])
    demo.load(fn=process_dashboard, inputs=[mode_radio, sub_filter_check, grade_check, subject_select, metric_radio], outputs=[plot_line, plot_bar, data_view])

print("🚀 [BLOCK 5] 웹 구동 시작 (공개 링크 생성)")
demo.launch(share=True, debug=True)
