"""How long a channel from the internet takes to appear (1.39.0).

Vlad, 29 Dec, with a recording of 5.7 seconds from the press to the picture: "let me know if we can speed up the Live TV
loading even further". A broadcast comes no faster than it is shown, so FFmpeg looking at three seconds of it before it
begins takes three seconds. The provider here sends nothing in advance, which is the slowest a provider can be.

    python3 tests/test_live_start.py        LENTA_ROOT=<tree> runs it against another version
"""
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import provider                                                               # noqa: E402
import shelf                                                                  # noqa: E402

fails = 0


def check(name, ok, more=""):
    global fails
    fails += not ok
    print(f"  {'ok  ' if ok else 'FAIL'}  {name}{f'  ({str(more)[:400]})' if more != '' and not ok else ''}", flush=True)


pr = provider.Provider()
pr.burst = 0
srv = shelf.Server()
A = srv.admin
try:
    srv.sql("INSERT INTO libraries (id, name, kind, paths, position, created_at) VALUES (9, 'Live TV', 'livetv', '[]', 9, 1)")
    A("POST", "/api/admin/livetv/playlists", {"name": "P", "url": pr.address()})
    end = time.time() + 20
    while time.time() < end and not A("GET", "/api/livetv/channels").get("channels"):
        time.sleep(0.3)
    time.sleep(2)
    chs = {c["name"]: c["id"] for c in A("GET", "/api/livetv/channels")["channels"]}
    print("1. From the press to enough of the channel to play")
    for way, name, join in (("converted", "БНТ 1 HD", 2.3), ("converted", "Nova HD", 5.9), ("as it comes", "RING BG HD", 3.4), ("mpeg2, converted", "Eurosport", 4.1)):
        pr.join = join
        srv.sql("UPDATE tv_channels SET tune = json_set(tune, '$.convert', ?) WHERE id = ?", (time.time() if way == "converted" else 0, chs[name]))
        if "mpeg2" in way:
            srv.sql("UPDATE tv_channels SET tune = json_set(tune, '$.video', 'mpeg2video') WHERE id = ?", (chs[name],))
        t = time.time()
        r = A("POST", f"/api/livetv/channels/{chs[name]}/watch", {"screen": "one"})
        took = time.time() - t
        text = A("GET", f"{r['url']}?token={r['token']}")
        text = text.decode() if isinstance(text, bytes) else str(text)
        have = [float(x) for x in re.findall(r"#EXTINF:([\d.]+)", text)]
        check(f"{way}: under three seconds, with nothing sent in advance", took < 3, f"{took:.1f} s")
        check(f"{way}: and a second more in hand than a piece is long", sum(have) >= max(1.5, max(have, default=9) + 1) - 0.05, have)
        if way == "converted":
            check("converted: the first pieces are half as long", have[0] < 0.7, have)
            time.sleep(18)
            text = str(A("GET", f"{r['url']}?token={r['token']}"))
            have = [float(x) for x in re.findall(r"#EXTINF:([\d.]+)", text)]
            check("converted: a second each once it runs, and none missing", 0.9 < have[-2] < 1.1 and sum(have) > 15, have)
            starts = [int(x) for x in re.findall(r"seg(\d+)", text)]
            check("converted: numbered one after another", starts == list(range(starts[0], starts[0] + len(starts))), starts)
        srv.admin("DELETE", f"/api/livetv/live/{r['id']}?token={r['token']}")
        time.sleep(1)
    print("2. What the converter is told")
    sys.path.insert(0, str(shelf.ROOT / "server"))
    os.environ["LENTA_DATA_DIR"] = str(shelf.DATA)
    from lenta import livestream                                              # noqa: E402
    f = livestream.Feed(id="x", channel_id=1, name="x", number=1, device="", adapter=-1, index=-1, frequency=0, service_id=0, directory=Path("/tmp/x"))
    f.net = {"video": "h264", "source": {"config": {}}}
    livestream.hw["accel"] = "nvenc"
    cmd = livestream.build_net_command(f, "http://192.0.2.9/x", False)
    said = lambda c, k: c[c.index(k) + 1] if k in c else None
    check("half a second is looked at before it begins", said(cmd, "-analyzeduration") == "500k", cmd)
    check("on the card nothing is held back, on the way in or out", said(cmd, "-threads") == "1" and cmd.index("-threads") < cmd.index("-i") and said(cmd, "-delay") == "0", cmd)
    f.net["careful"] = True
    check("a channel that gave no picture is looked at longer the second time", said(livestream.build_net_command(f, "http://192.0.2.9/x", False), "-analyzeduration") == "3M")
finally:
    srv.stop()
print(f"\n{'ALL PASS' if not fails else str(fails) + ' FAILED'}")
sys.exit(1 if fails else 0)
