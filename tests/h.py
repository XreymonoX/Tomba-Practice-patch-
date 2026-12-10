"""Harness around Tombi-Decomp psxemu for Tomba! USA practice-ROM testing."""
import sys, os, struct
sys.path.insert(0, os.environ.get('TOMBI_DECOMP_TOOLS', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'third_party', 'Tombi-Decomp', 'tools')))
from psxemu import machine as M

SELECT,START,UP,RIGHT,DOWN,LEFT=0x1,0x8,0x10,0x20,0x40,0x80
L2,R2,L1,R1,TRI,CIR,X,SQU=0x100,0x200,0x400,0x800,0x1000,0x2000,0x4000,0x8000

def exe_from_disc(disc):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools')); import psxdisc
    img=open(disc,'rb').read()
    for name,lba,size in psxdisc.iso_list(img):
        if name.startswith('/SCUS_942.36'):
            return psxdisc.read_extent(img,lba,size)

class H:
    def __init__(self, disc, exe=None):
        exe = exe or exe_from_disc(disc)
        self.m = M.Machine(build='usa', exe=exe, disc=disc)
        self.c = self.m.cpu
    def frames(self, n, pad=0):
        for _ in range(n):
            self.m.set_pad(pad)
            self.m.run_frames(1, max_instr=30_000_000)
    def task(self):
        t=self.c.r32(0x1F8001D4)
        if not t: return None
        return (self.c.r16(t+0x48), self.c.r16(t+0x4a), self.c.r16(t+0x4c), self.c.r16(t+0x4e))
    def info(self):
        c=self.c
        return dict(fc=self.m.frame_count, area=c.r16(0x8009BCC8), sect=c.r16(0x8009BCCA),
                    task=self.task(), velH=struct.unpack('<h',struct.pack('<H',c.r16(0x800A5418)))[0],
                    pos=[hex(c.r32(a)) for a in (0x800A53A8,0x800A53AC,0x800A53B0)])
    def to_gameplay(self, maxf=3000):
        for i in range(maxf):
            pad = START if (i//10)%2==0 else 0
            # once in gameplay state0==1 and area loaded, stop
            t=self.task()
            self.frames(1, pad if i<maxf else 0)
            if t and t[0]==1 and self.c.r8(0x1F8001CE) and i>200:
                return i
        return None
