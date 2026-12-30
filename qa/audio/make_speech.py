"""Makes small speech clips with Edge TTS (the free Microsoft voices the app already uses as a backup) for the noise tests. Needs internet once; clips are kept."""
import asyncio, os, subprocess, sys
import edge_tts
HERE = os.path.dirname(os.path.abspath(__file__))
LINES = {
    "en": ("en-US-AriaNeural", "Hello, I have an appointment with doctor Rao at ten o'clock tomorrow morning."),
    "en2": ("en-IN-NeerjaNeural", "Could you please tell me where the nearest pharmacy is?"),
    "hi": ("hi-IN-SwaraNeural", "नमस्ते, मेरा नाम प्रिया है और मुझे कल सुबह डॉक्टर से मिलना है।"),
    "te": ("te-IN-ShrutiNeural", "నమస్కారం, నా పేరు ప్రియ, నేను రేపు ఉదయం డాక్టర్‌ని కలవాలి."),
    "es": ("es-ES-ElviraNeural", "Hola, tengo una cita con el doctor mañana por la mañana."),
    "short": ("en-US-GuyNeural", "Yes."),
}
async def main():
    for k, (voice, text) in LINES.items():
        mp3 = os.path.join(HERE, k + ".mp3")
        if not os.path.exists(os.path.join(HERE, k + ".wav")):
            await edge_tts.Communicate(text, voice).save(mp3)
            print("saved", mp3, os.path.getsize(mp3))
asyncio.run(main())
