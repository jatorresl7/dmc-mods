#!/usr/bin/env python3
# Teclado virtual por /dev/uinput (sin dependencias). Uso: teclas.py ENTER 0.5 DOWN ENTER ...
# Un numero = esperar esos segundos. "MANTENER:W:2" = mantener W 2 segundos.
import fcntl, os, struct, sys, time

KEYS = {"ESC": 1, "F2": 60, "F3": 61, "F4": 62, "F5": 63, "ENTER": 28, "SPACE": 57, "HOME": 102, "F6": 64, "F7": 65, "F8": 66, "F9": 67, "F10": 68, "F11": 87, "F12": 88, "PRINT": 99, "UP": 103, "DOWN": 108,
        "LEFT": 105, "RIGHT": 106, "W": 17, "A": 30, "S": 31, "D": 32, "J": 36, "K": 37, "L": 38,
        "I": 23, "U": 22, "H": 35, "E": 18, "Q": 16, "BACKSPACE": 14, "TAB": 15, "LSHIFT": 42}
EV_SYN, EV_KEY = 0, 1
UI_SET_EVBIT, UI_SET_KEYBIT, UI_DEV_CREATE, UI_DEV_DESTROY = 0x40045564, 0x40045565, 0x5501, 0x5502

fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
fcntl.ioctl(fd, UI_SET_EVBIT, EV_KEY)
for c in KEYS.values():
    fcntl.ioctl(fd, UI_SET_KEYBIT, c)
dev = struct.pack("80sHHHHi", b"teclado-virtual", 3, 1, 1, 1, 0) + b"\0" * (4 * 64 * 4)
os.write(fd, dev)
fcntl.ioctl(fd, UI_DEV_CREATE)
time.sleep(1.0)  # que el compositor lo detecte

def ev(t, c, v):
    s = time.time()
    os.write(fd, struct.pack("qqHHi", int(s), int((s % 1) * 1e6), t, c, v))

def key(c, hold=0.08):
    ev(EV_KEY, c, 1); ev(EV_SYN, 0, 0); time.sleep(hold)
    ev(EV_KEY, c, 0); ev(EV_SYN, 0, 0); time.sleep(0.15)

for a in sys.argv[1:]:
    try:
        time.sleep(float(a)); continue
    except ValueError:
        pass
    if a.startswith("MANTENER:"):
        _, k, secs = a.split(":")
        key(KEYS[k], float(secs))
    else:
        key(KEYS[a])
time.sleep(0.3)
fcntl.ioctl(fd, UI_DEV_DESTROY)
os.close(fd)
