from flask import Flask, request, jsonify
from datetime import datetime
import pyrebase

app = Flask(__name__)

# Firebase 설정 (사용자가 채워야 함)
firebase_config = {
    "apiKey": "AIzaSyCI6SRnKvC5WRK--6hoy7-8vNAIwtdav-o",
    "authDomain": "capstone-43f29.firebaseapp.com",
    "databaseURL": "https://capstone-43f29-default-rtdb.firebaseio.com/",
    "projectId": "capstone-43f29",
    "storageBucket": "capstone-43f29.firebasestorage.app",
    "messagingSenderId": "610261661707",
    "appId": "1:610261661707:web:ec24c784b680a437ffaf0e"
}

firebase = pyrebase.initialize_app(firebase_config)
db = firebase.database()

@app.route('/data', methods=['POST'])
def receive_data():
    data = request.get_json()
    
    if not data:
        return jsonify({'status': 'error', 'message': '데이터 형식 오류'}), 400

    person_count = data.get('person')
    car_count = data.get('car')
    temp = data.get('temp')
    status = data.get('status')
    device_id = data.get('fixed_id')

    # 예쁜 포맷으로 로그 출력
    current_time = datetime.now().strftime('%H:%M:%S')
    print()
    print('[수신 시각: {}]'.format(current_time))
    print('인식 인원: {}명 / 차량: {}대'.format(person_count, car_count))
    print('현재 노면 상태: {}'.format(status))
    print('온도: {}℃'.format(temp))
    print('장치 ID: {}'.format(device_id))
    print('--' * 25)

    # Firebase에 데이터 저장
    try:
        # 현재 상태 업데이트
        db.child('street_light_01').update(data)
        # 시간별 기록 push
        db.child('street_light_01').child('history').push(data)
        print('Firebase 서버 전송 완료')
    except Exception as e:
        print(f'Firebase 전송 오류: {e}')

    return jsonify({'status': 'success'}), 200

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5001, debug=True)