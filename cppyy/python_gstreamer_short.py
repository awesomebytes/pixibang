#!/usr/bin/env -S pixi exec --spec python=3.12 --spec cppyy --spec numpy --spec gstreamer --spec gst-plugins-base --spec gst-plugins-good --spec gst-plugins-bad --spec pygobject -- python
# --spec gstreamer --spec gst-plugins-base --spec gst-plugins-good 
# --spec gst-plugins-bad --spec pygobject -- python
# GStreamer + cppyy: Real-time video color inversion with JIT-compiled C++
import os, cppyy, gi
import numpy as np

# Set up GStreamer plugin paths (conda + system)
conda_path = os.path.join(os.environ['CONDA_PREFIX'], 'lib', 'gstreamer-1.0')
system_paths = ['/usr/lib/x86_64-linux-gnu/gstreamer-1.0', '/usr/lib64/gstreamer-1.0', '/usr/lib/gstreamer-1.0']
plugin_paths = [conda_path] + [p for p in system_paths if os.path.isdir(p)]
os.environ['GST_PLUGIN_PATH'] = os.environ['GST_PLUGIN_SYSTEM_PATH'] = ':'.join(plugin_paths)

gi.require_version('Gst', '1.0')
from gi.repository import Gst, GLib
Gst.init(None)

# JIT compile C++ kernel for fast color inversion
cppyy.cppdef(r"""
#include <cstdint>
extern "C" void invert_rgb_addr(uint64_t src_addr, uint64_t dst_addr, int nbytes) {
    const uint8_t* src = reinterpret_cast<const uint8_t*>(src_addr);
    uint8_t* dst = reinterpret_cast<uint8_t*>(dst_addr);
    for (int i = 0; i < nbytes; ++i) dst[i] = 255 - src[i];
}
""")
invert = cppyy.gbl.invert_rgb_addr

DEVICE,WIDTH, HEIGHT, FPS = "/dev/video0", 640, 480, 30
CAPS = f"video/x-raw,format=RGB,width={WIDTH},height={HEIGHT},framerate={FPS}/1"
FRAME_DURATION = Gst.util_uint64_scale_int(1, Gst.SECOND, FPS)

# Build capture pipeline: v4l2 → RGB conversion → appsink
cap = Gst.parse_launch(f"v4l2src device={DEVICE} ! videoconvert ! {CAPS} "
                       f"! appsink name=sink emit-signals=true max-buffers=1 drop=true")
sink = cap.get_by_name("sink")

# Build display pipeline: appsrc → videoconvert → autovideosink
disp = Gst.parse_launch(f"appsrc name=src is-live=true do-timestamp=true caps={CAPS} "
                        f"! videoconvert ! autovideosink sync=false")
src = disp.get_by_name("src")
src.set_property("format", Gst.Format.TIME)

out = np.empty(WIDTH * HEIGHT * 3, dtype=np.uint8)  # Pre-allocate for zero-copy

def on_sample(sink):  # Pull frame, invert with C++, push with timing metadata
    sample = sink.emit("pull-sample")
    buf = sample.get_buffer()
    ok, m = buf.map(Gst.MapFlags.READ)
    if not ok:
        return Gst.FlowReturn.OK
    try:
        src_arr = np.frombuffer(m.data, dtype=np.uint8, count=m.size)  # Zero-copy view
        invert(src_arr.ctypes.data, out.ctypes.data, m.size)  # Fast C++ inversion
    finally:
        buf.unmap(m)
    
    out_buf = Gst.Buffer.new_wrapped(out.tobytes())
    if not hasattr(on_sample, "ts"):
        on_sample.ts = 0
    out_buf.pts = out_buf.dts = on_sample.ts
    out_buf.duration = FRAME_DURATION
    on_sample.ts += FRAME_DURATION
    src.emit("push-buffer", out_buf)
    return Gst.FlowReturn.OK

sink.connect("new-sample", on_sample)
cap.set_state(Gst.State.PLAYING)
disp.set_state(Gst.State.PLAYING)

loop = GLib.MainLoop()
try:
    loop.run()
except KeyboardInterrupt:
    pass
finally:
    cap.set_state(Gst.State.NULL)
    disp.set_state(Gst.State.NULL)
