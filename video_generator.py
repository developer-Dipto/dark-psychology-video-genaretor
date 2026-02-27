import json
import os
import math
import numpy as np
from moviepy.editor import *
from moviepy.video.fx.all import blackwhite, fadein, fadeout, resize, crop
from moviepy.audio.fx.all import audio_fadein, audio_fadeout, volumex

# --- CONFIGURATION ---
ASSETS_DIR = "assets"
FOOTAGE_DIR = f"{ASSETS_DIR}/stockFootage"
SFX_DIR = f"{ASSETS_DIR}/sfx"
OVERLAY_DIR = f"{ASSETS_DIR}/overlays"
AUDIO_DIR = f"{ASSETS_DIR}/audio"
OUTPUT_FILE = "final_dark_video.mp4"

# Target Resolution (9:16 Shorts)
TARGET_W, TARGET_H = 1080, 1920

def load_json_input():
    json_str = os.getenv("JSON_INPUT")
    if not json_str:
        return {}
    return json.loads(json_str)

# --- CINEMATIC MOTION ENGINE (Ken Burns) ---
def apply_motion(clip, effect="none", intensity=1.4):
    """
    Applies organic camera movement (Pan/Zoom).
    intensity: Scale factor (1.4 = 40% room for movement)
    """
    w, h = clip.size
    
    # 1. Resize logic to cover screen with extra room
    ratio_clip = w / h
    ratio_target = TARGET_W / TARGET_H

    if ratio_clip > ratio_target:
        base_h = TARGET_H
        base_w = int(base_h * ratio_clip)
    else:
        base_w = TARGET_W
        base_h = int(base_w / ratio_clip)

    final_w = int(base_w * intensity)
    final_h = int(base_h * intensity)
    
    # Resize once
    clip_resized = clip.resize((final_w, final_h))
    
    # 2. Movement Logic
    max_x = final_w - TARGET_W
    max_y = final_h - TARGET_H
    
    if effect == "pan_right":
        # Left to Right
        pos = lambda t: (int(max_x * (t/clip.duration)), int(max_y/2))
    elif effect == "pan_left":
        # Right to Left
        pos = lambda t: (int(max_x * (1 - t/clip.duration)), int(max_y/2))
    elif effect == "pan_down":
        # Top to Bottom
        pos = lambda t: (int(max_x/2), int(max_y * (t/clip.duration)))
    elif effect == "pan_up":
        # Bottom to Top
        pos = lambda t: (int(max_x/2), int(max_y * (1 - t/clip.duration)))
    elif effect == "zoom_in":
        # Center Zoom
        return clip.resize(lambda t: 1 + (0.06 * t)).crop(
            x_center=clip.w/2, y_center=clip.h/2, width=clip.w, height=clip.h
        ).resize((TARGET_W, TARGET_H))
    elif effect == "zoom_out":
        # Center Zoom Out
        return clip.resize(lambda t: 1.25 - (0.06 * t)).crop(
            x_center=clip.w/2, y_center=clip.h/2, width=clip.w, height=clip.h
        ).resize((TARGET_W, TARGET_H))
    elif effect == "punch_zoom":
        # Instant Zoom (Static)
        return clip.resize(1.6).crop(
            x_center=clip.w*1.6/2, y_center=clip.h*1.6/2, width=TARGET_W, height=TARGET_H
        )
    else:
        # Default Static Center
        x = int((final_w - TARGET_W) / 2)
        y = int((final_h - TARGET_H) / 2)
        return clip_resized.crop(x1=x, y1=y, width=TARGET_W, height=TARGET_H)

    # Apply Panning Crop
    return clip_resized.fl(
        lambda gf, t: gf(t)[
            pos(t)[1]:pos(t)[1]+TARGET_H, 
            pos(t)[0]:pos(t)[0]+TARGET_W
        ], keep_duration=True
    )

# --- TRANSITIONS ---
def apply_circle_close(clip, duration=0.8):
    w, h = clip.size
    def make_mask(t):
        max_r = math.sqrt(w**2 + h**2)
        cur_r = max_r * (1 - (t / duration))
        Y, X = np.ogrid[:h, :w]
        dist = np.sqrt((X - w/2)**2 + (Y - h/2)**2)
        return (dist <= cur_r).astype(float)

    mask = VideoClip(make_mask, duration=duration, ismask=True)
    main = clip.subclip(0, clip.duration - duration)
    trans = clip.subclip(clip.duration - duration, clip.duration).set_mask(mask)
    bg = ColorClip(size=(w, h), color=(0,0,0), duration=duration)
    return concatenate_videoclips([main, CompositeVideoClip([bg, trans])])

# --- MAIN BUILDER ---
def main():
    data = load_json_input()
    clips = []
    
    print("🎬 Building Dark Psychology Video...")

    # 1. PROCESS VIDEO SCENES
    for scene in data.get("scenes", []):
        
        # Dark Pause (Suspense)
        if scene.get("dark_pause", 0) > 0:
            pause = ColorClip(size=(TARGET_W, TARGET_H), color=(0,0,0), duration=scene.get("dark_pause"))
            clips.append(pause)
        
        # Load Footage
        f_path = os.path.join(FOOTAGE_DIR, scene.get("clip"))
        if not os.path.exists(f_path):
            print(f"⚠️ Missing Footage: {scene.get('clip')}")
            continue
            
        clip = VideoFileClip(f_path)
        
        # Duration Control
        dur = scene.get("duration", 3)
        if clip.duration < dur:
            clip = vfx.loop(clip, duration=dur)
        else:
            clip = clip.subclip(0, dur)
            
        # Visual Processing
        clip = blackwhite(clip) # Dark theme
        clip = apply_motion(clip, effect=scene.get("effect", "none")) # Pan/Zoom
        
        # Video Transitions
        if scene.get("fade_in"):
            clip = fadein(clip, 0.5)
        if scene.get("transition") == "circle_close":
            clip = apply_circle_close(clip)
        elif scene.get("transition") == "fade_out":
            clip = fadeout(clip, 0.5)
            
        clips.append(clip)

    if not clips: return

    final_video = concatenate_videoclips(clips, method="compose")

    # 2. APPLY TEXTURE (Old Film Look)
    tex_path = os.path.join(OVERLAY_DIR, "texture.jpg")
    if os.path.exists(tex_path):
        tex = (ImageClip(tex_path)
               .resize((TARGET_W, TARGET_H))
               .set_duration(final_video.duration)
               .set_opacity(0.3))
        final_video = CompositeVideoClip([final_video, tex])

    # 3. ADVANCED AUDIO PROCESSING
    audio_tracks = []
    
    # Background Music
    bg_file = data.get("audio", {}).get("bg_music")
    if bg_file:
        bg_path = os.path.join(AUDIO_DIR, bg_file)
        if os.path.exists(bg_path):
            bg = AudioFileClip(bg_path).volumex(0.3) # Default low vol
            if bg.duration < final_video.duration:
                bg = afx.audio_loop(bg, duration=final_video.duration)
            else:
                bg = bg.subclip(0, final_video.duration)
            audio_tracks.append(bg)

    # SFX Logic with Volume & Fades
    for sfx in data.get("sfx", []):
        name = sfx.get("name")
        start = sfx.get("start", 0)
        path = os.path.join(SFX_DIR, name)
        
        if os.path.exists(path):
            sound = AudioFileClip(path)
            
            # 1. Volume Control (0.0 to 1.0+)
            vol = sfx.get("volume", 1.0)
            sound = sound.volumex(vol)
            
            # 2. Fade In
            f_in = sfx.get("fade_in", 0)
            if f_in > 0:
                sound = audio_fadein(sound, f_in)
                
            # 3. Fade Out
            f_out = sfx.get("fade_out", 0)
            if f_out > 0:
                sound = audio_fadeout(sound, f_out)

            # Set Start Time
            sound = sound.set_start(start)
            audio_tracks.append(sound)
            print(f"🔊 SFX Added: {name} | Vol: {vol} | FadeIn: {f_in}s")

    # Final Mix
    if audio_tracks:
        comp_audio = CompositeAudioClip(audio_tracks)
        # Ensure audio doesn't exceed video length
        comp_audio = comp_audio.set_duration(final_video.duration)
        final_video = final_video.set_audio(comp_audio)

    # Render
    final_video.write_videofile(
        OUTPUT_FILE, 
        fps=24, 
        codec="libx264", 
        audio_codec="aac", 
        preset="ultrafast", 
        threads=4
    )
    print("✅ Video Generated Successfully!")

if __name__ == "__main__":
    main()
