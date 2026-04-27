import streamlit as st
import pyrebase
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
import folium
from streamlit_folium import st_folium
from datetime import datetime, timedelta
import time
import numpy as np
from scipy.io import wavfile
import io

# 페이지 설정
st.set_page_config(
    page_title="Smart City IoT Dashboard",
    page_icon="🏙️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Firebase 설정 (flask_server.py와 동일)
firebase_config = {
    "apiKey": "AIzaSyCI6SRnKvC5WRK--6hoy7-8vNAIwtdav-o",
    "authDomain": "capstone-43f29.firebaseapp.com",
    "databaseURL": "https://capstone-43f29-default-rtdb.firebaseio.com/",
    "projectId": "capstone-43f29",
    "storageBucket": "capstone-43f29.firebasestorage.app",
    "messagingSenderId": "610261661707",
    "appId": "1:610261661707:web:ec24c784b680a437ffaf0e"
}

# Firebase 초기화
@st.cache_resource
def init_firebase():
    firebase = pyrebase.initialize_app(firebase_config)
    return firebase.database()

db = init_firebase()

# risk_level 판단 함수
def calculate_risk_level(person_count, car_count, temp):
    """센서 데이터를 기반으로 위험도 판단"""
    if person_count > 20 or car_count > 15 or temp < -5 or temp > 45:
        return "Danger"
    elif person_count > 10 or car_count > 8 or temp < -2 or temp > 40:
        return "Warning"
    else:
        return "Safe"

# 마커 색상 결정 함수
def get_marker_color(risk_level):
    """risk_level에 따라 색상 결정"""
    if risk_level == "Danger":
        return "red"
    elif risk_level == "Warning":
        return "orange"
    else:
        return "green"

# 사이렌 효과음 생성 함수
def generate_alarm_sound(duration=2, sample_rate=44100):
    """긴급 알람 사이렌 효과음 생성"""
    t = np.linspace(0, duration, int(sample_rate * duration))
    
    # 사이렌: 주파수가 변하는 음성 (700Hz ~ 1200Hz 반복)
    freq1 = 700
    freq2 = 1200
    
    # 0.5초씩 주파수 변경
    signal = np.zeros_like(t)
    for i in range(int(duration * 2)):
        start_idx = int(i * sample_rate * 0.5)
        end_idx = int((i + 1) * sample_rate * 0.5)
        
        if end_idx > len(t):
            end_idx = len(t)
        
        freq = freq1 if i % 2 == 0 else freq2
        signal[start_idx:end_idx] = 0.5 * np.sin(2 * np.pi * freq * t[start_idx:end_idx])
    
    # WAV 형식으로 변환
    signal = (signal * 32767).astype(np.int16)
    
    # 바이너리 스트림으로 변환
    wav_buffer = io.BytesIO()
    wavfile.write(wav_buffer, sample_rate, signal)
    wav_buffer.seek(0)
    
    return wav_buffer

# 시간 추적을 위한 session_state 초기화
if 'danger_start_time' not in st.session_state:
    st.session_state.danger_start_time = None

if 'alarm_triggered' not in st.session_state:
    st.session_state.alarm_triggered = False

# 데이터 로드 함수
@st.cache_data(ttl=10)
def load_firebase_data():
    try:
        # 현재 데이터 로드
        current_data = db.child('street_light_01').get().val()
        
        # 히스토리 데이터 로드
        history_data = db.child('street_light_01').child('history').get().val()
        
        return current_data, history_data
    except Exception as e:
        st.error(f"Firebase 데이터 로드 오류: {e}")
        return None, None

# 이전 데이터 계산 함수
def get_previous_data(history_data):
    """히스토리에서 이전 데이터 추출"""
    if not history_data:
        return None
    
    data_list = list(history_data.items())
    if len(data_list) >= 2:
        return data_list[-2][1]  # 가장 최근의 이전 데이터
    return None

# 데이터 로드
current_data, history_data = load_firebase_data()
previous_data = get_previous_data(history_data)

# risk_level 계산
risk_level = "Safe"
if current_data:
    person = current_data.get('person', 0)
    car = current_data.get('car', 0)
    temp = current_data.get('temp', 0)
    risk_level = calculate_risk_level(person, car, temp)
    
    # Danger 상태 시간 추적
    if risk_level == "Danger":
        if st.session_state.danger_start_time is None:
            st.session_state.danger_start_time = time.time()
        danger_duration = time.time() - st.session_state.danger_start_time
    else:
        st.session_state.danger_start_time = None
        st.session_state.alarm_triggered = False

# ⚠️ 전체 화면 긴급 경고 표시
if current_data and risk_level == "Danger":
    # CSS를 사용한 전체 화면 경고 배너
    emergency_html = """
    <style>
        .emergency-banner {
            position: fixed;
            top: 0;
            left: 0;
            right: 0;
            background: linear-gradient(135deg, #ff0000, #cc0000);
            color: white;
            padding: 30px;
            text-align: center;
            z-index: 9999;
            box-shadow: 0 4px 20px rgba(255, 0, 0, 0.5);
            animation: pulse 0.5s infinite;
        }
        
        @keyframes pulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.7; }
        }
        
        .emergency-text {
            font-size: 48px;
            font-weight: bold;
            margin: 0;
            text-shadow: 2px 2px 4px rgba(0, 0, 0, 0.3);
            letter-spacing: 3px;
        }
        
        .emergency-details {
            font-size: 20px;
            margin-top: 10px;
        }
    </style>
    
    <div class="emergency-banner">
        <p class="emergency-text">⚠️ EMERGENCY ALERT ⚠️</p>
        <p class="emergency-details">위험 상황 감지 - 즉시 대응 필요</p>
    </div>
    """
    st.markdown(emergency_html, unsafe_allow_html=True)
    
    # 페이지 상단 여백 추가 (경고 배너 아래)
    st.markdown("<div style='height: 150px;'></div>", unsafe_allow_html=True)
    
    # 긴급 알람음 재생
    if not st.session_state.alarm_triggered:
        st.session_state.alarm_triggered = True
        alarm_sound = generate_alarm_sound(duration=2)
        st.audio(alarm_sound, format='audio/wav', autoplay=True)
    
    # 대형 경고 메시지 표시
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.error(f"""
        ### 🚨 위험 상황 감지!
        
        **현재 위험도:** `{risk_level}`
        
        - 👥 인원 감지: {current_data.get('person', 0)}명
        - 🚗 차량 감지: {current_data.get('car', 0)}대
        - 🌡️ 온도: {current_data.get('temp', 0)}℃
        
        **조치:** 현장 점검 및 신속한 대응이 필요합니다.
        """)

# 전문적인 메인 제목
st.markdown("<h1 style='text-align: center; color: #1f77b4;'>🏙️ Smart City IoT Dashboard</h1>", unsafe_allow_html=True)
st.markdown("<p style='text-align: center; color: #666; font-size: 14px;'>실시간 스마트 가로등 관제 시스템</p>", unsafe_allow_html=True)
st.markdown("---")

# 사이드바 - 가로등 상태 정보
with st.sidebar:
    st.title("🏢 가로등 상태")
    st.markdown("---")
    
    if current_data:
        # 위험도 표시 (대형)
        risk_color = {"Danger": "🔴", "Warning": "🟠", "Safe": "🟢"}
        risk_emoji = risk_color.get(risk_level, "⚪")
        
        st.markdown(f"""
        <div style='text-align: center; padding: 15px; border-radius: 10px; 
                    background-color: {'#ffcccc' if risk_level == 'Danger' else '#fff3cd' if risk_level == 'Warning' else '#d4edda'};
                    border: 2px solid {'red' if risk_level == 'Danger' else 'orange' if risk_level == 'Warning' else 'green'};'>
            <p style='margin: 0; font-size: 24px;'>{risk_emoji}</p>
            <p style='margin: 5px 0 0 0; font-weight: bold; color: {'red' if risk_level == 'Danger' else 'orange' if risk_level == 'Warning' else 'green'};'>
                위험도: <span style='font-size: 18px;'>{risk_level}</span>
            </p>
        </div>
        """, unsafe_allow_html=True)
        
        st.markdown("---")
        
        # 연결 상태
        connection_status = current_data.get('status', 'Unknown')
        if connection_status == 'Normal':
            st.success("✅ 센서 연결: 정상", icon="✅")
        else:
            st.warning("⚠️ 센서 연결: 주의", icon="⚠️")
        
        st.markdown("---")
        
        # 온도 정보
        temp = current_data.get('temp', 'N/A')
        st.metric(
            label="🌡️ 현재 온도",
            value=f"{temp}℃"
        )
        
        # 추가 정보
        st.markdown("---")
        st.markdown("**📋 장치 정보**")
        device_id_info = current_data.get('fixed_id', 'Unknown')
        st.write(f"🔖 **장치 ID:** {device_id_info}")
        st.write(f"📍 **위치:** 광주 북구 센터")
        st.write(f"⏰ **마지막 업데이트:** {datetime.now().strftime('%H:%M:%S')}")
    else:
        st.error("데이터를 불러올 수 없습니다.")
    
    st.markdown("---")
    st.markdown("**🎛️ 설정**")
    refresh_interval = st.slider("새로고침 간격 (초)", 5, 60, 10, key="refresh")
    device_id = st.selectbox("장치 선택", ["Gwangju_001", "전체"], key="device")

# 현재 상태 표시 - 메트릭 카드
if current_data:
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        # 위험도 메트릭
        risk_emoji = "🔴" if risk_level == "Danger" else "🟠" if risk_level == "Warning" else "🟢"
        st.metric(
            label="⚠️ 위험도",
            value=risk_emoji,
            delta=risk_level
        )
    
    with col2:
        person_count = current_data.get('person', 0)
        person_delta = None
        if previous_data:
            prev_person = previous_data.get('person', 0)
            person_delta = person_count - prev_person
        
        st.metric(
            label="👥 현재 인원",
            value=f"{person_count}명",
            delta=person_delta,
            delta_color="normal"
        )
    
    with col3:
        car_count = current_data.get('car', 0)
        car_delta = None
        if previous_data:
            prev_car = previous_data.get('car', 0)
            car_delta = car_count - prev_car
        
        st.metric(
            label="🚗 현재 차량",
            value=f"{car_count}대",
            delta=car_delta,
            delta_color="normal"
        )
    
    with col4:
        temp = current_data.get('temp', 'N/A')
        temp_delta = None
        if previous_data and temp != 'N/A':
            prev_temp = previous_data.get('temp', 0)
            if isinstance(temp, (int, float)):
                temp_delta = round(temp - prev_temp, 1)
        
        st.metric(
            label="🌡️ 온도",
            value=f"{temp}℃",
            delta=temp_delta,
            delta_color="inverse"
        )

st.markdown("---")

# 타탭 생성
tab1, tab2, tab3 = st.tabs(["📊 실시간 그래프", "🗺️ 지도", "📋 상세 데이터"])

# Tab 1: 실시간 그래프
with tab1:
    st.subheader("실시간 감지 데이터")
    
    if history_data:
        # 히스토리 데이터를 DataFrame으로 변환
        df_list = []
        for key, value in history_data.items():
            if isinstance(value, dict):
                row = {
                    'timestamp': key,
                    'person': value.get('person', 0),
                    'car': value.get('car', 0),
                    'temp': value.get('temp', 0),
                }
                df_list.append(row)
        
        if df_list:
            df = pd.DataFrame(df_list)
            
            # 2개 행으로 나누어 그래프 표시
            col1, col2 = st.columns(2)
            
            with col1:
                # 인원 및 차량 감지 추이
                fig1 = go.Figure()
                fig1.add_trace(go.Scatter(
                    x=df.index, y=df['person'],
                    mode='lines+markers',
                    name='인원',
                    line=dict(color='green', width=2),
                    marker=dict(size=6)
                ))
                fig1.add_trace(go.Scatter(
                    x=df.index, y=df['car'],
                    mode='lines+markers',
                    name='차량',
                    line=dict(color='blue', width=2),
                    marker=dict(size=6)
                ))
                fig1.update_layout(
                    title="인원 및 차량 감지 추이",
                    xaxis_title="데이터 순서",
                    yaxis_title="개수",
                    hovermode='x unified',
                    height=400
                )
                st.plotly_chart(fig1, use_container_width=True)
            
            with col2:
                # 온도 변화
                fig2 = go.Figure()
                fig2.add_trace(go.Scatter(
                    x=df.index, y=df['temp'],
                    mode='lines+markers',
                    name='온도',
                    line=dict(color='red', width=2),
                    marker=dict(size=6),
                    fill='tozeroy'
                ))
                fig2.update_layout(
                    title="온도 변화",
                    xaxis_title="데이터 순서",
                    yaxis_title="온도 (℃)",
                    hovermode='x unified',
                    height=400
                )
                st.plotly_chart(fig2, use_container_width=True)
            
            # 인원/차량 분포 (파이 차트)
            col1, col2 = st.columns(2)
            
            with col1:
                total_person = df['person'].sum()
                total_car = df['car'].sum()
                fig3 = go.Figure(data=[go.Pie(
                    labels=['인원', '차량'],
                    values=[total_person, total_car],
                    marker=dict(colors=['#2ecc71', '#3498db'])
                )])
                fig3.update_layout(title="총 감지 개수 분포", height=400)
                st.plotly_chart(fig3, use_container_width=True)
            
            with col2:
                # 평균값 표시
                st.metric("평균 인원", f"{df['person'].mean():.1f}명")
                st.metric("평균 차량", f"{df['car'].mean():.1f}대")
                st.metric("평균 온도", f"{df['temp'].mean():.1f}℃")
        else:
            st.info("📊 히스토리 데이터가 아직 없습니다.")
    else:
        st.info("📊 데이터를 불러오는 중입니다...")

# Tab 2: 지도
with tab2:
    st.subheader("🗺️ 가로등 실시간 모니터링 지도")
    
    # 가로등 위치 데이터 (유찬 님 학교 위치 포함)
    location_data = {
        "street_light_01": {
            "lat": 35.1595,
            "lon": 126.8526,
            "name": "광주 북구 센터 가로등",
            "description": "도로 교차로 지점"
        },
        "school_location": {
            "lat": 35.1628,
            "lon": 126.8451,
            "name": "유찬 님 학교",
            "description": "학교 진입로 가로등"
        }
    }
    
    # 지도 생성 (광주 중심)
    map_center = [35.1595, 126.8526]
    m = folium.Map(
        location=map_center,
        zoom_start=14,
        tiles="OpenStreetMap"
    )
    
    # 마커 추가
    if current_data:
        person = current_data.get('person', 0)
        car = current_data.get('car', 0)
        temp = current_data.get('temp', 0)
        status = current_data.get('status', 'Normal')
        
        # 이미 상단에서 계산된 risk_level 사용
        marker_color = get_marker_color(risk_level)
        
        # 마커별 위치 표시
        for device_key, location_info in location_data.items():
            # 메인 센서 (street_light_01)의 경우 실제 데이터 표시
            if device_key == "street_light_01":
                popup_html = f"""
                <div style="font-family: Arial; width: 250px;">
                    <h4 style="margin: 5px 0; color: #333;">{location_info['name']}</h4>
                    <hr style="margin: 5px 0;">
                    <p style="margin: 5px 0;"><b>📍 설명:</b> {location_info['description']}</p>
                    <p style="margin: 5px 0;"><b>👥 인원:</b> {person}명</p>
                    <p style="margin: 5px 0;"><b>🚗 차량:</b> {car}대</p>
                    <p style="margin: 5px 0;"><b>🌡️ 온도:</b> {temp}℃</p>
                    <p style="margin: 5px 0;"><b>⚠️ 위험도:</b> 
                        <span style="color: {'red' if risk_level == 'Danger' else 'orange' if risk_level == 'Warning' else 'green'}; font-weight: bold;">
                            {risk_level}
                        </span>
                    </p>
                    <p style="margin: 5px 0;"><b>상태:</b> {status}</p>
                    <hr style="margin: 5px 0;">
                    <p style="margin: 5px 0; font-size: 11px; color: #666;">업데이트: {datetime.now().strftime('%H:%M:%S')}</p>
                </div>
                """
                
                folium.Marker(
                    location=[location_info['lat'], location_info['lon']],
                    popup=folium.Popup(popup_html, max_width=300),
                    icon=folium.Icon(
                        color=marker_color,
                        icon='lightbulb-o',
                        prefix='fa',
                        icon_color='white'
                    ),
                    tooltip=f"{location_info['name']} - 위험도: {risk_level}"
                ).add_to(m)
            
            # 다른 위치의 경우 (예: 학교)
            else:
                popup_html = f"""
                <div style="font-family: Arial; width: 250px;">
                    <h4 style="margin: 5px 0; color: #333;">{location_info['name']}</h4>
                    <hr style="margin: 5px 0;">
                    <p style="margin: 5px 0;"><b>📍 설명:</b> {location_info['description']}</p>
                    <p style="margin: 5px 0;"><b>상태:</b> 모니터링 중</p>
                    <hr style="margin: 5px 0;">
                    <p style="margin: 5px 0; font-size: 11px; color: #666;">업데이트: {datetime.now().strftime('%H:%M:%S')}</p>
                </div>
                """
                
                folium.Marker(
                    location=[location_info['lat'], location_info['lon']],
                    popup=folium.Popup(popup_html, max_width=300),
                    icon=folium.Icon(
                        color='blue',
                        icon='graduation-cap',
                        prefix='fa',
                        icon_color='white'
                    ),
                    tooltip=location_info['name']
                ).add_to(m)
    
    # 범례 추가
    legend_html = '''
    <div style="position: fixed; 
                bottom: 50px; right: 10px; width: 220px; height: auto; 
                background-color: white; border:2px solid grey; z-index:9999; 
                font-size:14px; padding: 10px; border-radius: 5px;
                box-shadow: 0 0 15px rgba(0,0,0,0.2);">
    <p style="margin: 0 0 10px 0; font-weight: bold;">🚦 위험도 범례</p>
    <p style="margin: 5px 0;">
        <i class="fa fa-circle" style="color: red; font-size: 12px;"></i> 
        <span style="margin-left: 8px;">Danger (위험)</span>
    </p>
    <p style="margin: 5px 0;">
        <i class="fa fa-circle" style="color: orange; font-size: 12px;"></i> 
        <span style="margin-left: 8px;">Warning (주의)</span>
    </p>
    <p style="margin: 5px 0;">
        <i class="fa fa-circle" style="color: green; font-size: 12px;"></i> 
        <span style="margin-left: 8px;">Safe (안전)</span>
    </p>
    </div>
    '''
    m.get_root().html.add_child(folium.Element(legend_html))
    
    # 지도 표시 (전체 화면 크기)
    st_folium(m, width=None, height=600)

# Tab 3: 상세 데이터
with tab3:
    st.subheader("현재 데이터 상세 정보")
    
    if current_data:
        col1, col2 = st.columns(2)
        
        with col1:
            st.write("**현재 센서 데이터**")
            st.json({
                "장치 ID": current_data.get('fixed_id', 'N/A'),
                "인원": current_data.get('person', 0),
                "차량": current_data.get('car', 0),
                "온도": current_data.get('temp', 'N/A'),
                "상태": current_data.get('status', 'Unknown')
            })
        
        with col2:
            st.write("**업데이트 정보**")
            st.info(f"마지막 업데이트: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
            st.info(f"새로고침 간격: {refresh_interval}초")
    
    if history_data:
        st.write("**최근 히스토리 데이터**")
        history_list = []
        for key, value in list(history_data.items())[-10:]:
            if isinstance(value, dict):
                history_list.append({
                    "ID": key,
                    "인원": value.get('person', 0),
                    "차량": value.get('car', 0),
                    "온도": value.get('temp', 0),
                    "상태": value.get('status', 'Unknown')
                })
        
        df_history = pd.DataFrame(history_list)
        st.dataframe(df_history, use_container_width=True)

# 자동 새로고침
st.markdown("---")
col1, col2 = st.columns([1, 4])
with col1:
    if st.button("🔄 수동 새로고침"):
        st.rerun()

with col2:
    st.caption(f"마지막 새로고침: {datetime.now().strftime('%H:%M:%S')}")

# 페이지 자동 새로고침 설정
time.sleep(refresh_interval)
