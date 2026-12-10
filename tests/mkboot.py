#!/usr/bin/env python3
"""Boots an image up to AREA00 gameplay and saves the state: mkboot.py IMAGE.bin OUT.state"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from h import *
h = H(sys.argv[1])
for i in range(45):
    h.frames(3, X); h.frames(30, 0)
print('task', h.task(), 'fc', h.m.frame_count)
h.m.save_state(sys.argv[2])
