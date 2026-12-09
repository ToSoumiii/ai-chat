# -*- coding: utf-8 -*-
"""生成约30秒的《悯农》朗读测试音频（Windows SAPI TTS，离线合成）
单遍朗读约15.8秒，故朗读两遍+句间停顿语，总时长约31秒
"""
import wave
import pyttsx3

OUT = r"E:\ai-chat\test_audio_minnong.wav"

poem = (
    "悯农，其一。"
    "锄禾日当午，汗滴禾下土。"
    "谁知盘中餐，粒粒皆辛苦。"
    "悯农，其二。"
    "春种一粒粟，秋收万颗子。"
    "四海无闲田，农夫犹饿死。"
)
text = poem + "再读一遍。" + poem


def wav_duration(path):
    with wave.open(path, "rb") as w:
        return w.getnframes() / w.getframerate()


engine = pyttsx3.init()
engine.setProperty("rate", 0)  # 正常语速
for v in engine.getProperty("voices"):
    name = (v.name or "") + " " + v.id.split("\\")[-1]
    if "Huihui" in name or "Yaoyao" in name:
        engine.setProperty("voice", v.id)
        print("使用中文语音:", v.name)
        break
engine.save_to_file(text, OUT)
engine.runAndWait()
engine.stop()

d = wav_duration(OUT)
print(f"生成完成: 时长={d:.1f} 秒 -> {OUT}")
