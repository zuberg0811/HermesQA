# Giữ Windows không ngủ trong lúc eval / phiên làm việc dài đang chạy (bài học 15/10: máy ngủ -> một case bị ghi timeout 8 giờ).
# Chỉ chặn sleep, không chặn tắt màn hình. Chạy nền tách khỏi terminal:
#   Start-Process .venv\Scripts\python.exe -ArgumentList tools\keep_awake.py -WindowStyle Hidden
# Dừng: tạo file data/keep_awake.stop (script tự thoát trong vòng 60 s và xoá file đó),
# hoặc Stop-Process theo pid ghi trong data/keep_awake.log.
import ctypes
import os
import time

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_AWAYMODE_REQUIRED = 0x00000040
FLAGS = ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_AWAYMODE_REQUIRED
STOP_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "keep_awake.stop")

ctypes.windll.kernel32.SetThreadExecutionState(FLAGS)
print(f"keep-awake: on (pid {os.getpid()}); tạo {STOP_FILE} để dừng", flush=True)
try:
    while not os.path.exists(STOP_FILE):
        time.sleep(60)
        ctypes.windll.kernel32.SetThreadExecutionState(FLAGS)
finally:
    ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
    try:
        os.remove(STOP_FILE)
    except OSError:
        pass
    print("keep-awake: off", flush=True)
