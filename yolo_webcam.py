import time
import cv2
from ultralytics import YOLO
import json
import datetime
import requests

# Load YOLOv8n model
model = YOLO('yolov8n.pt')

# Open webcam
cap = cv2.VideoCapture(0)

# Fixed virtual sensor data for packaging
VIRTUAL_TEMP = -2.0
VIRTUAL_HUM = 80

# Server URL
SERVER_URL = 'http://127.0.0.1:5001/data'

# Send interval in seconds
SEND_INTERVAL = 5

last_send_time = time.time()


def create_json_data(person_count, car_count, temp, status='Normal'):
    return {
        "fixed_id": "Gwangju_001",
        "person": person_count,
        "car": car_count,
        "temp": temp,
        "status": status
    }


def send_to_server(data):
    try:
        response = requests.post(SERVER_URL, json=data, timeout=5)
        if response.ok:
            print('서버 전송 완료')
        else:
            print(f"서버 전송 실패: {response.status_code} - {response.text}")
    except requests.exceptions.ConnectionError:
        print('서버 연결 확인 필요')
    except requests.RequestException as e:
        print(f"서버 전송 오류: {e}")


while True:
    ret, frame = cap.read()
    if not ret:
        break

    # Perform inference
    results = model(frame)

    # Filter results for 'person' and 'car'
    person_count = 0
    car_count = 0
    filtered_boxes = []

    for box in results[0].boxes:
        cls = int(box.cls)
        name = model.names[cls]
        if name in ('person', 'car'):
            filtered_boxes.append((box.xyxy[0].tolist(), name))
            if name == 'person':
                person_count += 1
            else:
                car_count += 1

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

    # Print counts
    print(f"Persons: {person_count}, Cars: {car_count}")

    # Create JSON data with fixed virtual sensor values
    data = create_json_data(person_count, car_count, VIRTUAL_TEMP, 'Normal')

    # Send to server every 5 seconds
    current_time = time.time()
    if current_time - last_send_time >= SEND_INTERVAL:
        send_to_server(data)
        last_send_time = current_time

    # Display the frame
    cv2.imshow('YOLOv8 Real-time Detection', frame)

    # Exit on 'q' key
    if cv2.waitKey(1) & 0xFF == ord('q'):
        break

cap.release()
cv2.destroyAllWindows()