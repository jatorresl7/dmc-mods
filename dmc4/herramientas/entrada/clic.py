#!/usr/bin/env python3
# Clic en coordenadas absolutas de pantalla (1920x1080) con un ratón virtual uinput. Uso: clic.py X Y
import fcntl, os, struct, sys, time
EV_SYN, EV_KEY, EV_ABS = 0, 1, 3
ABS_X, ABS_Y, BTN_LEFT, BTN_TOUCH = 0, 1, 0x110, 0x14a
UI_SET_EVBIT, UI_SET_KEYBIT, UI_SET_ABSBIT, UI_SET_PROPBIT, UI_DEV_CREATE, UI_DEV_DESTROY = 0x40045564, 0x40045565, 0x40045567, 0x4004556e, 0x5501, 0x5502
W, H = 1920, 1080
fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
fcntl.ioctl(fd, UI_SET_EVBIT, EV_KEY); fcntl.ioctl(fd, UI_SET_KEYBIT, BTN_LEFT)
fcntl.ioctl(fd, UI_SET_EVBIT, EV_ABS); fcntl.ioctl(fd, UI_SET_ABSBIT, ABS_X); fcntl.ioctl(fd, UI_SET_ABSBIT, ABS_Y)
absmax = [0] * 64; absmax[ABS_X] = W - 1; absmax[ABS_Y] = H - 1
dev = struct.pack("80sHHHHi", b"raton-virtual", 3, 1, 2, 1, 0) + struct.pack("64i", *absmax) + struct.pack("64i", *([0] * 64)) * 3
os.write(fd, dev); fcntl.ioctl(fd, UI_DEV_CREATE); time.sleep(1.0)
def ev(t, c, v):
    s = time.time(); os.write(fd, struct.pack("qqHHi", int(s), int((s % 1) * 1e6), t, c, v))
x, y = int(sys.argv[1]), int(sys.argv[2])
ev(EV_ABS, ABS_X, x); ev(EV_ABS, ABS_Y, y); ev(EV_SYN, 0, 0); time.sleep(0.15)
ev(EV_KEY, BTN_LEFT, 1); ev(EV_SYN, 0, 0); time.sleep(0.08); ev(EV_KEY, BTN_LEFT, 0); ev(EV_SYN, 0, 0); time.sleep(0.3)
fcntl.ioctl(fd, UI_DEV_DESTROY); os.close(fd)
