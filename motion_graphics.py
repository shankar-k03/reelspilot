import math
from pathlib import Path

from PIL import Image, ImageDraw

WIDTH = 540
HEIGHT = 960
FPS = 15


def _kind(prompt):
    value = str(prompt).lower()
    if any(k in value for k in ("money", "price", "cost", "finance", "bank", "profit", "spend")):
        return "money"
    if any(k in value for k in ("time", "clock", "minute", "deadline", "schedule")):
        return "time"
    if any(k in value for k in ("growth", "increase", "progress", "rise", "trend", "data")):
        return "chart"
    if any(k in value for k in ("compare", "versus", "difference", "before", "after")):
        return "compare"
    if any(k in value for k in ("brain", "think", "memory", "idea", "psycholog", "learn")):
        return "mind"
    return "focus"


def _sketch(draw, frame, kind, scene_index):
    # Transparent hand-drawn annotations; the realistic scene remains visible.
    t = frame / FPS
    gold = (255, 218, 105, 235)
    white = (255, 255, 255, 225)
    cyan = (105, 225, 235, 225)
    pulse = 0.5 + 0.5 * math.sin(t * 2.2 + scene_index)
    drift = int(8 * math.sin(t * 1.7 + scene_index))

    if kind in ("money", "time", "mind", "focus"):
        cx, cy = 270 + drift, 390
        radius = 105 + int(8 * pulse)
        end_angle = 115 + int((frame % (FPS * 3)) / (FPS * 3) * 245)
        draw.arc((cx-radius, cy-radius, cx+radius, cy+radius),
                 205, end_angle, fill=gold, width=5)
        draw.arc((cx-radius+8, cy-radius-5, cx+radius+5, cy+radius+8),
                 215, min(490, end_angle+12), fill=white, width=2)

    if frame > FPS // 2:
        x1, y1 = 105, 625 + drift
        x2, y2 = 365, 525
        progress = min(1.0, (frame - FPS // 2) / (FPS * 1.2))
        xe = int(x1 + (x2-x1) * progress)
        ye = int(y1 + (y2-y1) * progress)
        draw.line((x1, y1, xe, ye), fill=cyan, width=5)
        if progress >= 0.9:
            angle = math.atan2(y2-y1, x2-x1)
            for offset in (-0.55, 0.55):
                a = angle + math.pi + offset
                draw.line((x2, y2, x2+22*math.cos(a), y2+22*math.sin(a)),
                          fill=cyan, width=5)

    if kind == "chart":
        points = [(110, 760), (190, 700), (275, 720), (370, 590), (455, 520)]
        visible = min(len(points), 1 + frame // max(1, FPS // 2))
        for i in range(1, visible):
            draw.line((*points[i-1], *points[i]), fill=gold, width=5)
        for x, y in points[:visible]:
            draw.ellipse((x-6, y-6, x+6, y+6), fill=white)
        draw.line((95, 780, 470, 780), fill=white, width=2)
    elif kind == "compare":
        draw.line((270, 690, 270, 820), fill=gold, width=4)
        draw.arc((90, 675, 250, 835), 190, 520, fill=cyan, width=5)
        draw.arc((290, 675, 450, 835), 20, 350, fill=gold, width=5)
    elif kind == "money":
        for i in range(3):
            y = 715 + i * 35
            draw.line((120, y, 120 + int(90 + 180*pulse), y), fill=gold, width=5)
    elif kind == "time":
        cx, cy, r = 405, 245, 58
        draw.arc((cx-r, cy-r, cx+r, cy+r), 0, 355, fill=gold, width=5)
        draw.line((cx, cy, cx, cy-34), fill=white, width=4)
        draw.line((cx, cy, cx+28, cy+12), fill=white, width=4)
    elif kind == "mind":
        nodes = [(115, 760), (270, 700), (420, 760), (270, 835)]
        for a, b in ((0,1), (1,2), (1,3), (0,3), (2,3)):
            draw.line((*nodes[a], *nodes[b]), fill=cyan, width=3)
        for x, y in nodes:
            draw.ellipse((x-12, y-12, x+12, y+12), outline=gold, width=4)



def _draw_cartoon_protagonist(draw, frame, scene_index, prompt):
    """Draw a consistent, simply animated original cartoon protagonist."""
    t = frame / FPS
    text = str(prompt).lower()
    walking = any(word in text for word in ("walk", "run", "move", "journey", "arrive"))
    thinking = any(word in text for word in ("think", "idea", "wonder", "question", "confused"))
    celebrating = any(word in text for word in ("win", "success", "achieve", "happy", "celebrate", "result"))
    pointing = any(word in text for word in ("show", "point", "explain", "discover", "reveal"))

    bob = int(5 * math.sin(t * (7 if walking else 3) + scene_index))
    cx, cy = 270, 710 + bob
    skin = (235, 181, 139, 255)
    outline = (35, 37, 48, 255)
    blue = (52, 126, 224, 255)
    dark = (37, 48, 68, 255)
    white = (250, 250, 245, 255)

    # Legs animate in opposite phases when walking.
    stride = int(20 * math.sin(t * 7 + scene_index)) if walking else 0
    draw.line((cx-15, cy+65, cx-22+stride, cy+132), fill=dark, width=17)
    draw.line((cx+15, cy+65, cx+22-stride, cy+132), fill=dark, width=17)
    draw.ellipse((cx-48+stride, cy+122, cx-8+stride, cy+143), fill=white, outline=outline, width=3)
    draw.ellipse((cx+8-stride, cy+122, cx+48-stride, cy+143), fill=white, outline=outline, width=3)

    # Torso and arms.
    draw.rounded_rectangle((cx-43, cy-18, cx+43, cy+82), radius=24,
                           fill=blue, outline=outline, width=4)
    arm_swing = int(18 * math.sin(t * 7 + scene_index)) if walking else 0
    if celebrating:
        draw.line((cx-34, cy+2, cx-65, cy-52), fill=skin, width=16)
        draw.line((cx+34, cy+2, cx+65, cy-52), fill=skin, width=16)
    elif thinking:
        draw.line((cx+34, cy+2, cx+58, cy-42), fill=skin, width=16)
        draw.ellipse((cx+48, cy-54, cx+68, cy-34), fill=skin, outline=outline, width=2)
        draw.line((cx-34, cy+2, cx-57, cy+42), fill=skin, width=16)
    elif pointing:
        draw.line((cx+34, cy+2, cx+88, cy-28), fill=skin, width=16)
        draw.line((cx-34, cy+2, cx-52, cy+40), fill=skin, width=16)
    else:
        draw.line((cx-34, cy+2, cx-58, cy+38+arm_swing), fill=skin, width=16)
        draw.line((cx+34, cy+2, cx+58, cy+38-arm_swing), fill=skin, width=16)

    # Head, hair and simple expressive face.
    draw.ellipse((cx-39, cy-105, cx+39, cy-22), fill=skin, outline=outline, width=4)
    draw.pieslice((cx-41, cy-111, cx+41, cy-31), 180, 360,
                  fill=(43, 35, 34, 255), outline=outline, width=3)
    draw.ellipse((cx-19, cy-72, cx-11, cy-63), fill=outline)
    draw.ellipse((cx+11, cy-72, cx+19, cy-63), fill=outline)
    if thinking:
        draw.arc((cx-13, cy-55, cx+15, cy-37), 190, 330, fill=outline, width=3)
    else:
        draw.arc((cx-13, cy-58, cx+15, cy-42), 10, 170, fill=outline, width=3)

    # Small white collar detail.
    draw.polygon([(cx-13, cy-18), (cx, cy-4), (cx+13, cy-18)],
                 fill=white, outline=outline)

def generate_motion_frames(scene, scene_index, output_dir):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    duration = float(scene["duration"])
    total_frames = max(1, int(math.ceil(duration * FPS)))
    kind = _kind(scene.get("visual_prompt", ""))
    paths = []

    for frame in range(total_frames):
        image = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image, "RGBA")
        _sketch(draw, frame, kind, scene_index)
        _draw_cartoon_protagonist(
            draw, frame, scene_index, scene.get("visual_prompt", "")
        )
        path = output_dir / f"frame_{frame:05d}.png"
        image.save(path)
        paths.append(path)

    return paths, FPS


if __name__ == "__main__":
    print("ReelsPilot hand-drawn sketch overlay engine ready.")
