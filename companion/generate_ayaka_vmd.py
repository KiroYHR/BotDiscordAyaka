"""Tạo 3 file chuyển động MMD chuẩn nhị phân (.vmd v2) cho cả 2 model chính chủ Kamisato Ayaka.

Đầu ra lưu vào `companion/models/`:
1. Ayaka_Idle_Gentle.vmd    — Đứng nghỉ tự nhiên, hạ tay ngoài giáp hông, nhịp thở êm & chớp mắt (6s lặp kín).
2. Ayaka_Idle_LadyPose.vmd  — Tư thế tiểu thư Inazuma đặt nhẹ hai tay phía trước, 0% chạm giáp (6s lặp kín).
3. Ayaka_Wave_Hello.vmd     — Vẫy tay phải chào dịu dàng 2 nhịp + mỉm cười nhẹ (3s cử chỉ 1 lần).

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
    c = bytes([x1, y1, x2, y2])
    return c * 16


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

    # camera=0, light=0, shadow=0, ik=0
    out.extend(struct.pack("<IIII", 0, 0, 0, 0))
    return bytes(out)


def _add_finger_curl(frames: list, frame_idx: int, extra_deg: float = 0.0) -> None:
    """Khum nhẹ các ngón tay tự nhiên (không xòe cứng như tượng)."""
    curls = (
        ("人指１", 12.0 + extra_deg),
        ("中指１", 15.0 + extra_deg),
        ("薬指１", 18.0 + extra_deg),
        ("小指１", 20.0 + extra_deg),
    )
    for finger, deg in curls:
        frames.append((f"左{finger}", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, -deg)))
        frames.append((f"右{finger}", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, deg)))
    frames.append(("左親指０", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(6.0, 8.0, -8.0)))
    frames.append(("右親指０", frame_idx, (0.0, 0.0, 0.0), _quat_from_euler_deg(6.0, -8.0, 8.0)))


def _add_blink_morphs(morphs: list, blink_centers: tuple[int, ...]) -> None:
    for c in blink_centers:
        morphs.append(("まばたき", max(0, c - 3), 0.0))
        morphs.append(("まばたき", c, 1.0))
        morphs.append(("まばたき", c + 4, 0.0))


def build_idle_gentle() -> bytes:
    """6 giây @ 30fps (180 frames) lặp kín — hạ tay thanh lịch ngoài giáp hông + nhịp thở nhẹ."""
    bone_frames: list = []
    # (frame, breath_y, spine_x, chest_x, arm_drop_extra, elbow_bend, shoulder_z, head_x, head_z)
    poses = (
        (0, 0.0, 0.5, 0.0, 0.0, 14.0, 3.0, 0.0, 0.0),
        (45, 0.08, -1.2, -1.5, 1.0, 15.5, 2.2, -1.0, 1.2),
        (90, 0.0, 0.5, 0.0, 0.0, 14.0, 3.0, 0.0, 0.0),
        (135, 0.08, -1.2, -1.5, 1.0, 15.5, 2.2, -0.8, -1.2),
        (180, 0.0, 0.5, 0.0, 0.0, 14.0, 3.0, 0.0, 0.0),
    )
    for f, by, sx, cx, ad, eb, sh, hx, hz in poses:
        bone_frames.append(("グルーブ", f, (0.0, by, 0.0), _quat_from_euler_deg(0.0, 0.0, 0.0)))
        bone_frames.append(("上半身", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(sx, 0.0, 0.0)))
        bone_frames.append(("上半身2", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(cx, 0.0, 0.0)))
        bone_frames.append(("首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(hx * 0.4, 0.0, hz * 0.3)))
        bone_frames.append(("頭", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(hx, 0.0, hz)))
        bone_frames.append(("左肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, -sh)))
        bone_frames.append(("右肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, sh)))
        # Hạ tay 32 độ từ A-pose (còn ~21 độ ngoài váy -> không xuyên giáp hông!)
        bone_frames.append(("左腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(6.0, 0.0, -(32.0 + ad))))
        bone_frames.append(("右腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(6.0, 0.0, (32.0 + ad))))
        bone_frames.append(("左ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(eb, 10.0, 0.0)))
        bone_frames.append(("右ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(eb, -10.0, 0.0)))
        bone_frames.append(("左手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(4.0, 0.0, -5.0)))
        bone_frames.append(("右手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(4.0, 0.0, 5.0)))
        if f in (0, 90, 180):
            _add_finger_curl(bone_frames, f, extra_deg=0.0)

    morph_frames: list = [("まばたき", 0, 0.0), ("まばたき", 180, 0.0)]
    _add_blink_morphs(morph_frames, (55, 145))
    return _pack_vmd("Kamisato Ayaka", bone_frames, morph_frames)


def build_idle_lady_pose() -> bytes:
    """6 giây @ 30fps (180 frames) lặp kín — tư thế tiểu thư Inazuma đặt nhẹ 2 tay trước váy."""
    bone_frames: list = []
    poses = (
        (0, 0.0, 0.8, 0.0, 0.0, 0.0, 0.0),
        (45, 0.07, -1.0, -1.3, 1.2, -1.0, 1.3),
        (90, 0.0, 0.8, 0.0, 0.0, 0.0, 0.0),
        (135, 0.07, -1.0, -1.3, 1.2, -0.8, -1.3),
        (180, 0.0, 0.8, 0.0, 0.0, 0.0, 0.0),
    )
    for f, by, sx, cx, ad, hx, hz in poses:
        bone_frames.append(("グルーブ", f, (0.0, by, 0.0), _quat_from_euler_deg(0.0, 0.0, 0.0)))
        bone_frames.append(("上半身", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(sx, 0.0, 0.0)))
        bone_frames.append(("上半身2", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(cx, 0.0, 0.0)))
        bone_frames.append(("首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(hx * 0.4, 0.0, hz * 0.3)))
        bone_frames.append(("頭", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(hx, 0.0, hz)))
        bone_frames.append(("左肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, -3.5)))
        bone_frames.append(("右肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, 3.5)))
        bone_frames.append(("左腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(16.0, 8.0, -(30.0 + ad))))
        bone_frames.append(("右腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(16.0, -8.0, (30.0 + ad))))
        bone_frames.append(("左ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(24.0, 28.0, 0.0)))
        bone_frames.append(("右ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(24.0, -28.0, 0.0)))
        bone_frames.append(("左手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(6.0, 0.0, -8.0)))
        bone_frames.append(("右手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(6.0, 0.0, 8.0)))
        if f in (0, 90, 180):
            _add_finger_curl(bone_frames, f, extra_deg=3.0)

    morph_frames: list = [("まばたき", 0, 0.0), ("まばたき", 180, 0.0)]
    _add_blink_morphs(morph_frames, (60, 150))
    return _pack_vmd("Kamisato Ayaka", bone_frames, morph_frames)


def build_wave_hello() -> bytes:
    """3 giây @ 30fps (90 frames) — vẫy tay phải chào dịu dàng 2 nhịp + mỉm cười nhẹ."""
    bone_frames: list = []
    # Tay trái giữ yên tư thế gentle idle
    for f in (0, 45, 90):
        bone_frames.append(("左肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, -3.0)))
        bone_frames.append(("左腕", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(6.0, 0.0, -32.0)))
        bone_frames.append(("左ひじ", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(14.0, 10.0, 0.0)))
        bone_frames.append(("左手首", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(4.0, 0.0, -5.0)))
        _add_finger_curl(bone_frames, f, extra_deg=0.0)

    # Tay phải nâng lên vẫy 2 nhịp dịu dàng rồi trở về tư thế Idle
    r_poses = (
        (0, (6.0, 0.0, 32.0), (14.0, -10.0, 0.0), (4.0, 0.0, 5.0), 0.0, 0.0),
        (20, (24.0, -12.0, -38.0), (48.0, -35.0, -18.0), (0.0, 0.0, 12.0), -2.0, -4.0),
        (35, (24.0, -12.0, -38.0), (48.0, -35.0, 18.0), (0.0, 0.0, -12.0), -2.5, -5.0),
        (50, (24.0, -12.0, -38.0), (48.0, -35.0, -18.0), (0.0, 0.0, 12.0), -2.0, -4.0),
        (65, (24.0, -12.0, -38.0), (48.0, -35.0, 12.0), (0.0, 0.0, -8.0), -1.0, -2.0),
        (90, (6.0, 0.0, 32.0), (14.0, -10.0, 0.0), (4.0, 0.0, 5.0), 0.0, 0.0),
    )
    for f, r_arm, r_elb, r_wrist, hx, hz in r_poses:
        bone_frames.append(("右肩", f, (0.0, 0.0, 0.0), _quat_from_euler_deg(0.0, 0.0, 3.0 if f in (0, 90) else -4.0)))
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
    outputs = {
        "Ayaka_Idle_Gentle.vmd": build_idle_gentle(),
        "Ayaka_Idle_LadyPose.vmd": build_idle_lady_pose(),
        "Ayaka_Wave_Hello.vmd": build_wave_hello(),
    }
    for fname, blob in outputs.items():
        path = OUT_DIR / fname
        path.write_bytes(blob)
        print(f"Generated {path} ({len(blob)} bytes)")


if __name__ == "__main__":
    main()
