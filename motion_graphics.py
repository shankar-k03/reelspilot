import math
import re
from pathlib import Path

from PIL import Image, ImageDraw

WIDTH = 540
HEIGHT = 960
FPS = 15


def _action_for(prompt):
    value = str(prompt).lower()
    if any(word in value for word in ("read", "book", "study", "learn", "page")):
        return "read"
    if any(word in value for word in ("think", "brain", "idea", "decision", "psycholog")):
        return "think"
    if any(word in value for word in ("walk", "journey", "progress", "habit", "step")):
        return "walk"
    if any(word in value for word in ("point", "show", "explain", "teach", "chart")):
        return "point"
    if any(word in value for word in ("celebrate", "success", "achieve", "goal")):
        return "celebrate"
    return "talk"


def _draw_person(draw, frame, action, scene_index):
    t = frame / FPS
    bob = math.sin(t * 4.2 + scene_index) * 9
    cx = 365 + math.sin(t * 1.2 + scene_index) * 18
    cy = 585 + bob
    skin = (235, 177, 133, 255)
    shirt = (62, 111, 190, 255)
    dark = (36, 43, 62, 255)

    # Legs move independently for a readable walking cycle.
    stride = math.sin(t * 6.5) * (38 if action == "walk" else 9)
    hip_y = cy + 145
    draw.line((cx - 18, hip_y, cx - 27 - stride, hip_y + 115), fill=dark, width=25)
    draw.line((cx + 18, hip_y, cx + 28 + stride, hip_y + 115), fill=dark, width=25)
    draw.line((cx - 27 - stride, hip_y + 115, cx - 54 - stride, hip_y + 119), fill=(245, 245, 242, 255), width=22)
    draw.line((cx + 28 + stride, hip_y + 115, cx + 55 + stride, hip_y + 119), fill=(245, 245, 242, 255), width=22)

    # Torso and head.
    draw.rounded_rectangle((cx - 62, cy + 30, cx + 62, cy + 170), radius=38, fill=shirt)
    draw.ellipse((cx - 48, cy - 68, cx + 48, cy + 28), fill=skin)
    draw.arc((cx - 49, cy - 75, cx + 49, cy + 18), 185, 350, fill=dark, width=18)
    draw.ellipse((cx - 18, cy - 22, cx - 10, cy - 14), fill=dark)
    draw.ellipse((cx + 12, cy - 22, cx + 20, cy - 14), fill=dark)
    draw.arc((cx - 15, cy - 5, cx + 18, cy + 16), 5, 165, fill=dark, width=3)

    arm_swing = math.sin(t * 6.5) * 24
    if action == "think":
        draw.line((cx - 52, cy + 65, cx - 95, cy + 5), fill=skin, width=22)
        draw.line((cx - 95, cy + 5, cx - 25, cy - 35), fill=skin, width=20)
        draw.ellipse((cx - 35, cy - 42, cx - 15, cy - 22), fill=skin)
        draw.line((cx + 52, cy + 70, cx + 100, cy + 115), fill=skin, width=22)
    elif action == "point":
        draw.line((cx + 52, cy + 65, cx + 112, cy + 5), fill=skin, width=22)
        draw.line((cx + 112, cy + 5, cx + 168, cy - 5), fill=skin, width=18)
        draw.line((cx - 52, cy + 65, cx - 92, cy + 120), fill=skin, width=22)
    elif action == "celebrate":
        draw.line((cx - 52, cy + 65, cx - 105, cy - 35), fill=skin, width=22)
        draw.line((cx + 52, cy + 65, cx + 105, cy - 35), fill=skin, width=22)
    elif action == "read":
        draw.line((cx - 52, cy + 65, cx - 80, cy + 115), fill=skin, width=22)
        draw.line((cx + 52, cy + 65, cx + 80, cy + 115), fill=skin, width=22)
    else:
        draw.line((cx - 52, cy + 65, cx - 92, cy + 115 + arm_swing), fill=skin, width=22)
        draw.line((cx + 52, cy + 65, cx + 92, cy + 115 - arm_swing), fill=skin, width=22)

    return cx, cy


def _draw_prop(draw, frame, action, scene_index):
    t = frame / FPS
    bob = math.sin(t * 3.4 + scene_index) * 13
    x, y = 125, 425 + bob
    gold = (255, 195, 73, 255)
    navy = (40, 55, 82, 255)
    white = (255, 255, 255, 245)

    if action == "read":
        draw.rounded_rectangle((x - 65, y - 45, x - 3, y + 45), radius=7, fill=white, outline=navy, width=5)
        draw.rounded_rectangle((x + 3, y - 45, x + 65, y + 45), radius=7, fill=(245, 235, 210, 255), outline=navy, width=5)
        for offset in (-22, 0, 22):
            draw.line((x - 48, y + offset, x - 15, y + offset), fill=(110, 130, 150, 255), width=3)
            draw.line((x + 18, y + offset, x + 48, y + offset), fill=(110, 130, 150, 255), width=3)
    elif action == "think":
        draw.ellipse((x - 52, y - 52, x + 52, y + 52), fill=(247, 181, 207, 255), outline=navy, width=5)
        draw.arc((x - 35, y - 28, x + 35, y + 35), 190, 345, fill=navy, width=6)
        draw.ellipse((x - 23, y - 15, x - 10, y - 2), fill=navy)
        draw.ellipse((x + 12, y - 15, x + 25, y - 2), fill=navy)
    else:
        draw.ellipse((x - 45, y - 45, x + 45, y + 45), fill=gold, outline=white, width=5)
        draw.line((x, y - 25, x, y + 12), fill=navy, width=8)
        draw.ellipse((x - 5, y + 22, x + 5, y + 32), fill=navy)

    # Small orbiting dots add continuous motion.
    for n in range(3):
        angle = t * 2.0 + n * math.tau / 3
        px = x + math.cos(angle) * 78
        py = y + math.sin(angle) * 58
        r = 7 + 2 * math.sin(t * 5 + n)
        draw.ellipse((px-r, py-r, px+r, py+r), fill=gold)


def generate_motion_frames(scene, scene_index, output_dir):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    duration = float(scene["duration"])
    total_frames = max(1, int(math.ceil(duration * FPS)))
    prompt = scene.get("visual_prompt", "")
    action = _action_for(prompt)
    paths = []

    for frame in range(total_frames):
        image = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image, "RGBA")

        # Animated accent trails and floating particles.
        for n in range(8):
            x = (n * 83 + frame * (1.5 + n * 0.08)) % WIDTH
            y = (n * 127 + math.sin(frame / 11 + n) * 22) % HEIGHT
            radius = 3 + (n % 3)
            draw.ellipse((x-radius, y-radius, x+radius, y+radius),
                         fill=(255, 207, 105, 155))

        _draw_prop(draw, frame, action, scene_index)
        _draw_person(draw, frame, action, scene_index)

        path = output_dir / f"frame_{frame:05d}.png"
        image.save(path)
        paths.append(path)

    return paths, FPS


if __name__ == "__main__":
    print("ReelsPilot free 2D character animation engine ready.")
