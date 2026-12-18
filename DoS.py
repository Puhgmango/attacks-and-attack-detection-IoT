import socket
import time

TARGET_IP = "192.168.1.145"
TARGET_PORT = 7000
RTSP_PATH = "imou"

REQUESTS_PER_SECOND = 40
DURATION = 5

def send_rtsp_options():
    request = (
        f"OPTIONS rtsp://{TARGET_IP}:{TARGET_PORT}/{RTSP_PATH} RTSP/1.0\r\n"
        "CSeq: 1\r\n"
        "\r\n"
    )

    try:
        with socket.create_connection(
            (TARGET_IP, TARGET_PORT), timeout=2
        ) as sock:
            sock.sendall(request.encode())
            response = sock.recv(1024)
            return response.decode(errors="replace")

    except OSError as error:
        return f"Connection error: {error}"


def main():
    if not TARGET_IP.startswith("192.168.1."):
        raise ValueError("Chi cho phep kiem thu mang lab 192.168.1.x")

    interval = 1 / REQUESTS_PER_SECOND
    total = 0

    print(f"RTSP test target: {TARGET_IP}:{TARGET_PORT}/{RTSP_PATH}")
    print(f"Rate: {REQUESTS_PER_SECOND} requests/second")
    print(f"Duration: {DURATION} seconds")

    confirm = input("Nhap TEST de xac nhan kiem thu: ")
    if confirm != "TEST":
        print("Da huy.")
        return

    start = time.monotonic()
    next_request = start

    while time.monotonic() - start < DURATION:
        response = send_rtsp_options()
        total += 1

        print(f"Request {total}: {response.splitlines()[0] if response else 'No response'}")

        next_request += interval
        time.sleep(max(0, next_request - time.monotonic()))

    print(f"\nHoan tat. Tong request: {total}")


if __name__ == "__main__":
    main()
