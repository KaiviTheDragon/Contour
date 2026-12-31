"""Read only Bosto pen pressure, for canvases receiving mouse input."""
import time
class Pressure:
    def __init__(self):
        self.dev=None
        self.retry=0
        self.last=0
        self.v=0
        self.available=False
    def poll(self):
        now=time.monotonic()
        try:
            if self.dev is None:
                if now<self.retry:return
                self.retry=now+5
                from . import hid
                path=next(d['path'] for d in hid.enumerate(0xed1,0x7821) if d['usage_page']==0xff02)
                self.dev=hid.device()
                self.dev.open_path(path)
                self.dev.set_nonblocking(True)
                self.available=True
            for _ in range(64):
                packet=self.dev.read(17)
                if not packet:break
                if len(packet)!=17 or packet[:4]!=[238,1,10,1]:continue
                val=packet[9]+256*packet[10]
                if packet[4]&17==17 and val and not (packet[4]&0x22 and val==8191):
                    self.v=min(val/8192,1)
                    self.last=now
        except (OSError,StopIteration,ImportError,AttributeError,RuntimeError):
            if self.dev:self.dev.close()
            self.dev=None
            self.available=False
            self.retry=now+5
    def recent(self):
        return self.v if time.monotonic()-self.last<.085 else 0

