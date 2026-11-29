"""Baca status Melek id dan kirim perintah alarm ke serial ESP32."""
from argparse import ArgumentParser
from time import monotonic, sleep

import requests

SEND_PERIOD = 0.35
DEFAULT_PORT = "rfc2217://127.0.0.1:4000"


def command_for(status):
    if not isinstance(status, dict):
        return "OFFLINE"
    alarm = status.get("alarm")
    if not isinstance(status.get("running"), bool) or not isinstance(alarm, dict):
        return "OFFLINE"
    if status["running"] and status.get("status") == "NGANTUK" and alarm.get("alarm_enabled") and alarm.get("alarm_volume"):
        return "ALARM"
    return "IDLE"


def read_command(session, status_url):
    try:
        result = session.get(status_url, timeout=.8)
        result.raise_for_status()
        return command_for(result.json())
    except (requests.RequestException, ValueError):
        return "OFFLINE"


def demo_command(seconds):
    # Bergantian 4 detik normal, 4 detik alarm, dan 3 detik putus.
    phase = seconds % 11
    if phase < 4:
        return "IDLE"
    if phase < 8:
        return "ALARM"
    return "OFFLINE"


def run(port, status_url, demo):
    import serial

    with requests.Session() as session:
        waiting = False
        while True:
            try:
                with serial.serial_for_url(port, baudrate=115200, timeout=.5) as connection:
                    print(f"Serial tersambung: {port}", flush=True)
                    waiting = False
                    start = monotonic()
                    previous = None
                    while True:
                        command = demo_command(monotonic() - start) if demo else read_command(session, status_url)
                        connection.write((command + "\n").encode("ascii"))
                        if command != previous:
                            print(command, flush=True)
                            previous = command
                        sleep(SEND_PERIOD)
            except OSError:
                if not waiting:
                    print("Menunggu port serial. Jalankan simulator atau periksa port ESP32.", flush=True)
                    waiting = True
                sleep(1)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=DEFAULT_PORT, help="Port serial Wokwi atau USB, misalnya COM3.")
    parser.add_argument("--app", default="http://127.0.0.1:5000", help="Alamat server Melek id.")
    parser.add_argument("--demo", action="store_true", help="Kirim status sintetis tanpa kamera.")
    args = parser.parse_args()
    try:
        run(args.port, args.app.rstrip("/") + "/api/status", args.demo)
    except ImportError as exc:
        if exc.name != "serial":
            raise
        parser.error("Pasang PySerial dari esp32_alarm/requirements.txt.")
    except KeyboardInterrupt:
        print("\nBridge berhenti. ESP32 mematikan buzzer saat tidak menerima status.")


if __name__ == "__main__":
    main()
