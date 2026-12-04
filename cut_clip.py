import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path


def run(*args):
    subprocess.run([str(a) for a in args], check=True)


def timestamp(value):
    try:
        parts = value.split(':')
        if len(parts) > 3 or any(not p.isdigit() for p in parts):
            raise ValueError
        total = 0
        for p in parts:
            total = total * 60 + int(p)
        return total
    except ValueError:
        raise argparse.ArgumentTypeError('Use HH:MM:SS, MM:SS or seconds')


def main():
    p = argparse.ArgumentParser(description='Lab 20: extract 20 frames from a 4-second clip')
    p.add_argument('--source', required=True, help='YouTube URL or local video path')
    p.add_argument('--start', required=True, type=timestamp)
    p.add_argument('--clip', required=True, choices=[f'c{i:02d}' for i in range(1, 11)])
    p.add_argument('--team', default='teamA')
    p.add_argument('--root', type=Path, default=Path('.'))
    p.add_argument('--allow-unknown-license', action='store_true', help='Allow missing license metadata if you have permission; mark for review')
    a = p.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9_-]+', a.team):
        p.error('Invalid team name')
    for tool in ('ffmpeg', 'ffprobe'):
        if not shutil.which(tool):
            p.error(f'{tool} not found in PATH')
    raw = a.root / 'raw'
    dest = a.root / 'frames' / a.clip
    raw.mkdir(parents=True, exist_ok=True)
    dest.mkdir(parents=True, exist_ok=True)
    if any(dest.iterdir()):
        p.error(f'{dest} is not empty; move old files before retrying')
    remote = a.source.startswith(('https://', 'http://'))
    video = raw / f'v{a.clip[1:]}.mp4'
    if video.exists():
        p.error(f'{video} already exists; move it before retrying')
    metadata = {'source': a.source, 'start_time_seconds': a.start, 'duration_seconds': 4}
    if remote:
        cmd = [sys.executable, '-m', 'yt_dlp', '--no-playlist']
        info = json.loads(subprocess.check_output(cmd + ['--skip-download', '--dump-single-json', a.source], text=True, encoding='utf-8'))
        license_name = info.get('license') or ''
        print('License:', license_name or 'UNKNOWN')
        is_cc = 'creative commons' in license_name.lower() or bool(re.search(r'\bcc\s*by\b|\bcc0\b', license_name, re.I))
        unknown = license_name.strip().lower() in ('', 'na', 'n/a', 'unknown', 'none', 'not specified')
        if not is_cc:
            if not (unknown and a.allow_unknown_license):
                p.error('License not verified or not permitted. For missing metadata only, use --allow-unknown-license if authorized.')
            print('WARNING: License unknown. Pending manual verification; not approved for Lab submission.')
        metadata.update(title=info.get('title'), uploader=info.get('uploader'), license=license_name or 'UNKNOWN', source=info.get('webpage_url', a.source), license_status='CC_REPORTED' if is_cc else 'PENDING_VERIFICATION')
        run(*cmd, '-f', 'bv*[height>=720][height<=1080]/bv*[height>=720]', '--download-sections', f'*{a.start}-{a.start+4}', '--force-keyframes-at-cuts', '--remux-video', 'mp4', '-o', str(video.with_suffix('.%(ext)s')), a.source)
        offset = 0
    else:
        original = Path(a.source)
        if not original.is_file():
            p.error('Local video not found')
        run('ffmpeg', '-hide_banner', '-n', '-ss', a.start, '-i', original, '-t', 4, '-map', '0:v:0', '-an', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', video)
        offset = 0
        metadata['license'] = 'MANUAL_VERIFICATION_REQUIRED'
        metadata['license_status'] = 'PENDING_VERIFICATION'
    probe = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height:format=duration', '-of', 'json', str(video)], text=True))
    stream = probe['streams'][0]
    if stream['height'] < 720 or stream['width'] <= stream['height']:
        raise RuntimeError('Video must be landscape and at least 720p')
    run('ffmpeg', '-hide_banner', '-n', '-ss', offset, '-i', video, '-vf', 'fps=5,scale=1280:-2', '-frames:v', 20, '-q:v', 2, '-start_number', 1, dest / f'{a.team}_{a.clip}_%03d.jpg')
    count = len(list(dest.glob('*.jpg')))
    metadata.update(frame_count=count, video_file=video.name, clip_id=a.clip, original_dimensions=[stream['width'], stream['height']])
    (raw / f'{a.clip}_source.json').write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding='utf-8')
    if count != 20:
        raise RuntimeError(f'Expected 20 frames, got {count}. Select another 4-second segment.')
    print(f'PASS: {count} frames in {dest}')
    print('Check camera angle, scene, privacy and source consent manually before submission.')


if __name__ == '__main__':
    try:
        main()
    except (subprocess.CalledProcessError, RuntimeError, OSError, ValueError) as e:
        print(f'ERROR: {e}', file=sys.stderr)
        sys.exit(1)
