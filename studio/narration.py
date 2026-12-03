"""Measured narration timing and optional uploaded audio for cinematic productions."""

import json
import math
import re
import wave
from pathlib import Path

from .media import copy_upload, run_media
from .store import atomic_json, dump, path, relative, write

FORMATS = {".wav":"wav", ".mp3":"mp3", ".m4a":"mov", ".ogg":"ogg"}


def duration(file):
    with wave.open(str(file),"rb") as audio:
        return audio.getnframes()/audio.getframerate()


def store_uploaded(key, upload):
    suffix = Path(upload.filename or "").suffix.lower()
    if suffix not in FORMATS:
        raise ValueError("Choose narration in WAV, MP3, M4A or Ogg format.")
    directory=path(f"renders/{key}/speech")
    source=directory/f"upload{suffix}"
    target=directory/"uploaded.wav"
    try:
        copy_upload(upload.file,source,limit=100*1024**2)
        run_media("ffmpeg",["-v","error","-y","-protocol_whitelist","file","-f",FORMATS[suffix],
                            "-i",source,"-map","0:a:0","-t","241","-vn","-ar","44100","-ac","1",target])
        if not .2 <= duration(target) <= 240:
            raise ValueError("Uploaded narration must be between 0.2 and 240 seconds.")
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    finally:
        source.unlink(missing_ok=True)
    return relative(target)


def phrase_text(text):
    phrases=re.split(r"(?<=[.,;:?!])(?=\s)",text)
    if len(phrases)>4:
        group=math.ceil(len(phrases)/4)
        phrases=["".join(phrases[index:index+group]) for index in range(0,len(phrases),group)]
    return [part for part in phrases if part.strip()]


def normalize(source, output, speed=1, seconds=None):
    command=["-v","error","-y"]
    if source:
        command.extend(["-i", source])
        filters = [f"atempo={speed:.5f}"] if speed != 1 else []
        if seconds is not None:
            filters.append("apad")
        if filters:
            command.extend(["-af", ",".join(filters)])
    else:
        command.extend(["-f","lavfi","-i","anullsrc=r=44100:cl=mono"])
    if seconds is not None:
        command.extend(["-t",f"{seconds:.8f}"])
    run_media("ffmpeg",[*command,"-ar","44100","-ac","1",output])


def concat(files, output):
    playlist=output.with_suffix(".txt")
    playlist.write_text("\n".join(f"file '{file.name}'" for file in files),encoding="ascii")
    run_media("ffmpeg",["-v","error","-y","-f","concat","-safe","1","-i",playlist,"-c:a","pcm_s16le",output])


def apply_alignment(plan, lists, frame_counts, method):
    fps=plan["fps"]
    current=0
    for scene,phrases,frames in zip(plan["scenes"],lists,frame_counts):
        start=current/fps
        scene.update({"start":start,"frames":frames,"duration":frames/fps,
                      "narration_range":[start,(current+frames)/fps]})
        scene["speech"]=[{"text":text,"start":round(start+a,5),
                          "end":round(min((current+frames)/fps,start+b),5)} for text,a,b in phrases]
        current+=frames
    plan["duration"]=current/fps
    plan["alignment"]={"method":method,"frames":current}


def prepare(key, generation, speak):
    original,options=generation["storyboard"],generation["options"]
    directory=path(f"renders/{key}/speech")
    directory.mkdir(parents=True,exist_ok=True)
    checkpoint=directory/"timing.json"
    if checkpoint.is_file():
        previous=json.loads(checkpoint.read_text(encoding="utf-8"))
        return original,path(previous["audio"]) if previous["audio"] else None,previous["status"]
    scenes=original["scenes"]
    fps=original["fps"]
    source=path(options["narration_input"]) if options.get("narration_input") else None
    if not (source or options.get("narration")):
        return original,None,"Voiceless video with captions"
    speed=options.get("narration_speed",1)
    output=directory/"master.wav"
    if source:
        normalize(source,output,speed)
        total=duration(output)
        source_seconds = duration(source)
        boundaries=options.get("narration_boundaries") or []
        if boundaries:
            if (len(boundaries)!=len(scenes)+1 or boundaries[0]!=0 or
                any(a>=b for a,b in zip(boundaries,boundaries[1:])) or
                boundaries[-2] >= source_seconds or abs(boundaries[-1]-source_seconds)>.15):
                raise ValueError("Provide one boundary per scene plus the final audio end, starting at zero.")
            bounds=[bound*total/source_seconds for bound in boundaries[:-1]]+[total]
            method="Uploaded audio with user-supplied scene boundaries"
        else:
            counts=[max(1,len(scene["narration"].split())) for scene in scenes]
            bounds=[0]+[total*sum(counts[:i])/sum(counts) for i in range(1,len(scenes))]+[total]
            method="Uploaded audio duration with estimated word-count allocation"
        last = round(total*fps)
        if last < len(scenes) or total > 240:
            raise ValueError("Adjusted narration must fit within 240 seconds and allow at least one frame per scene.")
        cuts = [0]
        for index, seconds in enumerate(bounds[1:-1], 1):
            cuts.append(min(last-len(scenes)+index, max(cuts[-1]+1, round(seconds*fps))))
        cuts.append(last)
        frames=[b-a for a,b in zip(cuts,cuts[1:])]
        apply_alignment(original, [[(scene["narration"],0,frames[i]/fps)] for i,scene in enumerate(scenes)],frames,method)
        status=method
    else:
        timings, tracks, lengths = [],[],[]
        for index,scene in enumerate(scenes):
            earlier, phrases, files=0,[],[]
            for phrase_index,text in enumerate(phrase_text(scene["narration"])):
                raw=directory/f"voice-{index:02}-{phrase_index}.wav"
                normal=directory/f"phrase-{index:02}-{phrase_index}.wav"
                if not raw.is_file() and not speak(text,original["language"],raw):
                    status=f"Local voice unavailable for {original['language']}. Captions exported."
                    atomic_json(checkpoint,{"audio":None,"status":status})
                    return original,None,status
                normalize(raw,normal,speed)
                length=duration(normal)
                phrases.append((text,earlier,earlier+length))
                earlier+=length
                files.append(normal)
            lengths.append(earlier)
            timings.append(phrases)
            tracks.append(files)
        if not any(tracks):
            return original,None,"Empty narration. Captions requested."
        minima=[max(fps,math.ceil((value+.20)*fps)) for value in lengths]
        target=max(sum(minima),sum(scene["frames"] for scene in scenes))
        spill=target-sum(minima)
        weights=[max(1,scene["frames"]-minimal) for scene,minimal in zip(scenes,minima)]
        frames=[minimum+round(spill*sum(weights[:i+1])/sum(weights))-round(spill*sum(weights[:i])/sum(weights))
                for i,minimum in enumerate(minima)]
        if target>240*fps:
            raise ValueError("Measured speech exceeds the 240-second production limit.")
        normalized=[]
        for index,(files,frame_count) in enumerate(zip(tracks,frames)):
            voice=directory/f"scene-speech-{index:02}.wav"
            padded=directory/f"scene-audio-{index:02}.wav"
            if files:
                concat(files,voice)
            normalize(voice if files else None,padded,seconds=frame_count/fps)
            normalized.append(padded)
        concat(normalized,output)
        status="Local synthesis with measured phrase timings"
        apply_alignment(original,timings,frames,status)
    original["alignment"]["audio_seconds"]=round(duration(output),4)
    original["alignment"]["speed"]=speed
    write("UPDATE generation SET storyboard=? WHERE id=?",(dump(original),key))
    atomic_json(checkpoint,{"audio":relative(output),"status":status})
    return original,output,status
