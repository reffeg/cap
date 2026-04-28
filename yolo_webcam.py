import time
import math
import socket
import cv2
from ultralytics import YOLO
import json
import datetime
import requests
from urllib.parse import urlparse

# Load YOLOv8n model
model = YOLO('yolov8n.pt')

# Open webcam
cap = cv2.VideoCapture(0)

# Fixed virtual sensor data for packaging
VIRTUAL_TEMP = -2.0
VIRTUAL_HUM = 80

# ROI for stopped vehicle accident detection
# Adjust these values to the road area in your camera view.
ROI = (100, 200, 540, 460)
MAX_TRACKING_DISTANCE = 80
STOP_MOVEMENT_THRESHOLD = 2.0
STOP_FRAME_COUNT = 30

# Server URL
SERVER_URL = 'http://127.0.0.1:5001/data'

# Send interval in seconds
SEND_INTERVAL = 5

last_send_time = time.time()

# Vehicle tracking state
car_tracks = {}
next_car_id = 0
frame_index = 0


def create_json_data(person_count, car_count, temp, risk_score, risk_level):
    return {
        "fixed_id": "Gwangju_001",
        "person": person_count,
        "car": car_count,
        "temp": temp,
        "risk_score": risk_score,
        "risk_level": risk_level
    }


def calculate_risk_score(person_count, car_count, accident_flag):
    return (person_count * 2) + (car_count * 1) + (10 if accident_flag else 0)


def calculate_risk_level(risk_score):
    if risk_score >= 15:
        return 'Danger'
    if risk_score >= 7:
        return 'Caution'
    return 'Normal'


# Vehicle tracking state for speed calculation
vehicle_history = {}  # {id: [{'center': (x,y), 'frame': int}, ...]}
collision_history = {}  # {id: last_collision_frame}

def calculate_iou(box1, box2):
    x1, y1, x2, y2 = box1
    x1b, y1b, x2b, y2b = box2
    
    # Intersection
    xi1 = max(x1, x1b)
    yi1 = max(y1, y1b)
    xi2 = min(x2, x2b)
    yi2 = min(y2, y2b)
    inter_area = max(0, xi2 - xi1) * max(0, yi2 - yi1)
    
    # Union
    box1_area = (x2 - x1) * (y2 - y1)
    box2_area = (x2b - x1b) * (y2b - y1b)
    union_area = box1_area + box2_area - inter_area
    
    return inter_area / union_area if union_area > 0 else 0

def detect_real_accident(current_boxes, frame_num):
    real_accident = False
    collisions = []
    
    # Detect collisions (IoU > 0.1)
    for i in range(len(current_boxes)):
        for j in range(i + 1, len(current_boxes)):
            box_i, id_i = current_boxes[i]
            box_j, id_j = current_boxes[j]
            iou = calculate_iou(box_i, box_j)
            if iou > 0.1:
                collisions.append((id_i, id_j, frame_num))
    
    # Check for speed drop or path change after collision
    for id_i, id_j, coll_frame in collisions:
        for vid in [id_i, id_j]:
            if vid in vehicle_history and len(vehicle_history[vid]) >= 3:
                history = vehicle_history[vid]
                recent = history[-1]
                prev = history[-2]
                prev_prev = history[-3]
                
                # Speed calculation (pixel distance per frame)
                speed_recent = math.hypot(recent['center'][0] - prev['center'][0], recent['center'][1] - prev['center'][1])
                speed_prev = math.hypot(prev['center'][0] - prev_prev['center'][0], prev['center'][1] - prev_prev['center'][1])
                
                # Path change (angle difference)
                vec1 = (prev['center'][0] - prev_prev['center'][0], prev['center'][1] - prev_prev['center'][1])
                vec2 = (recent['center'][0] - prev['center'][0], recent['center'][1] - prev['center'][1])
                angle1 = math.atan2(vec1[1], vec1[0])
                angle2 = math.atan2(vec2[1], vec2[0])
                angle_diff = abs(angle2 - angle1)
                angle_diff = min(angle_diff, 2 * math.pi - angle_diff)
                
                # Condition: speed drop to near 0 or significant path change after collision
                if (speed_recent < 1.0 and speed_prev > 5.0) or angle_diff > math.pi / 4:  # 45 degrees
                    real_accident = True
                    break
        if real_accident:
            break
    
    return real_accident


def check_local_port(host='127.0.0.1', port=5001, timeout=3):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True, f'{host}:{port}은(는) 로컬에서 열려 있는 것으로 확인되었습니다.'
    except ConnectionRefusedError as e:
        return False, f'{host}:{port} 연결 거부 (ConnectionRefusedError): {e}'
    except socket.timeout as e:
        return False, f'{host}:{port} 연결 타임아웃: {e}'
    except OSError as e:
        return False, f'{host}:{port} 소켓 오류: {e}'
    except Exception as e:
        return False, f'{host}:{port} 알 수 없는 예외: {type(e).__name__}: {e}'


def test_flask_get(server_url, timeout=5):
    parsed = urlparse(server_url)
    if parsed.scheme is None or parsed.hostname is None or parsed.port is None:
        return False, '서버 URL에서 유효한 스킴/호스트/포트를 파싱할 수 없습니다.'
    base_url = f'{parsed.scheme}://{parsed.hostname}:{parsed.port}/'
    try:
        response = requests.get(base_url, timeout=timeout)
        return True, f'GET {base_url} 응답 {response.status_code}: {response.reason}'
    except requests.exceptions.InvalidSchema as e:
        return False, f'InvalidSchema: {e}'
    except requests.exceptions.MissingSchema as e:
        return False, f'MissingSchema: {e}'
    except requests.exceptions.Timeout as e:
        return False, f'Timeout: {e}'
    except requests.exceptions.ConnectionError as e:
        return False, f'ConnectionError: {e}'
    except requests.exceptions.RequestException as e:
        return False, f'RequestException: {e}'
    except Exception as e:
        return False, f'알 수 없는 예외: {type(e).__name__}: {e}'


def check_server_socket(server_url, timeout=3):
    parsed = urlparse(server_url)
    host = parsed.hostname
    port = parsed.port
    if host is None or port is None:
        return False, '서버 URL에서 호스트 또는 포트를 파싱할 수 없습니다.'
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True, f'{host}:{port}에 연결 성공했습니다. 서버가 Listening 상태일 수 있습니다.'
    except ConnectionRefusedError as e:
        return False, f'{host}:{port} 연결 거부 (ConnectionRefusedError): {e}'
    except socket.timeout as e:
        return False, f'{host}:{port} 연결 타임아웃: {e}'
    except OSError as e:
        return False, f'{host}:{port} 소켓 오류: {e}'
    except Exception as e:
        return False, f'{host}:{port} 알 수 없는 예외: {type(e).__name__}: {e}'


def send_to_server(data, retries=3):
    local_ok, local_msg = check_local_port('127.0.0.1', 5001)
    print(f'로컬 포트 진단: {local_msg}')

    socket_ok, socket_msg = check_server_socket(SERVER_URL)
    print(f'서버 소켓 진단: {socket_msg}')

    get_ok, get_msg = test_flask_get(SERVER_URL)
    print(f'GET 테스트: {get_msg}')

    for attempt in range(1, retries + 1):
        try:
            response = requests.post(SERVER_URL, json=data, timeout=5)
            print(f'서버 응답 코드: {response.status_code}')
            print(f'서버 메시지: {response.text}')
            if response.ok:
                print('서버 전송 완료')
                return True
            else:
                print(f"서버 전송 실패: {response.status_code} - {response.text}")
                return False
        except requests.exceptions.InvalidSchema as e:
            print(f"[{attempt}/{retries}] InvalidSchema: {type(e).__name__}: {e}")
            print('URL 스킴이 올바른지 확인하세요 (http:// or https://).')
        except requests.exceptions.MissingSchema as e:
            print(f"[{attempt}/{retries}] MissingSchema: {type(e).__name__}: {e}")
            print('URL 형식이 올바른지 확인하세요.')
        except requests.exceptions.Timeout as e:
            print(f"[{attempt}/{retries}] Timeout: {type(e).__name__}: {e}")
            print('서버 응답 시간 초과: 네트워크 연결 또는 서버 상태를 확인하세요.')
        except requests.exceptions.ConnectionError as e:
            print(f"[{attempt}/{retries}] ConnectionError: {type(e).__name__}: {e}")
            cause = getattr(e, '__cause__', None)
            if isinstance(cause, ConnectionRefusedError):
                print('ConnectionRefusedError: 서버가 요청을 거부했거나 서버가 실행 중이지 않습니다.')
            else:
                print('서버 연결 실패: 서버가 켜져 있는지, 주소가 정확한지 확인하세요.')
        except requests.exceptions.RequestException as e:
            print(f"[{attempt}/{retries}] RequestException: {type(e).__name__}: {e}")
            print('요청 오류: URL, 경로, 또는 전송 데이터를 확인하세요.')
        except Exception as e:
            print(f"[{attempt}/{retries}] 알 수 없는 오류: {type(e).__name__}: {e}")
        if attempt < retries:
            print('재시도 중...')
            time.sleep(1)
        else:
            print('모든 재시도 시도 실패')
    return False


def get_center_point(xyxy):
    x1, y1, x2, y2 = xyxy
    return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)


def get_euclidean_distance(p1, p2):
    return math.hypot(p1[0] - p2[0], p1[1] - p2[1])


def detect_accident(filtered_boxes, threshold=50):
    accident_detected = False
    risk_level = 'Normal'

    centers = [
        (get_center_point(bbox), name)
        for bbox, name in filtered_boxes
    ]

    for i in range(len(centers)):
        for j in range(i + 1, len(centers)):
            center_i, name_i = centers[i]
            center_j, name_j = centers[j]
            if {name_i, name_j} <= {'car', 'person'} or {name_i, name_j} == {'car'}:
                distance = get_euclidean_distance(center_i, center_j)
                if distance <= threshold:
                    accident_detected = True
                    risk_level = 'Emergency'
                    return accident_detected, risk_level

    return accident_detected, risk_level


def is_in_roi(center, roi):
    x, y = center
    x1, y1, x2, y2 = roi
    return x1 <= x <= x2 and y1 <= y <= y2


def match_car_track(center, tracks, matched_ids=None, max_distance=MAX_TRACKING_DISTANCE):
    best_id = None
    best_distance = max_distance
    for track_id, track in tracks.items():
        if matched_ids and track_id in matched_ids:
            continue
        dist = get_euclidean_distance(center, track['center'])
        if dist < best_distance:
            best_distance = dist
            best_id = track_id
    return best_id, best_distance


def update_car_tracks(current_centers, frame_num):
    global next_car_id
    accident_flag = False
    matched_ids = set()

    for center in current_centers:
        track_id, distance = match_car_track(center, car_tracks, matched_ids)
        if track_id is None:
            track_id = next_car_id
            next_car_id += 1
            car_tracks[track_id] = {
                'center': center,
                'stationary_frames': 0,
                'last_seen': frame_num,
            }

        track = car_tracks[track_id]
        movement = distance
        track['center'] = center
        track['last_seen'] = frame_num

        if is_in_roi(center, ROI) and movement <= STOP_MOVEMENT_THRESHOLD:
            track['stationary_frames'] += 1
        else:
            track['stationary_frames'] = 0

        if track['stationary_frames'] >= STOP_FRAME_COUNT and is_in_roi(center, ROI):
            accident_flag = True
            break

        matched_ids.add(track_id)

    # Remove stale tracks that disappeared from the current frame
    stale_ids = [track_id for track_id, track in car_tracks.items() if track['last_seen'] != frame_num]
    for track_id in stale_ids:
        del car_tracks[track_id]

    return accident_flag


while True:
    ret, frame = cap.read() 
    if not ret:
        break

    # Perform tracking
    results = model.track(frame, persist=True)

    # Filter results for 'person' and 'car'
    person_count = 0
    car_count = 0
    filtered_boxes = []
    car_boxes = []  # [(bbox, id), ...]

    for box in results[0].boxes:
        cls = int(box.cls)
        name = model.names[cls]
        if name in ('person', 'car'):
            bbox = box.xyxy[0].tolist()
            filtered_boxes.append((bbox, name))
            if name == 'person':
                person_count += 1
            elif name == 'car' and hasattr(box, 'id') and box.id is not None:
                car_boxes.append((bbox, int(box.id)))
                # Update vehicle history for speed calculation
                center = get_center_point(bbox)
                vid = int(box.id)
                if vid not in vehicle_history:
                    vehicle_history[vid] = []
                vehicle_history[vid].append({'center': center, 'frame': frame_index})
                # Keep only last 5 frames
                if len(vehicle_history[vid]) > 5:
                    vehicle_history[vid].pop(0)

    # Detect accidents
    accident_detected, _ = detect_accident(filtered_boxes, threshold=50)
    stopped_accident = update_car_tracks([get_center_point(bbox) for bbox, _ in car_boxes], frame_num=frame_index)
    real_accident = detect_real_accident(car_boxes, frame_index)
    accident_flag = accident_detected or stopped_accident or real_accident

    # Draw ROI
    cv2.rectangle(frame, (ROI[0], ROI[1]), (ROI[2], ROI[3]), (255, 255, 0), 2)

    # Draw only filtered boxes
    for bbox, name in filtered_boxes:
        x1, y1, x2, y2 = map(int, bbox)
        color = (0, 255, 0) if name == 'person' else (255, 0, 0)
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        cv2.putText(
            frame,
            name,
            (x1, max(y1 - 10, 20)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            color,
            2,
            cv2.LINE_AA,
        )
        if name == 'car':
            # Find the corresponding box with id
            for cbox, cid in car_boxes:
                if cbox == bbox:
                    cv2.putText(
                        frame,
                        f'ID:{cid}',
                        (x1, max(y1 - 30, 20)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.6,
                        (255, 255, 255),
                        2,
                        cv2.LINE_AA,
                    )
                    break

    risk_score = calculate_risk_score(person_count, car_count, accident_flag)
    risk_level = calculate_risk_level(risk_score)

    # Print counts and risk status
    print(f"Persons: {person_count}, Cars: {car_count}, Accident: {accident_flag}, RealAccident: {real_accident}, RiskScore: {risk_score}, RiskLevel: {risk_level}")

    # Create JSON data with fixed virtual sensor values
    data = create_json_data(person_count, car_count, VIRTUAL_TEMP, risk_score, risk_level)

    # Send to server every 5 seconds
    current_time = time.time()
    if current_time - last_send_time >= SEND_INTERVAL:
        send_to_server(data)
        last_send_time = current_time

    # Display status on frame
    cv2.putText(
        frame,
        f'Status: {risk_level} ({risk_score})',
        (10, 30),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.9,
        (0, 0, 255) if accident_flag else (0, 255, 0),
        2,
        cv2.LINE_AA,
    )

    # Display the frame
    cv2.imshow('YOLOv8 Real-time Detection', frame)

    # Exit on 'q' key
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

    frame_index += 1

cap.release()
cv2.destroyAllWindows()