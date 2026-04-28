import socket
import sys
import subprocess

HOST = '127.0.0.1'
PORT = 5000


def check_port(host, port, timeout=2):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        try:
            sock.connect((host, port))
            return True, f'{host}:{port} is listening.'
        except ConnectionRefusedError:
            return False, f'{host}:{port} connection refused.'
        except socket.timeout:
            return False, f'{host}:{port} connection timed out.'
        except OSError as e:
            return False, f'{host}:{port} socket error: {e}'


def get_listening_process(port):
    try:
        completed = subprocess.run(
            ['netstat', '-ano'],
            capture_output=True,
            text=True,
            check=True,
        )
        lines = completed.stdout.splitlines()
        matches = [line for line in lines if f':{port} ' in line or f':{port}\r' in line]
        listening = []
        for line in matches:
            parts = line.split()
            if len(parts) >= 5 and parts[1].endswith(f':{port}') and parts[3] == 'LISTENING':
                listening.append(parts[-1])
        return listening
    except Exception as e:
        return []


def main():
    ok, message = check_port(HOST, PORT)
    print(message)

    if ok:
        print('Flask 서버가 실제로 포트에 바인딩되어 있습니다.')
    else:
        print('포트가 열려 있지 않습니다.')
        print('1) Flask 서버가 127.0.0.1:5000에서 실행 중인지 확인하세요.')
        print('2) Flask 서버가 다른 포트에서 실행 중인지 확인하세요.')
        print('3) 방화벽 또는 네트워크 설정이 연결을 차단하는지 확인하세요.')

    print('\nWindows에서 포트 점유 프로세스 확인:')
    procs = get_listening_process(PORT)
    if procs:
        print(f'포트 {PORT}을(를) LISTENING 상태로 사용하는 PID:', ', '.join(procs))
        print('이 PID를 확인하려면 Windows 작업 관리자 또는 다음 명령을 사용하세요:')
        print(f'  tasklist /FI "PID eq {procs[0]}"')
    else:
        print(f'포트 {PORT}을(를) LISTENING 상태로 사용하는 프로세스를 찾지 못했습니다.')
        print('대신 netstat -ano | findstr :5000 명령으로 직접 확인하세요.')


if __name__ == '__main__':
    main()