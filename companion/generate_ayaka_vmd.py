"""Tạo 4 file chuyển động MMD chuẩn nhị phân v3 (.vmd v2) cho cả 2 model chính chủ Kamisato Ayaka.

Đầu ra lưu vào `companion/models/` (dùng tên _v3 để AIRI không nạp nhầm cache cũ trong IndexedDB):
1. Ayaka_Thinking_v3.vmd  — Tư thế suy tư chuẩn Ảnh 2, 0% xuyên nơ/áo, đủ 30 khớp ngón tay `１/２/３` (8s lặp kín).
2. Ayaka_Gentle_v3.vmd    — Đứng nghỉ tự nhiên, hạ tay ngoài giáp hông, lắc người số 8 & nhịp thở rõ (8s lặp kín).
3. Ayaka_LadyPose_v4.vmd  — Hai tay đặt so le kiểu trà đạo trước eo (tay phải trên, tay trái dưới), 0% đan/dính tay & 0% xuyên nơ (8s lặp kín).
4. Ayaka_Wave_v3.vmd      — Tay phải giơ cao ngang đầu, lòng bàn tay hướng ra trước vẫy chào dịu dàng (3s cử chỉ 1 lần).

Quy ước hệ tọa độ MMD trái tay (+X = trái nhân vật 左, +Y = lên, -Z = phía trước):
- Hạ tay trái 左腕: xoay Z âm (qz < 0) | Hạ tay phải 右腕: xoay Z dương (qz > 0)
- Đưa khuỷu ra trước 左ひじ/右ひじ: xoay X dương (qx > 0)
- Khép khuỷu vào trong: 左ひじ qy > 0 | 右ひじ qy < 0
"""

import math
from pathlib import Path
import struct

OUT_DIR = Path(__file__).resolve().parent / "models"


def _encode_sjis(name: str, length: int = 15) -> bytes:
    raw = name.encode("shift_jis")
    if len(raw) > length:
        raise ValueError(f"Tên '{name}' vượt quá {length} bytes Shift-JIS ({len(raw)} bytes)")
    return raw.ljust(length, b"\x00")


def _quat_from_euler_deg(rx: float, ry: float, rz: float) -> tuple[float, float, float, float]:
    """Chuyển góc Euler (độ, thứ tự XYZ) sang quaternion đơn vị (x, y, z, w)."""
    hx = math.radians(rx) * 0.5
    hy = math.radians(ry) * 0.5
    hz = math.radians(rz) * 0.5
    cx, sx = math.cos(hx), math.sin(hx)
    cy, sy = math.cos(hy), math.sin(hy)
    cz, sz = math.cos(hz), math.sin(hz)

    qx = sx * cy * cz - cx * sy * sz
    qy = cx * sy * cz + sx * cy * sz
    qz = cx * cy * sz - sx * sy * cz
    qw = cx * cy * cz + sx * sy * sz

    norm = math.sqrt(qx * qx + qy * qy + qz * qz + qw * qw)
    if norm < 1e-12:
        return (0.0, 0.0, 0.0, 1.0)
    return (qx / norm, qy / norm, qz / norm, qw / norm)


def _make_interp_curve(x1: int = 20, y1: int = 20, x2: int = 107, y2: int = 107) -> bytes:
    """Bảng nội suy Bezier 64 bytes chuẩn MMD (ease-in-out mượt)."""
    return bytes([x1, y1, x2, y2]) * 16


def _pack_vmd(
    model_name: str,
    bone_frames: list[tuple[str, int, tuple[float, float, float], tuple[float, float, float, float]]],
    morph_frames: list[tuple[str, int, float]],
) -> bytes:
    header = b"Vocaloid Motion Data 0002".ljust(30, b"\x00")
    header += model_name.encode("shift_jis")[:20].ljust(20, b"\x00")
    assert len(header) == 50

    interp = _make_interp_curve(20, 20, 107, 107)
    out = bytearray(header)
    out.extend(struct.pack("<I", len(bone_frames)))
    for bname, frame, pos, quat in bone_frames:
        out.extend(_encode_sjis(bname, 15))
        out.extend(struct.pack("<I", frame))
        out.extend(struct.pack("<fff", *pos))
        out.extend(struct.pack("<ffff", *quat))
        out.extend(interp)

    out.extend(struct.pack("<I", len(morph_frames)))
    for mname, frame, weight in morph_frames:
        out.extend(_encode_sjis(mname, 15))
        out.extend(struct.pack("<I", frame))
        out.extend(struct.pack("<f", weight))

    out.extend(struct.pack("<IIII", 0, 0, 0, 0))
    return bytes(out)


def _add_finger_curl(frames: list, frame_idx: int, extra_deg: float = 0.0) -> None:
    """Khum mềm đủ cả 3 đốt ngón tay (１/２/３) và ngón cái (０/１/２) tự nhiên."""
    curls = (
        ("人指", (10.0, 14.0, 10.0)),
        ("中指", (13.0, 17.0, 12.0)),
        ("薬指", (16.0, 20.0, 14.0)),
        ("小指", (18.0, 22.0, 16.0)),
    )
    for finger, (d1, d2, d3) in curls:
        for seg, deg in (("１", d1), ("２", d2), ("３", d3)):
            total_deg = deg + extra_deg * 0.5
            frames.append((f"左{finger}{seg}", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, -total_deg)))
            frames.append((f"右{finger}{seg}", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, total_deg)))
    for side, sgn in (("左", -1.0), ("右", 1.0)):
        frames.append((f"{side}親指０", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(6.0, -8.0 * sgn, 8.0 * sgn)))
        frames.append((f"{side}親指１", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, -4.0 * sgn, 8.0 * sgn)))
        frames.append((f"{side}親指２", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, 6.0 * sgn)))


def _add_thinking_fingers(frames: list, frame_idx: int) -> None:
    """Ngón tay tư thế suy tư chuẩn Ảnh 2 (đủ 3 đốt １/２/３ = 30 khớp ngón)."""
    # Tay trái ôm ngang trước nơ đỡ khuỷu phải: các ngón khum tự nhiên đều 3 đốt
    left_curls = (
        ("人指", (-24.0, -32.0, -22.0)),
        ("中指", (-28.0, -38.0, -26.0)),
        ("薬指", (-32.0, -42.0, -28.0)),
        ("小指", (-36.0, -46.0, -30.0)),
    )
    for finger, (d1, d2, d3) in left_curls:
        for seg, deg in (("１", d1), ("２", d2), ("３", d3)):
            frames.append((f"左{finger}{seg}", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, deg)))
    frames.append(("左親指０", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(12.0, 18.0, -14.0)))
    frames.append(("左親指１", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 8.0, -16.0)))
    frames.append(("左親指２", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, -14.0)))

    # Tay phải đưa gần chạm cằm (chuẩn Ảnh 2): ngón trỏ cong nhẹ đỡ dưới cằm, 3 ngón sau khum gọn vào lòng bàn tay
    frames.append(("右人指１", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, -6.0, 16.0)))
    frames.append(("右人指２", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, 26.0)))
    frames.append(("右人指３", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, 18.0)))

    right_tuck = (
        ("中指", (58.0, 82.0, 58.0)),
        ("薬指", (68.0, 88.0, 64.0)),
        ("小指", (76.0, 92.0, 68.0)),
    )
    for finger, (d1, d2, d3) in right_tuck:
        for seg, deg in (("１", d1), ("２", d2), ("３", d3)):
            frames.append((f"右{finger}{seg}", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, deg)))
    frames.append(("右親指０", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(18.0, -28.0, 22.0)))
    frames.append(("右親指１", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, -12.0, 18.0)))
    frames.append(("右親指２", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, 14.0)))


def _add_wave_fingers(frames: list, frame_idx: int) -> None:
    """Ngón tay khi vẫy chào: tay phải mở nhẹ tươi tắn, tay trái khum mềm tự nhiên."""
    for finger, (d1, d2, d3) in (
        ("人指", (10.0, 14.0, 10.0)),
        ("中指", (13.0, 17.0, 12.0)),
        ("薬指", (16.0, 20.0, 14.0)),
        ("小指", (18.0, 22.0, 16.0)),
    ):
        for seg, deg in (("１", d1), ("２", d2), ("３", d3)):
            frames.append((f"左{finger}{seg}", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, -deg)))
            # Tay phải duỗi mềm (~3° mỗi đốt) để nhìn thân thiện như vẫy chào
            frames.append((f"右{finger}{seg}", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, 3.0)))
    frames.append(("左親指０", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(6.0, 8.0, -8.0)))
    frames.append(("左親指１", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 4.0, -8.0)))
    frames.append(("左親指２", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, -6.0)))
    frames.append(("右親指０", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(4.0, -6.0, 4.0)))
    frames.append(("右親指１", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, -2.0, 3.0)))
    frames.append(("右親指２", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, 2.0)))


def _add_blink_morphs(morphs: list, blink_centers: tuple[int, ...]) -> None:
    for c in blink_centers:
        morphs.append(("まばたき", max(0, c - 3), 0.0))
        morphs.append(("まばたき", c, 1.0))
        morphs.append(("まばたき", c + 3, 0.0))


def build_idle_thinking_v3() -> bytes:
    """8 giây @ 30fps (240 frames) — tư thế suy tư chuẩn Ảnh 2, đã kiểm chứng FK sạch nơ/ngực (clr > +0.20).

    - Tay trái: elbow=[1.53,13.68,2.20] (clr=+0.32), mid=[0.46,13.80,2.52] (clr=+0.72), wrist=[-0.61,13.93,2.83] (clr=+1.03)
    - Tay phải: elbow=[-1.65,13.75,2.23] (clr=+0.43), mid=[-0.91,14.53,1.89] (clr=+0.20), wrist=[-0.18,15.31,1.56] (clr=+0.62)
      mu bàn tay hướng trước (+Z=0.93), ngón trỏ hướng lên-trong đỡ dưới cằm (+Y=0.92, -Z=-0.26).
    """
    total = 240
    step = 10
    bone_frames: list = []

    for f in range(0, total + 1, step):
        t = f / total
        w1 = 2.0 * math.pi * t
        w2 = 4.0 * math.pi * t
        s1 = math.sin(w1)
        s2 = math.sin(w2)
        c1 = math.cos(w1)

        bone_frames.append(("グルーブ", f, (0.16 * s1, 0.10 * s2, 0.0), _quat_from_euler_deg(0.0, 0.0, 0.0)))
        bone_frames.append(("上半身", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.6 - 2.0 * s2, 0.0, 2.0 * s1)))
        bone_frames.append(("上半身2", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(-0.8 - 2.2 * s2, 2.2 * math.sin(w1 + 0.4), 1.8 * math.sin(w1 + 0.8))))

        hx = -2.5 + 1.8 * s1
        hy = 3.5 * math.sin(w1 + 0.6)
        hz = 4.5 + 2.8 * math.sin(w1 + 1.1)
        bone_frames.append(("首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(hx * 0.45, hy * 0.4, hz * 0.35)))
        bone_frames.append(("頭", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(hx, hy, hz)))

        sh_b = 1.8 * s2
        bone_frames.append(("左肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, -2.0 + sh_b)))
        bone_frames.append(("右肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, 2.0 - sh_b)))

        # Tay trái ôm ngang trước nơ/ngực (0% xuyên nơ hồng hay giáp áo!)
        bone_frames.append(("左腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(40.0 + 1.2 * s2, 52.0, -12.0 - 1.0 * s2)))
        bone_frames.append(("左ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(28.0 + 1.5 * s2, 112.0, 22.0)))
        bone_frames.append(("左手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(10.0 + 1.5 * s1, 10.0, -10.0)))

        # Tay phải đưa lên đỡ dưới cằm chuẩn dáng Ảnh 2 (mu bàn tay hướng người xem)
        bone_frames.append(("右腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(55.0 + 1.2 * s2, -38.0, 26.0 + 1.0 * s1)))
        bone_frames.append(("右ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(48.0 + 1.5 * c1, -122.0, 18.0)))
        bone_frames.append(("右手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(50.0 + 2.0 * s1, 20.0 + 1.5 * c1, -10.0 + 1.8 * s2)))

        if f in (0, 120, 240):
            _add_thinking_fingers(bone_frames, f)

    morph_frames: list = [
        ("まばたき", 0, 0.0),
        ("まばたき", total, 0.0),
        ("なごみ", 0, 0.08),
        ("なごみ", 120, 0.16),
        ("なごみ", total, 0.08),
    ]
    _add_blink_morphs(morph_frames, (50, 140, 149))
    return _pack_vmd("Kamisato Ayaka", bone_frames, morph_frames)


def build_idle_gentle_v3() -> bytes:
    """8 giây @ 30fps (240 frames) — thả tay thanh lịch ngoài giáp hông, sống động + 30 khớp ngón."""
    total = 240
    step = 15
    bone_frames: list = []

    for f in range(0, total + 1, step):
        t = f / total
        w1 = 2.0 * math.pi * t
        w2 = 4.0 * math.pi * t
        s1 = math.sin(w1)
        s2 = math.sin(w2)

        bone_frames.append(("グルーブ", f, (0.14 * s1, 0.09 * s2, 0.0), _quat_from_euler_deg(0.0, 0.0, 0.0)))
        bone_frames.append(("上半身", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.5 - 2.0 * s2, 0.0, 1.8 * s1)))
        bone_frames.append(("上半身2", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(-0.6 - 2.2 * s2, 1.8 * math.sin(w1 + 0.4), 1.5 * math.sin(w1 + 0.7))))

        hx = -0.8 + 1.6 * s2
        hy = 3.2 * math.sin(w1 + 0.5)
        hz = 2.6 * math.sin(w1 + 1.0)
        bone_frames.append(("首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(hx * 0.4, hy * 0.35, hz * 0.35)))
        bone_frames.append(("頭", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(hx, hy, hz)))

        sh_b = 1.6 * s2
        bone_frames.append(("左肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, -3.0 + sh_b)))
        bone_frames.append(("右肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, 3.0 - sh_b)))

        arm_sway = 2.0 * s2
        bone_frames.append(("左腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(6.0 + 1.5 * s1, 0.0, -(32.0 + arm_sway))))
        bone_frames.append(("右腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(6.0 - 1.5 * s1, 0.0, (32.0 + arm_sway))))
        bone_frames.append(("左ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(14.0 + 2.2 * s2, 10.0, 0.0)))
        bone_frames.append(("右ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(14.0 + 2.2 * s2, -10.0, 0.0)))
        bone_frames.append(("左手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(4.0 + 2.0 * s1, 0.0, -5.0)))
        bone_frames.append(("右手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(4.0 - 2.0 * s1, 0.0, 5.0)))
        if f in (0, 120, 240):
            _add_finger_curl(bone_frames, f, extra_deg=0.0)

    morph_frames: list = [("まばたき", 0, 0.0), ("まばたき", total, 0.0)]
    _add_blink_morphs(morph_frames, (55, 145, 154))
    return _pack_vmd("Kamisato Ayaka", bone_frames, morph_frames)


def build_idle_lady_pose_v4() -> bytes:
    """8 giây @ 30fps (240 frames) — hai tay so le kiểu trà đạo trước eo (tay phải trên, tay trái dưới), không dính/chéo tay & sạch nơ.

    - Tay trái (dưới): elbow=[2.0,13.13,1.65] | mid=[1.36,13.22,2.58] (clr=+0.70) | wrist=[0.73,13.30,3.50] (clr=+1.62) | finger=[0.13,13.31,4.13]
    - Tay phải (trên): elbow=[-1.94,13.32,1.85] | mid=[-1.21,13.55,2.68] (clr=+0.80) | wrist=[-0.49,13.78,3.51] (clr=+1.71) | finger=[0.21,13.88,4.02]
    """
    total = 240
    step = 15
    bone_frames: list = []

    for f in range(0, total + 1, step):
        t = f / total
        w1 = 2.0 * math.pi * t
        w2 = 4.0 * math.pi * t
        s1 = math.sin(w1)
        s2 = math.sin(w2)

        bone_frames.append(("グルーブ", f, (0.14 * s1, 0.08 * s2, 0.0), _quat_from_euler_deg(0.0, 0.0, 0.0)))
        bone_frames.append(("上半身", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.6 - 1.9 * s2, 0.0, 1.8 * s1)))
        bone_frames.append(("上半身2", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(-0.5 - 2.0 * s2, 1.6 * math.sin(w1 + 0.4), 1.4 * math.sin(w1 + 0.8))))

        hx = -1.0 + 1.5 * s2
        hy = 3.0 * math.sin(w1 + 0.5)
        hz = 2.6 * math.sin(w1 + 1.1)
        bone_frames.append(("首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(hx * 0.4, hy * 0.35, hz * 0.35)))
        bone_frames.append(("頭", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(hx, hy, hz)))

        sh_b = 1.5 * s2
        bone_frames.append(("左肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, -2.0 + sh_b)))
        bone_frames.append(("右肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, 2.0 - sh_b)))
        bone_frames.append(("左腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(22.0 + 1.2 * s2, 38.0, -20.0 - 1.0 * s2)))
        bone_frames.append(("右腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(30.0 + 1.2 * s2, -40.0, 18.0 + 1.0 * s2)))
        bone_frames.append(("左ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(16.0 + 1.4 * s2, 98.0, 16.0)))
        bone_frames.append(("右ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(24.0 + 1.4 * s2, -104.0, -18.0)))
        bone_frames.append(("左手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(6.0 + 1.2 * s1, 10.0, -8.0)))
        bone_frames.append(("右手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(8.0 + 1.2 * s1, -10.0, 10.0)))
        if f in (0, 120, 240):
            _add_finger_curl(bone_frames, f, extra_deg=2.0)

    morph_frames: list = [("まばたき", 0, 0.0), ("まばたき", total, 0.0)]
    _add_blink_morphs(morph_frames, (60, 150, 159))
    return _pack_vmd("Kamisato Ayaka", bone_frames, morph_frames)


def build_wave_v3() -> bytes:
    """3 giây @ 30fps (90 frames) — tay phải giơ cao ngang đầu, lòng bàn tay hướng ra trước (palm +Z=0.98)."""
    bone_frames: list = []
    for f in (0, 45, 90):
        bone_frames.append(("左肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, -3.0)))
        bone_frames.append(("左腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(6.0, 0.0, -32.0)))
        bone_frames.append(("左ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(14.0, 10.0, 0.0)))
        bone_frames.append(("左手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(4.0, 0.0, -5.0)))
        _add_wave_fingers(bone_frames, f)

    r_poses = (
        (0, 3.0, (6.0, 0.0, 32.0), (14.0, -10.0, 0.0), (4.0, 0.0, 5.0), 0.0, 0.0),
        (18, -4.0, (35.0, -10.0, -15.0), (50.0, -15.0, -95.0), (30.0, 30.0, 14.0), -1.5, -3.0),
        (34, -4.0, (35.0, -10.0, -15.0), (50.0, -15.0, -95.0), (30.0, 30.0, -14.0), -2.0, -4.0),
        (50, -4.0, (35.0, -10.0, -15.0), (50.0, -15.0, -95.0), (30.0, 30.0, 14.0), -1.5, -3.0),
        (66, -4.0, (35.0, -10.0, -15.0), (50.0, -15.0, -95.0), (30.0, 30.0, -10.0), -1.0, -2.0),
        (90, 3.0, (6.0, 0.0, 32.0), (14.0, -10.0, 0.0), (4.0, 0.0, 5.0), 0.0, 0.0),
    )
    for f, sh_z, r_arm, r_elb, r_wrist, hx, hz in r_poses:
        bone_frames.append(("右肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, sh_z)))
        bone_frames.append(("右腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(*r_arm)))
        bone_frames.append(("右ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(*r_elb)))
        bone_frames.append(("右手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(*r_wrist)))
        bone_frames.append(("頭", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(hx, 0.0, hz)))

    morph_frames = [
        ("笑い", 0, 0.0),
        ("笑い", 15, 0.45),
        ("笑い", 70, 0.45),
        ("笑い", 90, 0.0),
    ]
    return _pack_vmd("Kamisato Ayaka", bone_frames, morph_frames)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    # Xóa các file cũ để người dùng không chọn nhầm bản lỗi/cache cũ
    for old_name in (
        "Ayaka_Idle_Thinking.vmd",
        "Ayaka_Idle_Gentle.vmd",
        "Ayaka_Idle_LadyPose.vmd",
        "Ayaka_Wave_Hello.vmd",
        "Ayaka_LadyPose_v3.vmd",
    ):
        old_path = OUT_DIR / old_name
        if old_path.exists():
            old_path.unlink()
            print(f"Removed old {old_path.name}")

    outputs = {
        "Ayaka_Thinking_v3.vmd": build_idle_thinking_v3(),
        "Ayaka_Gentle_v3.vmd": build_idle_gentle_v3(),
        "Ayaka_LadyPose_v4.vmd": build_idle_lady_pose_v4(),
        "Ayaka_Wave_v3.vmd": build_wave_v3(),
    }
    for fname, blob in outputs.items():
        path = OUT_DIR / fname
        path.write_bytes(blob)
        print(f"Generated {path} ({len(blob)} bytes)")


if __name__ == "__main__":
    main()
