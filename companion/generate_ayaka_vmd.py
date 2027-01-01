"""Tạo bộ 9 file chuyển động MMD chuẩn nhị phân (.vmd v2) cho cả 2 model chính chủ Kamisato Ayaka.

Đầu ra lưu vào `companion/models/` (luôn đổi hậu tố phiên bản để AIRI không nạp nhầm cache cũ trong IndexedDB):
- Idle lặp kín (8s @ 30fps):
  1. Ayaka_Thinking_v4.vmd  — Tư thế suy tư ôm sát giáp ngực (0% lơ lửng, 0% xuyên nơ/áo), đủ 30 khớp ngón `１/２/３`.
  2. Ayaka_LadyPose_v5.vmd  — Hai tay đặt so le kiểu trà đạo ôm sát giáp trước eo (tay phải trên, tay trái dưới).
  3. Ayaka_Gentle_v3.vmd    — Đứng nghỉ tự nhiên, hạ tay ngoài giáp hông, lắc người số 8 & nhịp thở rõ.
- Cử chỉ 1 lần (one-shot, đủ 30 khớp ngón tay & chỉ dùng morph chung của cả Base và Springbloom Missive):
  4. Ayaka_Wave_v3.vmd      — Tay phải giơ cao ngang đầu vẫy chào dịu dàng (3s).
  5. Ayaka_Happy_v1.vmd     — Vui mừng nhún nhẹ, mắt sao & nụ cười rạng rỡ (3s).
  6. Ayaka_Curious_v1.vmd   — Nghiêng đầu tò mò 14°, tay phải khẽ đưa gần má (3s).
  7. Ayaka_Surprised_v1.vmd — Bất ngờ ngả nhẹ ra sau, mắt mở tròn `びっくり` (2.5s).
  8. Ayaka_Bow_v1.vmd       — Cúi chào kiểu trà đạo Inazuma thanh lịch (3.5s).
  9. Ayaka_Nod_v1.vmd       — Gật đầu lắng nghe dịu dàng 2 nhịp (2s).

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
    """Ngón tay tư thế suy tư (đủ 3 đốt １/２/３ = 30 khớp ngón)."""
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
            frames.append((f"右{finger}{seg}", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, 3.0)))
    frames.append(("左親指０", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(6.0, 8.0, -8.0)))
    frames.append(("左親指１", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 4.0, -8.0)))
    frames.append(("左親指２", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, -6.0)))
    frames.append(("右親指０", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(4.0, -6.0, 4.0)))
    frames.append(("右親指１", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, -2.0, 3.0)))
    frames.append(("右親指２", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, 2.0)))


def build_idle_thinking_v5(root_offset: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> bytes:
    """8 giây @ 30fps (240 frames) — tư thế suy tư ôm sát giáp ngực (bỏ morph mắt tránh chồng auto-blink của AIRI)."""
    total = 240
    step = 10
    bone_frames: list = []

    if root_offset != (0.0, 0.0, 0.0):
        zero_q = _quat_from_euler_deg(0.0, 0.0, 0.0)
        bone_frames.append(("全ての親", 0, root_offset, zero_q))
        bone_frames.append(("全ての親", total, root_offset, zero_q))

    for f in range(0, total + 1, step):
        t = f / total
        w1 = 2.0 * math.pi * t
        w2 = 4.0 * math.pi * t
        s1 = math.sin(w1)
        s2 = math.sin(w2)
        c1 = math.cos(w1)

        bone_frames.append(("グルーブ", f, (0.14 * s1, 0.09 * s2, 0.0), _quat_from_euler_deg(0.0, 0.0, 0.0)))
        bone_frames.append(("上半身", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.6 - 1.8 * s2, 0.0, 1.8 * s1)))
        bone_frames.append(("上半身2", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(-0.8 - 2.0 * s2, 2.0 * math.sin(w1 + 0.4), 1.6 * math.sin(w1 + 0.8))))

        hx = -2.5 + 1.6 * s1
        hy = 3.2 * math.sin(w1 + 0.6)
        hz = 4.5 + 2.5 * math.sin(w1 + 1.1)
        bone_frames.append(("首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(hx * 0.45, hy * 0.4, hz * 0.35)))
        bone_frames.append(("頭", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(hx, hy, hz)))

        sh_b = 1.5 * s2
        bone_frames.append(("左肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, -2.0 + sh_b)))
        bone_frames.append(("右肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, 2.0 - sh_b)))

        # Tay trái hạ thấp & mở rộng hơn để tách hẳn khỏi khuỷu tay phải (0% xuyên ống tay áo)
        bone_frames.append(("左腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(16.0 + 1.0 * s2, 26.0, -36.0 - 0.8 * s2)))
        bone_frames.append(("左ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(12.0 + 1.2 * s2, 92.0, 6.0)))
        bone_frames.append(("左手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(6.0 + 1.0 * s1, 6.0, -6.0)))

        # Tay phải nâng cao & đưa ra trước cằm thanh lịch, tách rõ cả X lẫn Z so với tay trái
        bone_frames.append(("右腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(50.0 + 1.0 * s2, -22.0, 26.0 + 0.8 * s1)))
        bone_frames.append(("右ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(50.0 + 1.2 * c1, -102.0, 14.0)))
        bone_frames.append(("右手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(44.0 + 1.8 * s1, 18.0 + 1.2 * c1, -10.0 + 1.4 * s2)))

        if f in (0, 120, 240):
            _add_thinking_fingers(bone_frames, f)

    morph_frames: list = [
        ("口角上げ", 0, 0.14),
        ("口角上げ", 120, 0.22),
        ("口角上げ", total, 0.14),
    ]
    return _pack_vmd("Kamisato Ayaka", bone_frames, morph_frames)


def build_idle_thinking_halfbody_v1() -> bytes:
    """8 giây @ 30fps — giống Thinking_v5 nhưng cố định khung nửa thân trên qua 全ての親 (vượt frameCamera của AIRI)."""
    return build_idle_thinking_v5(root_offset=(0.0, -5.0, -22.0))


def build_idle_gentle_v4() -> bytes:
    """8 giây @ 30fps (240 frames) — thả tay thanh lịch ngoài giáp hông, sống động + 30 khớp ngón (an toàn mắt)."""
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

    morph_frames: list = [
        ("口角上げ", 0, 0.12),
        ("口角上げ", 120, 0.18),
        ("口角上げ", total, 0.12),
    ]
    return _pack_vmd("Kamisato Ayaka", bone_frames, morph_frames)


def build_idle_lady_pose_v6() -> bytes:
    """8 giây @ 30fps (240 frames) — hai tay đặt so le kiểu trà đạo ôm sát giáp trước eo (an toàn mắt)."""
    total = 240
    step = 15
    bone_frames: list = []

    for f in range(0, total + 1, step):
        t = f / total
        w1 = 2.0 * math.pi * t
        w2 = 4.0 * math.pi * t
        s1 = math.sin(w1)
        s2 = math.sin(w2)

        bone_frames.append(("グルーブ", f, (0.12 * s1, 0.08 * s2, 0.0), _quat_from_euler_deg(0.0, 0.0, 0.0)))
        bone_frames.append(("上半身", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.6 - 1.8 * s2, 0.0, 1.6 * s1)))
        bone_frames.append(("上半身2", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(-0.5 - 1.9 * s2, 1.5 * math.sin(w1 + 0.4), 1.3 * math.sin(w1 + 0.8))))

        hx = -1.0 + 1.4 * s2
        hy = 2.8 * math.sin(w1 + 0.5)
        hz = 2.4 * math.sin(w1 + 1.1)
        bone_frames.append(("首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(hx * 0.4, hy * 0.35, hz * 0.35)))
        bone_frames.append(("頭", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(hx, hy, hz)))

        sh_b = 1.4 * s2
        bone_frames.append(("左肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, -2.0 + sh_b)))
        bone_frames.append(("右肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, 2.0 - sh_b)))
        bone_frames.append(("左腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(20.0 + 1.0 * s2, 16.0, -28.0 - 0.8 * s2)))
        bone_frames.append(("右腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(38.0 + 1.0 * s2, -22.0, 22.0 + 0.8 * s2)))
        bone_frames.append(("左ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(18.0 + 1.2 * s2, 88.0, 4.0)))
        bone_frames.append(("右ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(30.0 + 1.2 * s2, -92.0, -8.0)))
        bone_frames.append(("左手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(6.0 + 1.0 * s1, 10.0, -8.0)))
        bone_frames.append(("右手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(8.0 + 1.0 * s1, -10.0, 10.0)))
        if f in (0, 120, 240):
            _add_finger_curl(bone_frames, f, extra_deg=2.0)

    morph_frames: list = [
        ("口角上げ", 0, 0.12),
        ("口角上げ", 120, 0.18),
        ("口角上げ", total, 0.12),
    ]
    return _pack_vmd("Kamisato Ayaka", bone_frames, morph_frames)


def build_wave_v4() -> bytes:
    """3 giây @ 30fps (90 frames) — tay phải giơ cao ngang đầu, lòng bàn tay hướng ra trước (an toàn mắt)."""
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
        ("口角上げ", 0, 0.0),
        ("口角上げ", 15, 0.50),
        ("口角上げ", 70, 0.50),
        ("口角上げ", 90, 0.0),
        ("にこり", 0, 0.0),
        ("にこり", 15, 0.35),
        ("にこり", 70, 0.35),
        ("にこり", 90, 0.0),
    ]
    return _pack_vmd("Kamisato Ayaka", bone_frames, morph_frames)


def build_happy_v2() -> bytes:
    """3 giây @ 30fps (90 frames) — vui mừng nhún nhẹ, hai tay nâng nhẹ trước ngực, mắt sao rạng rỡ (an toàn mắt)."""
    bone_frames: list = []
    poses = (
        (0, 0.0, 0.0, 0.0, 0.0, (6.0, 0.0, -32.0), (14.0, 10.0, 0.0), (6.0, 0.0, 32.0), (14.0, -10.0, 0.0)),
        (16, 0.22, -2.5, -2.0, -5.0, (24.0, 10.0, -24.0), (46.0, 54.0, 14.0), (24.0, -10.0, 24.0), (46.0, -54.0, -14.0)),
        (34, 0.08, 1.0, 2.0, 5.0, (26.0, 10.0, -22.0), (48.0, 56.0, 14.0), (26.0, -10.0, 22.0), (48.0, -56.0, -14.0)),
        (52, 0.22, -2.0, -2.0, -4.0, (24.0, 10.0, -24.0), (46.0, 54.0, 14.0), (24.0, -10.0, 24.0), (46.0, -54.0, -14.0)),
        (72, 0.06, 0.0, 0.0, 2.0, (18.0, 8.0, -28.0), (30.0, 36.0, 8.0), (18.0, -8.0, 28.0), (30.0, -36.0, -8.0)),
        (90, 0.0, 0.0, 0.0, 0.0, (6.0, 0.0, -32.0), (14.0, 10.0, 0.0), (6.0, 0.0, 32.0), (14.0, -10.0, 0.0)),
    )
    for f, gy, body_rx, hx, hz, l_arm, l_elb, r_arm, r_elb in poses:
        bone_frames.append(("グルーブ", f, (0.0, gy, 0.0), _quat_from_euler_deg(0.0, 0.0, 0.0)))
        bone_frames.append(("上半身2", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(body_rx, 0.0, hz * 0.35)))
        bone_frames.append(("首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(hx * 0.4, 0.0, hz * 0.4)))
        bone_frames.append(("頭", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(hx, 0.0, hz)))
        bone_frames.append(("左肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, -2.0)))
        bone_frames.append(("右肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, 2.0)))
        bone_frames.append(("左腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(*l_arm)))
        bone_frames.append(("左ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(*l_elb)))
        bone_frames.append(("左手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(6.0, 8.0, -6.0)))
        bone_frames.append(("右腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(*r_arm)))
        bone_frames.append(("右ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(*r_elb)))
        bone_frames.append(("右手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(6.0, -8.0, 6.0)))
        if f in (0, 45 if False else 34, 90):
            _add_finger_curl(bone_frames, f, extra_deg=-4.0)

    morph_frames = [
        ("口角上げ", 0, 0.0), ("口角上げ", 15, 0.65), ("口角上げ", 70, 0.65), ("口角上げ", 90, 0.0),
        ("にこり", 0, 0.0), ("にこり", 15, 0.45), ("にこり", 70, 0.45), ("にこり", 90, 0.0),
        ("星目", 0, 0.0), ("星目", 15, 0.35), ("星目", 70, 0.35), ("星目", 90, 0.0),
    ]
    return _pack_vmd("Kamisato Ayaka", bone_frames, morph_frames)


def build_curious_v2() -> bytes:
    """3 giây @ 30fps (90 frames) — nghiêng đầu tò mò 14°, tay phải khẽ đưa gần má (an toàn mắt)."""
    bone_frames: list = []
    poses = (
        (0, 0.0, 0.0, 0.0, (6.0, 0.0, 32.0), (14.0, -10.0, 0.0), (4.0, 0.0, 5.0)),
        (22, 14.0, -2.5, 4.0, (44.0, -28.0, 26.0), (42.0, -120.0, 14.0), (38.0, 18.0, -8.0)),
        (60, 13.0, -2.0, 5.0, (44.0, -28.0, 26.0), (42.0, -120.0, 14.0), (36.0, 16.0, -6.0)),
        (90, 0.0, 0.0, 0.0, (6.0, 0.0, 32.0), (14.0, -10.0, 0.0), (4.0, 0.0, 5.0)),
    )
    for f, hz, hx, hy, r_arm, r_elb, r_wr in poses:
        bone_frames.append(("上半身2", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(-0.5, hy * 0.4, hz * 0.2)))
        bone_frames.append(("首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(hx * 0.4, hy * 0.4, hz * 0.45)))
        bone_frames.append(("頭", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(hx, hy, hz * 0.55)))
        bone_frames.append(("左肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, -3.0)))
        bone_frames.append(("左腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(6.0, 0.0, -32.0)))
        bone_frames.append(("左ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(14.0, 10.0, 0.0)))
        bone_frames.append(("左手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(4.0, 0.0, -5.0)))
        bone_frames.append(("右肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, 2.0)))
        bone_frames.append(("右腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(*r_arm)))
        bone_frames.append(("右ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(*r_elb)))
        bone_frames.append(("右手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(*r_wr)))
        if f in (0, 22, 90):
            _add_finger_curl(bone_frames, f, extra_deg=0.0)

    morph_frames = [
        ("口角上げ", 0, 0.0), ("口角上げ", 20, 0.18), ("口角上げ", 65, 0.18), ("口角上げ", 90, 0.0),
        ("上", 0, 0.0), ("上", 20, 0.35), ("上", 65, 0.35), ("上", 90, 0.0),
    ]
    return _pack_vmd("Kamisato Ayaka", bone_frames, morph_frames)


def build_surprised_v1() -> bytes:
    """2.5 giây @ 30fps (75 frames) — bất ngờ ngả nhẹ ra sau, hai tay nâng nhẹ ra ngoài ngực."""
    bone_frames: list = []
    poses = (
        (0, 0.0, 0.0, (6.0, 0.0, -32.0), (14.0, 10.0, 0.0), (6.0, 0.0, 32.0), (14.0, -10.0, 0.0)),
        (10, 0.16, -5.0, (24.0, 16.0, -24.0), (38.0, 72.0, 14.0), (24.0, -16.0, 24.0), (38.0, -72.0, -14.0)),
        (36, 0.08, -4.0, (22.0, 16.0, -24.0), (36.0, 70.0, 14.0), (22.0, -16.0, 24.0), (36.0, -70.0, -14.0)),
        (75, 0.0, 0.0, (6.0, 0.0, -32.0), (14.0, 10.0, 0.0), (6.0, 0.0, 32.0), (14.0, -10.0, 0.0)),
    )
    for f, gy, body_rx, l_arm, l_elb, r_arm, r_elb in poses:
        bone_frames.append(("グルーブ", f, (0.0, gy, 0.0), _quat_from_euler_deg(0.0, 0.0, 0.0)))
        bone_frames.append(("上半身", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(body_rx, 0.0, 0.0)))
        bone_frames.append(("首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(body_rx * 0.4, 0.0, 0.0)))
        bone_frames.append(("頭", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(-body_rx * 0.3, 0.0, 0.0)))
        bone_frames.append(("左肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, -2.0)))
        bone_frames.append(("右肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, 2.0)))
        bone_frames.append(("左腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(*l_arm)))
        bone_frames.append(("左ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(*l_elb)))
        bone_frames.append(("左手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(4.0, 4.0, -4.0)))
        bone_frames.append(("右腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(*r_arm)))
        bone_frames.append(("右ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(*r_elb)))
        bone_frames.append(("右手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(4.0, -4.0, 4.0)))
        if f in (0, 10, 75):
            _add_finger_curl(bone_frames, f, extra_deg=-8.0)

    morph_frames = [
        ("びっくり", 0, 0.0), ("びっくり", 8, 0.85), ("びっくり", 45, 0.85), ("びっくり", 75, 0.0),
        ("お", 0, 0.0), ("お", 8, 0.45), ("お", 40, 0.40), ("お", 75, 0.0),
    ]
    return _pack_vmd("Kamisato Ayaka", bone_frames, morph_frames)


def build_bow_v2() -> bytes:
    """3.5 giây @ 30fps (105 frames) — cúi chào trà đạo Inazuma thanh lịch (hai tay LadyPose_v5, an toàn mắt)."""
    bone_frames: list = []
    poses = (
        (0, 0.0, 0.0, 0.0),
        (28, 18.0, 14.0, 10.0),
        (64, 18.0, 14.0, 10.0),
        (105, 0.0, 0.0, 0.0),
    )
    for f, u1_rx, u2_rx, h_rx in poses:
        bone_frames.append(("上半身", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(u1_rx, 0.0, 0.0)))
        bone_frames.append(("上半身2", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(u2_rx, 0.0, 0.0)))
        bone_frames.append(("首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(h_rx * 0.4, 0.0, 0.0)))
        bone_frames.append(("頭", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(h_rx * 0.6, 0.0, 0.0)))
        bone_frames.append(("左肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, -2.0)))
        bone_frames.append(("右肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, 2.0)))
        bone_frames.append(("左腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(20.0, 16.0, -28.0)))
        bone_frames.append(("右腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(38.0, -22.0, 22.0)))
        bone_frames.append(("左ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(18.0, 88.0, 4.0)))
        bone_frames.append(("右ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(30.0, -92.0, -8.0)))
        bone_frames.append(("左手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(6.0, 10.0, -8.0)))
        bone_frames.append(("右手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(8.0, -10.0, 10.0)))
        if f in (0, 28, 105):
            _add_finger_curl(bone_frames, f, extra_deg=2.0)

    morph_frames = [
        ("にこり", 0, 0.0), ("にこり", 22, 0.35), ("にこり", 72, 0.35), ("にこり", 105, 0.0),
        ("口角上げ", 0, 0.0), ("口角上げ", 22, 0.20), ("口角上げ", 72, 0.20), ("口角上げ", 105, 0.0),
    ]
    return _pack_vmd("Kamisato Ayaka", bone_frames, morph_frames)


def build_nod_v1() -> bytes:
    """2 giây @ 30fps (60 frames) — gật đầu lắng nghe dịu dàng 2 nhịp."""
    bone_frames: list = []
    nods = ((0, 0.0), (12, 10.0), (24, -1.5), (38, 9.0), (52, 0.0), (60, 0.0))
    for f, hx in nods:
        bone_frames.append(("首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(hx * 0.45, 0.0, 0.0)))
        bone_frames.append(("頭", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(hx * 0.65, 0.0, 0.0)))
        bone_frames.append(("左肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, -3.0)))
        bone_frames.append(("右肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, 3.0)))
        bone_frames.append(("左腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(6.0, 0.0, -32.0)))
        bone_frames.append(("右腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(6.0, 0.0, 32.0)))
        bone_frames.append(("左ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(14.0, 10.0, 0.0)))
        bone_frames.append(("右ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(14.0, -10.0, 0.0)))
        bone_frames.append(("左手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(4.0, 0.0, -5.0)))
        bone_frames.append(("右手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(4.0, 0.0, 5.0)))
        if f in (0, 24, 60):
            _add_finger_curl(bone_frames, f, extra_deg=0.0)

    morph_frames = [
        ("にこり", 0, 0.0), ("にこり", 12, 0.45), ("にこり", 46, 0.45), ("にこり", 60, 0.0),
    ]
    return _pack_vmd("Kamisato Ayaka", bone_frames, morph_frames)


def _quat_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def _quat_rot(q, v):
    vx, vy, vz = v
    qx, qy, qz, qw = q
    tx = 2.0 * (qy * vz - qz * vy)
    ty = 2.0 * (qz * vx - qx * vz)
    tz = 2.0 * (qx * vy - qy * vx)
    return (
        vx + qw * tx + (qy * tz - qz * ty),
        vy + qw * ty + (qz * tx - qx * tz),
        vz + qw * tz + (qx * ty - qy * tx),
    )


def _seg_dist_3d(p1, p2, q1, q2) -> float:
    """Khoảng cách ngắn nhất giữa 2 đoạn thẳng 3D (p1-p2) và (q1-q2)."""
    u = (p2[0] - p1[0], p2[1] - p1[1], p2[2] - p1[2])
    v = (q2[0] - q1[0], q2[1] - q1[1], q2[2] - q1[2])
    w = (p1[0] - q1[0], p1[1] - q1[1], p1[2] - q1[2])
    a = u[0] * u[0] + u[1] * u[1] + u[2] * u[2]
    b = u[0] * v[0] + u[1] * v[1] + u[2] * v[2]
    c = v[0] * v[0] + v[1] * v[1] + v[2] * v[2]
    d = u[0] * w[0] + u[1] * w[1] + u[2] * w[2]
    e = v[0] * w[0] + v[1] * w[1] + v[2] * w[2]
    denom = a * c - b * b
    if denom < 1e-8:
        sc = 0.0
        tc = max(0.0, min(1.0, e / c if c > 1e-8 else 0.0))
    else:
        sc = max(0.0, min(1.0, (b * e - c * d) / denom))
        tc = max(0.0, min(1.0, (a * e - b * d) / denom))
    dx = w[0] + sc * u[0] - tc * v[0]
    dy = w[1] + sc * u[1] - tc * v[1]
    dz = w[2] + sc * u[2] - tc * v[2]
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def verify_vmd_arm_clearance(blob: bytes, min_allowed: float = 0.70) -> float:
    """Kiểm tra Forward Kinematics 3D từ dữ liệu xương thực của KamisatoAyaka.vrm (đơn vị MMD, 1m = 10)."""
    count = struct.unpack_from("<I", blob, 50)[0]
    offset = 54
    tracks: dict[str, dict[int, tuple[float, float, float, float]]] = {}
    frames: set[int] = set()
    for _ in range(count):
        raw_name = blob[offset:offset + 15].split(b"\x00", 1)[0]
        bname = raw_name.decode("shift_jis", errors="ignore")
        frame = struct.unpack_from("<I", blob, offset + 15)[0]
        quat = struct.unpack_from("<ffff", blob, offset + 31)
        offset += 111
        if bname in ("左腕", "左ひじ", "右腕", "右ひじ"):
            tracks.setdefault(bname, {})[frame] = quat
            frames.add(frame)

    def _get_q(name: str, f: int):
        d = tracks.get(name) or {}
        if f in d:
            return d[f]
        keys = sorted(d.keys())
        if not keys:
            return (0.0, 0.0, 0.0, 1.0)
        nearest = min(keys, key=lambda k: abs(k - f))
        return d[nearest]

    # Tỉ lệ xương thực từ KamisatoAyaka.vrm: vai x=±0.966, cánh tay trên=2.14, cẳng tay=1.74 (MMD units)
    upper_len, fore_len = 2.14, 1.74
    sh_x = 0.966
    min_dist = 999.0
    for f in sorted(frames):
        lq1 = _get_q("左腕", f)
        lq2 = _quat_mul(lq1, _get_q("左ひじ", f))
        rq1 = _get_q("右腕", f)
        rq2 = _quat_mul(rq1, _get_q("右ひじ", f))

        l_sh = (sh_x, 0.0, 0.0)
        l_u = _quat_rot(lq1, (upper_len, 0.0, 0.0))
        l_el = (l_sh[0] + l_u[0], l_sh[1] + l_u[1], l_sh[2] + l_u[2])
        l_f = _quat_rot(lq2, (fore_len, 0.0, 0.0))
        l_ha = (l_el[0] + l_f[0], l_el[1] + l_f[1], l_el[2] + l_f[2])

        r_sh = (-sh_x, 0.0, 0.0)
        r_u = _quat_rot(rq1, (-upper_len, 0.0, 0.0))
        r_el = (r_sh[0] + r_u[0], r_sh[1] + r_u[1], r_sh[2] + r_u[2])
        r_f = _quat_rot(rq2, (-fore_len, 0.0, 0.0))
        r_ha = (r_el[0] + r_f[0], r_el[1] + r_f[1], r_el[2] + r_f[2])

        dist = _seg_dist_3d(l_el, l_ha, r_el, r_ha)
        if dist < min_dist:
            min_dist = dist
    if min_dist < min_allowed:
        raise AssertionError(f"Arm clearance too tight: min_dist={min_dist:.3f} < {min_allowed}")
    return min_dist


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    # Xóa các file cũ để người dùng không chọn nhầm bản lỗi/cache cũ trong IndexedDB
    for old_name in (
        "Ayaka_Idle_Thinking.vmd",
        "Ayaka_Idle_Gentle.vmd",
        "Ayaka_Idle_LadyPose.vmd",
        "Ayaka_Wave_Hello.vmd",
        "Ayaka_Thinking_v3.vmd",
        "Ayaka_Thinking_v4.vmd",
        "Ayaka_Thinking_v5.vmd",
        "Ayaka_Thinking_HalfBody_v1.vmd",
        "Ayaka_LadyPose_v3.vmd",
        "Ayaka_LadyPose_v4.vmd",
        "Ayaka_LadyPose_v5.vmd",
        "Ayaka_LadyPose_v6.vmd",
        "Ayaka_Gentle_v3.vmd",
        "Ayaka_Wave_v3.vmd",
        "Ayaka_Happy_v1.vmd",
        "Ayaka_Happy_v2.vmd",
        "Ayaka_Curious_v1.vmd",
        "Ayaka_Bow_v1.vmd",
        "Ayaka_Bow_v2.vmd",
    ):
        old_path = OUT_DIR / old_name
        if old_path.exists():
            old_path.unlink()
            print(f"Removed old {old_path.name}")

    outputs = {
        "Ayaka_Thinking_v6.vmd": build_idle_thinking_v5(),
        "Ayaka_Thinking_HalfBody_v2.vmd": build_idle_thinking_halfbody_v1(),
        "Ayaka_LadyPose_v7.vmd": build_idle_lady_pose_v6(),
        "Ayaka_Gentle_v4.vmd": build_idle_gentle_v4(),
        "Ayaka_Wave_v4.vmd": build_wave_v4(),
        "Ayaka_Happy_v3.vmd": build_happy_v2(),
        "Ayaka_Curious_v2.vmd": build_curious_v2(),
        "Ayaka_Surprised_v1.vmd": build_surprised_v1(),
        "Ayaka_Bow_v3.vmd": build_bow_v2(),
        "Ayaka_Nod_v1.vmd": build_nod_v1(),
    }
    for fname, blob in outputs.items():
        min_d = verify_vmd_arm_clearance(blob, min_allowed=0.70)
        path = OUT_DIR / fname
        path.write_bytes(blob)
        print(f"Generated {path.name} ({len(blob)} bytes, min_arm_dist={min_d:.3f})")


if __name__ == "__main__":
    main()
